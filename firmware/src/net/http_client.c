#include "http_client.h"

#include <zephyr/kernel.h>
#include <zephyr/net/socket.h>

#include <errno.h>
#include <string.h>

static int parse_status_code(const char *buf, int len) {
  const char *p = memchr(buf, ' ', len);
  if (!p || (p + 4) > (buf + len)) {
    return -1;
  }

  int code = 0;
  for (int i = 1; i <= 3; i++) {
    char c = p[i];
    if (c < '0' || c > '9')
      return -1;
    code = code * 10 + (c - '0');
  }
  return code;
}

static int find_header_end(const char *buf, int len) {
  for (int i = 0; i + 3 < len; i++) {
    if (buf[i] == '\r' && buf[i + 1] == '\n' && buf[i + 2] == '\r' &&
        buf[i + 3] == '\n') {
      return i + 4;
    }
  }
  return -1;
}

static int parse_content_length(const char *buf, int len) {
  const char needle[] = "Content-Length:";
  const int needle_len = (int)sizeof(needle) - 1;
  int start = -1;

  for (int i = 0; i + needle_len <= len; i++) {
    if (strncmp(&buf[i], needle, needle_len) == 0) {
      start = i + needle_len;
      break;
    }
  }

  if (start < 0) {
    return -1;
  }

  while ((start < len) &&
         ((buf[start] == ' ') || (buf[start] == '\t'))) {
    start++;
  }

  int value = 0;
  int has_digit = 0;
  while ((start < len) && (buf[start] >= '0') && (buf[start] <= '9')) {
    has_digit = 1;
    value = value * 10 + (buf[start] - '0');
    start++;
  }

  return has_digit ? value : -1;
}

static int send_all(int fd, const void *buf, size_t len) {
  const uint8_t *p = buf;
  size_t sent = 0U;

  while (sent < len) {
    int n = send(fd, p + sent, len - sent, 0);
    if (n < 0) {
      return -errno;
    }
    if (n == 0) {
      return -EPIPE;
    }
    sent += (size_t)n;
  }

  return 0;
}

int http_get_ipv4_session_open(const char *server_ip, uint16_t port, int *out_fd) {
  if (out_fd == NULL) {
    return -EINVAL;
  }

  int fd = socket(AF_INET, SOCK_STREAM, IPPROTO_TCP);
  if (fd < 0) {
    return -errno;
  }

  struct timeval tv = {.tv_sec = 3, .tv_usec = 0};
  (void)setsockopt(fd, SOL_SOCKET, SO_RCVTIMEO, &tv, sizeof(tv));

  struct sockaddr_in sa = {0};
  sa.sin_family = AF_INET;
  sa.sin_port = htons(port);

  if (net_addr_pton(AF_INET, server_ip, &sa.sin_addr) < 0) {
    close(fd);
    return -EINVAL;
  }

  if (connect(fd, (struct sockaddr *)&sa, sizeof(sa)) < 0) {
    int e = -errno;
    close(fd);
    return e;
  }

  *out_fd = fd;
  return 0;
}

void http_get_ipv4_session_close(int *fd) {
  if ((fd == NULL) || (*fd < 0)) {
    return;
  }

  close(*fd);
  *fd = -1;
}

