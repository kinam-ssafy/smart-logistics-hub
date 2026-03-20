#include <zephyr/kernel.h>
#include <zephyr/logging/log.h>

#include <string.h>

#include "audio/audio.h"
#include "kws/kws_pipeline.h"
#include "net/http_client.h"
#include "net/mqtt_client.h"

LOG_MODULE_REGISTER(app, LOG_LEVEL_INF);

enum app_cmd_type {
  APP_CMD_NONE = 0,
  APP_CMD_HTTP_GET,
};

static volatile enum app_cmd_type pending_cmd;

static void kws_audio_hook(const int16_t *samples, uint32_t sample_count) {
  kws_pipeline_feed(samples, sample_count);
}

void http_get_test() {
  char body[512];
  http_get_result_t res;

  http_get_ipv4("70.12.114.93", 8000, "/health", body, sizeof(body), &res);

  LOG_INF("status=%d body_bytes=%d", res.status_code, res.body_bytes);
  printk("body:\n%s\n", body);
}

static void mqtt_message_handler(const char *topic, const char *payload) {
  ARG_UNUSED(topic);

  if (strcmp(payload, "http_get") == 0) {
    pending_cmd = APP_CMD_HTTP_GET;
    LOG_INF("queued command: http_get");
  }
}

void mqtt_test() {
  while (1) {
    int mqtt_rc = app_mqtt_connect();
    LOG_INF("mqtt connect rc=%d", mqtt_rc);
    if (mqtt_rc < 0) {
      k_sleep(K_SECONDS(1));
      continue;
    }

    mqtt_rc = app_mqtt_subscribe("sensors", MQTT_QOS_0_AT_MOST_ONCE);
    LOG_INF("mqtt subscribe rc=%d", mqtt_rc);
    if (mqtt_rc < 0) {
      (void)app_mqtt_disconnect();
      k_sleep(K_SECONDS(1));
      continue;
    }

    mqtt_rc = app_mqtt_publish("sensors", "hello from smartspeaker");
    LOG_INF("mqtt publish rc=%d", mqtt_rc);

    while (1) {
      mqtt_rc = app_mqtt_process(500);
      if (pending_cmd == APP_CMD_HTTP_GET) {
        pending_cmd = APP_CMD_NONE;
        http_get_test();
      }
      if (mqtt_rc < 0) {
        LOG_INF("mqtt process rc=%d, reconnecting", mqtt_rc);
        (void)app_mqtt_disconnect();
        break;
      }
    }

    k_sleep(K_SECONDS(1));
  }
}

static void audio_test() {
  LOG_INF("audio_test: begin");
  struct audio_app audio;

  if (!kws_pipeline_init()) {
    LOG_ERR("kws pipeline init failed");
    return;
  }
  LOG_INF("audio_test: kws_pipeline_init ok");

  if (!audio_app_init(&audio)) {
    LOG_ERR("audio init failed");
    return;
  }
  LOG_INF("audio_test: audio_app_init ok");

  if (!audio_run_streaming(&audio, kws_audio_hook)) {
    LOG_ERR("audio streaming failed");
    return;
  }
  LOG_INF("audio_test: audio_run_streaming returned");
}

int main(void) {

  LOG_INF("Boot");
  k_sleep(K_SECONDS(2));

  // http_get_test();
  // app_mqtt_set_message_handler(mqtt_message_handler);
  // mqtt_test();
  audio_test();

  while (1) {
    k_sleep(K_SECONDS(1));
  }

  return 0;
}
