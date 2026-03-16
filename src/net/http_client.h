#pragma once

#include <stddef.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

typedef struct {
  int status_code;
  int header_bytes;
  int body_bytes;
} http_get_result_t;

int http_get_ipv4(const char *server_ip, uint16_t port, const char *path,
                  char *out_body, size_t out_body_len,
                  http_get_result_t *out_res);

int http_post_ipv4(const char *server_ip, uint16_t port, const char *path,
                   const void *payload, size_t payload_len,
                   const char *content_type, char *out_body,
                   size_t out_body_len, http_get_result_t *out_res);

#ifdef __cplusplus
}
#endif