int http_get_ipv4_session_get(const char *server_ip, int fd, const char *path,
                             char *out_body, size_t out_body_len,
                             http_get_result_t *out_res) {
  if (!server_ip || (fd < 0) || !path || !out_body || out_body_len == 0 ||
      !out_res) {
    return -EINVAL;
  }

  out_body[0] = '\0';
  out_res->status_code = -1;
  out_res->header_bytes = -1;
  out_res->body_bytes = 0;

  char req[256];
  int req_len = snprintk(req, sizeof(req),
                         "GET %s HTTP/1.1\r\n"
                         "Host: %s\r\n"
                         "Connection: keep-alive\r\n"
                         "\r\n",
                         path, server_ip);

  if (send(fd, req, req_len, 0) < 0) {
    return -errno;
  }

  char rx[1024];
  char header_buffer[1024];
  size_t header_buffer_len = 0U;
  int header_end = -1;
  int content_length = -1;
  int status = -1;
  size_t body_written = 0U;
  int total_received = 0;

  while (1) {
    int r = recv(fd, rx, sizeof(rx), 0);
    if (r == 0) {
      break;
    }
    if (r < 0) {
      break;
    }

    if (total_received == 0) {
      status = parse_status_code(rx, r);
    }

    if (header_end < 0) {
      header_end = find_header_end(rx, r);
      if (header_end >= 0) {
        out_res->header_bytes = header_end;

        if (header_buffer_len + (size_t)header_end < sizeof(header_buffer)) {
          memcpy(header_buffer + header_buffer_len, rx, (size_t)header_end);
          header_buffer_len += (size_t)header_end;
          header_buffer[header_buffer_len] = '\0';
          content_length = parse_content_length(header_buffer, (int)header_buffer_len);
        }
      } else if (header_buffer_len + (size_t)r < sizeof(header_buffer)) {
        memcpy(header_buffer + header_buffer_len, rx, (size_t)r);
        header_buffer_len += (size_t)r;
        header_buffer[header_buffer_len] = '\0';
      }
    }

    int body_start = 0;
    if (header_end >= 0) {
      body_start = header_end;
      header_end = 0;
    } else {
      total_received += r;
      continue;
    }

    int body_len = r - body_start;
    if (body_len > 0) {
      size_t can_write = out_body_len - 1U - body_written;
      size_t to_write = (body_len < (int)can_write) ? (size_t)body_len : can_write;

      if (to_write > 0U) {
        memcpy(out_body + body_written, rx + body_start, to_write);
        body_written += to_write;
        out_body[body_written] = '\0';
      }
    }

    total_received += r;

    if (body_written >= out_body_len - 1U) {
      break;
    }

    if ((content_length >= 0) && (content_length <= (int)body_written)) {
      break;
    }
  }

  out_res->status_code = status;
  out_res->body_bytes = (int)body_written;

  return 0;
}

int http_get_ipv4(const char *server_ip, uint16_t port, const char *path,
                  char *out_body, size_t out_body_len,
                  http_get_result_t *out_res) {
  if (!server_ip || !path || !out_body || out_body_len == 0 || !out_res) {
    return -EINVAL;
  }

  out_body[0] = '\0';
  out_res->status_code = -1;
  out_res->header_bytes = -1;
  out_res->body_bytes = 0;

  int fd = socket(AF_INET, SOCK_STREAM, IPPROTO_TCP);
  if (fd < 0) {
    return -errno;
  }

  struct timeval tv = {.tv_sec = 3, .tv_usec = 0};
  (void)setsockopt(fd, SOL_SOCKET, SO_RCVTIMEO, &tv, sizeof(tv));

  struct sockaddr_in sa = {0};
  sa.sin_family = AF_INET;
  sa.sin_port = htons(port);

  if (net_addr_pton(AF_INET, server_ip, &sa.sin_addr) < 0) {
    close(fd);
    return -EINVAL;
  }

  if (connect(fd, (struct sockaddr *)&sa, sizeof(sa)) < 0) {
    int e = -errno;
    close(fd);
    return e;
  }

  char req[256];
  int req_len = snprintk(req, sizeof(req),
                         "GET %s HTTP/1.1\r\n"
                         "Host: %s\r\n"
                         "Connection: close\r\n"
                         "\r\n",
                         path, server_ip);

  if (send(fd, req, req_len, 0) < 0) {
    int e = -errno;
    close(fd);
    return e;
  }

  char rx[1024];
  int header_end = -1;
  int status = -1;

  size_t body_written = 0;
  int total_received = 0;

  while (1) {
    int r = recv(fd, rx, sizeof(rx), 0);
    if (r == 0)
      break; /* server closed */
    if (r < 0)
      break; /* timeout or error */

    if (total_received == 0) {
      status = parse_status_code(rx, r);
    }

    if (header_end < 0) {
      header_end = find_header_end(rx, r);
      if (header_end >= 0) {
        out_res->header_bytes = header_end;
      }
    }

    int body_start = 0;
    if (header_end >= 0) {
      body_start = header_end;
      header_end = 0;
    } else {
      total_received += r;
      continue;
    }

    int body_len = r - body_start;
    if (body_len > 0) {
      size_t can_write = out_body_len - 1 - body_written;
      size_t to_write =
          (body_len < (int)can_write) ? (size_t)body_len : can_write;

      if (to_write > 0) {
        memcpy(out_body + body_written, rx + body_start, to_write);
        body_written += to_write;
        out_body[body_written] = '\0';
      }
    }

    total_received += r;

    if (body_written >= out_body_len - 1) {
      break;
    }
  }

  close(fd);

  out_res->status_code = status;
  out_res->body_bytes = (int)body_written;

  return 0;
}

