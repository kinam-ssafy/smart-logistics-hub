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