int http_post_ipv4(const char *server_ip, uint16_t port, const char *path,
                  const void *payload, size_t payload_len,
                  const char *content_type, char *out_body,
                  size_t out_body_len, http_get_result_t *out_res) {
  if (!server_ip || !path || !out_body || out_body_len == 0 || !out_res) {
    return -EINVAL;
  }

  if (!payload && payload_len > 0) {
    return -EINVAL;
  }

  out_body[0] = '\0';
  out_res->status_code = -1;
  out_res->header_bytes = -1;
  out_res->body_bytes = 0;

  int fd = socket(AF_INET, SOCK_STREAM, IPPROTO_TCP);
  if (fd < 0) {
    return -errno;
  }

  struct timeval tv = {.tv_sec = 3, .tv_usec = 0};
  (void)setsockopt(fd, SOL_SOCKET, SO_RCVTIMEO, &tv, sizeof(tv));

  struct sockaddr_in sa = {0};
  sa.sin_family = AF_INET;
  sa.sin_port = htons(port);

  if (net_addr_pton(AF_INET, server_ip, &sa.sin_addr) < 0) {
    close(fd);
    return -EINVAL;
  }

  if (connect(fd, (struct sockaddr *)&sa, sizeof(sa)) < 0) {
    int e = -errno;
    close(fd);
    return e;
  }

  if (!content_type || content_type[0] == '\0') {
    content_type = "application/octet-stream";
  }

  char req[320];
  int req_len = snprintk(req, sizeof(req),
                         "POST %s HTTP/1.1\r\n"
                         "Host: %s\r\n"
                         "Connection: close\r\n"
                         "Content-Type: %s\r\n"
                         "Content-Length: %zu\r\n"
                         "\r\n",
                         path, server_ip, content_type, payload_len);

  if ((req_len <= 0) || (req_len >= (int)sizeof(req))) {
    close(fd);
    return -EMSGSIZE;
  }

  int rc = send_all(fd, req, (size_t)req_len);
  if (rc < 0) {
    close(fd);
    return rc;
  }

  if (payload_len > 0) {
    rc = send_all(fd, payload, payload_len);
    if (rc < 0) {
      close(fd);
      return rc;
    }
  }

  char rx[1024];
  int header_end = -1;
  int status = -1;

  size_t body_written = 0U;
  int total_received = 0;

  while (1) {
    int r = recv(fd, rx, sizeof(rx), 0);
    if (r == 0) {
      break;
    }
    if (r < 0) {
      break;
    }

    if (total_received == 0) {
      status = parse_status_code(rx, r);
    }

    if (header_end < 0) {
      header_end = find_header_end(rx, r);
      if (header_end >= 0) {
        out_res->header_bytes = header_end;
      }
    }

    int body_start = 0;
    if (header_end >= 0) {
      body_start = header_end;
      header_end = 0;
    } else {
      total_received += r;
      continue;
    }

    int body_len = r - body_start;
    if (body_len > 0) {
      size_t can_write = out_body_len - 1U - body_written;
      size_t to_write =
          (body_len < (int)can_write) ? (size_t)body_len : can_write;

      if (to_write > 0U) {
        memcpy(out_body + body_written, rx + body_start, to_write);
        body_written += to_write;
        out_body[body_written] = '\0';
      }
    }

    total_received += r;

    if (body_written >= out_body_len - 1U) {
      break;
    }
  }

  close(fd);

  out_res->status_code = status;
  out_res->body_bytes = (int)body_written;

  return 0;
}
