/*
 * Copyright (c) 2021 Nordic Semiconductor ASA
 *
 * SPDX-License-Identifier: Apache-2.0
 */

#include <zephyr/drivers/i2s.h>
#include <zephyr/kernel.h>
#include <zephyr/sys/printk.h>
#include <zephyr/drivers/gpio.h>
#include <string.h>

#include "../kws/kws_pipeline.h"
#include "../net/config.h"
#include "../net/http_client.h"
#include "audio.h"
#include "audio_internal.h"
#include "config.h"

#define PROMPT_CAPTURE_WINDOW_MS 100
#define PROMPT_CAPTURE_MAX_SAMPLES                                              \
  ((SAMPLE_FREQUENCY * PROMPT_CAPTURE_WINDOW_MS) / 1000U)
#define PROMPT_CAPTURE_SEGMENTS 50U
#define PROMPT_CAPTURE_PROGRESS_INTERVAL_SAMPLES                                  \
  ((SAMPLE_FREQUENCY + 3U) / 4U)
#define PROMPT_PLAY_REPEAT_COUNT 5U
#define PROMPT_CAPTURE_PAUSE_MS 1000U
#define PROMPT_UPLOAD_HTTP_PORT 8001U
#define PROMPT_CONTROL_HTTP_PORT 8000U
#define PROMPT_OUTPUT_HTTP_PORT 8000U
#define PROMPT_UPLOAD_RETRY_MAX 2U
#define PROMPT_UPLOAD_RETRY_DELAY_MS 100U
#define PROMPT_UPLOAD_QUEUE_DEPTH 1U
#define PROMPT_UPLOAD_THREAD_STACK_SIZE 4096U
#define PROMPT_UPLOAD_THREAD_PRIORITY 9U
#define PROMPT_CONTROL_THREAD_STACK_SIZE 8192U
#define PROMPT_CONTROL_THREAD_PRIORITY 9U
#define PROMPT_CONTROL_POLL_MS 500U
#define PROMPT_CONTROL_HTTP_PATH "/prompt"
#define PROMPT_CONTROL_TRIGGER "PLAY"
#define PROMPT_OUTPUT_HTTP_PATH "/audio?seq=%u"
#define PROMPT_OUTPUT_SEGMENTS 50U
#define PROMPT_UPLOAD_HTTP_PATH "/audio"
#if DT_NODE_EXISTS(DT_NODELABEL(prompt_record_led))
#define PROMPT_RECORD_LED_NODE DT_NODELABEL(prompt_record_led)
#elif DT_NODE_HAS_STATUS(DT_ALIAS(led1), okay)
#define PROMPT_RECORD_LED_NODE DT_ALIAS(led1)
#else
#define PROMPT_RECORD_LED_NODE DT_ALIAS(led0)
#endif

enum {
  PROMPT_WAV_HEADER_SIZE = 44U,
};

typedef enum {
  PROMPT_STATE_IDLE = 0,
  PROMPT_STATE_RECORDING,
  PROMPT_STATE_PRESET_PLAYING,
  PROMPT_STATE_CAPTURE_PLAYING,
  PROMPT_STATE_WAITING_RESUME,
  PROMPT_STATE_OUTPUT_PLAYBACK,
} audio_prompt_state_t;

static volatile bool prompt_pending;
static volatile bool prompt_active;
static audio_prompt_state_t prompt_state;
static int16_t prompt_capture_buffer[PROMPT_CAPTURE_MAX_SAMPLES];
static int16_t prompt_upload_buffer[PROMPT_CAPTURE_MAX_SAMPLES];
static uint32_t prompt_recorded_len;
static uint32_t prompt_capture_count;
static uint32_t prompt_capture_segment_index;
static uint32_t prompt_capture_wait_start_ms;
static const int16_t *prompt_src_ptr;
static uint32_t prompt_src_len;
static uint32_t prompt_src_index;
static uint32_t prompt_src_sample_rate;
static uint32_t prompt_last_play_samples;
static uint32_t prompt_repeat_remaining;
static uint32_t prompt_resample_accum;
static uint32_t prompt_upload_seq;
static bool prompt_upload_in_flight;
static volatile bool prompt_output_request;
static volatile bool prompt_output_active;
static volatile bool prompt_control_paused;
static uint32_t prompt_output_segment;
static int prompt_output_http_fd = -1;
static int16_t prompt_output_buffer[PROMPT_CAPTURE_MAX_SAMPLES];

static const struct gpio_dt_spec prompt_record_led =
    GPIO_DT_SPEC_GET_OR(PROMPT_RECORD_LED_NODE, gpios, {0});

typedef struct {
  uint32_t seq_no;
  uint32_t sample_count;
  const int16_t *samples;
} prompt_upload_item_t;

K_MSGQ_DEFINE(prompt_upload_msgq, sizeof(prompt_upload_item_t),
              PROMPT_UPLOAD_QUEUE_DEPTH, 4);

K_THREAD_STACK_DEFINE(prompt_upload_stack, PROMPT_UPLOAD_THREAD_STACK_SIZE);
static struct k_thread prompt_upload_thread;
static bool prompt_upload_thread_started;

K_THREAD_STACK_DEFINE(prompt_control_stack, PROMPT_CONTROL_THREAD_STACK_SIZE);
static struct k_thread prompt_control_thread;
static bool prompt_control_thread_started;

static uint8_t prompt_http_buffer[PROMPT_CAPTURE_MAX_SAMPLES * sizeof(int16_t) +
                                  PROMPT_WAV_HEADER_SIZE];

static void prompt_record_led_init(void) {
  if (prompt_record_led.port == NULL) {
    return;
  }

  if (!gpio_is_ready_dt(&prompt_record_led)) {
    printk("prompt: record LED device is not ready\n");
    return;
  }

  int ret = gpio_pin_configure_dt(&prompt_record_led, GPIO_OUTPUT_INACTIVE);
  if (ret != 0) {
    printk("prompt: failed to configure record LED: %d\n", ret);
  }
}

static void prompt_record_led_set(bool on) {
  if ((prompt_record_led.port == NULL) || !gpio_is_ready_dt(&prompt_record_led)) {
    return;
  }

  (void)gpio_pin_set_dt(&prompt_record_led, (int)on);
}

static void audio_prompt_start_output_mode(void);
static void audio_prompt_fill_output_block(int16_t *dst, uint32_t dst_samples);

static void audio_prompt_output_http_close(void) {
  if (prompt_output_http_fd >= 0) {
    http_get_ipv4_session_close(&prompt_output_http_fd);
  }
}

static int audio_prompt_output_http_open(void) {
  if (prompt_output_http_fd >= 0) {
    return 0;
  }

  return http_get_ipv4_session_open(SERVER_ADDR, PROMPT_OUTPUT_HTTP_PORT,
                                   &prompt_output_http_fd);
}

static void audio_prompt_output_mode_request(void) {
  prompt_output_request = true;
}

static void audio_prompt_control_set_paused(bool paused) {
  prompt_control_paused = paused;
}

static void audio_prompt_control_entry(void *arg1, void *arg2, void *arg3) {
  ARG_UNUSED(arg1);
  ARG_UNUSED(arg2);
  ARG_UNUSED(arg3);

  while (1) {
    if (prompt_control_paused) {
      k_msleep(PROMPT_CONTROL_POLL_MS);
      continue;
    }

    char body[64];
    http_get_result_t res = {0};
    int rc = http_get_ipv4(SERVER_ADDR, PROMPT_CONTROL_HTTP_PORT, PROMPT_CONTROL_HTTP_PATH,
                           body, sizeof(body), &res);

    if ((rc == 0) && (res.status_code >= 200) && (res.status_code < 300)) {
      if (strstr(body, PROMPT_CONTROL_TRIGGER) != NULL) {
        printk("prompt: control trigger received\n");
        audio_prompt_output_mode_request();
      }
    }

    k_msleep(PROMPT_CONTROL_POLL_MS);
  }
}

static bool audio_prompt_fetch_output_chunk(uint32_t segment_idx,
                                           int16_t *out_samples,
                                           uint32_t out_capacity,
                                           uint32_t *out_sample_count) {
  if ((out_samples == NULL) || (out_capacity == 0U) || (out_sample_count == NULL)) {
    return false;
  }

  char path[64];
  int path_len = snprintk(path, sizeof(path), PROMPT_OUTPUT_HTTP_PATH, segment_idx);
  if (path_len <= 0 || (size_t)path_len >= sizeof(path)) {
    return false;
  }

  http_get_result_t res = {0};
  if (prompt_output_http_fd < 0 && (audio_prompt_output_http_open() != 0)) {
    return false;
  }

  int rc = http_get_ipv4_session_get(SERVER_ADDR, prompt_output_http_fd, path,
                                     (char *)prompt_http_buffer, sizeof(prompt_http_buffer),
                                     &res);

  if (rc != 0) {
    audio_prompt_output_http_close();
    if (audio_prompt_output_http_open() == 0) {
      rc = http_get_ipv4_session_get(SERVER_ADDR, prompt_output_http_fd, path,
                                     (char *)prompt_http_buffer, sizeof(prompt_http_buffer),
                                     &res);
    }
  }

  if ((rc != 0) || (res.status_code < 200) || (res.status_code >= 300) ||
      (res.body_bytes <= 0)) {
    printk("prompt: output fetch failed seq=%u rc=%d status=%d body_bytes=%d\n",
           segment_idx, rc, res.status_code, res.body_bytes);
    return false;
  }

  const uint8_t *pcm = prompt_http_buffer;
  uint32_t pcm_bytes = (uint32_t)res.body_bytes;
  uint32_t sample_count = 0U;

  if ((pcm_bytes >= PROMPT_WAV_HEADER_SIZE) &&
      (memcmp(prompt_http_buffer, "RIFF", 4U) == 0)) {
    pcm = prompt_http_buffer + PROMPT_WAV_HEADER_SIZE;
    if (pcm_bytes <= PROMPT_WAV_HEADER_SIZE) {
      printk("prompt: output fetch invalid wav payload seq=%u bytes=%u\n",
             segment_idx, pcm_bytes);
      return false;
    }
    pcm_bytes -= PROMPT_WAV_HEADER_SIZE;
  }

  sample_count = pcm_bytes / sizeof(int16_t);
  if (sample_count == 0U) {
    printk("prompt: output fetch zero samples seq=%u body_bytes=%u\n",
           segment_idx, pcm_bytes);
    return false;
  }
  if (sample_count > out_capacity) {
    sample_count = out_capacity;
  }

  memcpy(out_samples, pcm, sample_count * sizeof(int16_t));
  *out_sample_count = sample_count;
  return true;
}

static void write_u16_le(uint8_t *p, uint16_t v) {
  p[0] = (uint8_t)(v & 0xFFU);
  p[1] = (uint8_t)((v >> 8) & 0xFFU);
}

static void write_u32_le(uint8_t *p, uint32_t v) {
  p[0] = (uint8_t)(v & 0xFFU);
  p[1] = (uint8_t)((v >> 8) & 0xFFU);
  p[2] = (uint8_t)((v >> 16) & 0xFFU);
  p[3] = (uint8_t)((v >> 24) & 0xFFU);
}

static bool audio_prompt_send_capture_http(const int16_t *samples,
                                         uint32_t sample_count) {
  if (samples == NULL || sample_count == 0U ||
      sample_count > PROMPT_CAPTURE_MAX_SAMPLES) {
    return false;
  }

  enum {
    HTTP_PAYLOAD_MAX_BYTES = PROMPT_CAPTURE_MAX_SAMPLES * sizeof(int16_t) +
                             PROMPT_WAV_HEADER_SIZE,
  };

  static uint8_t payload[HTTP_PAYLOAD_MAX_BYTES];
  uint32_t pcm_bytes = sample_count * sizeof(int16_t);
  uint32_t total_bytes = PROMPT_WAV_HEADER_SIZE + pcm_bytes;

  memset(payload, 0, sizeof(payload));
  payload[0] = 'R';
  payload[1] = 'I';
  payload[2] = 'F';
  payload[3] = 'F';
  write_u32_le(&payload[4], pcm_bytes + 36U);
  payload[8] = 'W';
  payload[9] = 'A';
  payload[10] = 'V';
  payload[11] = 'E';

  payload[12] = 'f';
  payload[13] = 'm';
  payload[14] = 't';
  payload[15] = ' ';
  write_u32_le(&payload[16], 16U);
  write_u16_le(&payload[20], 1U);
  write_u16_le(&payload[22], (uint16_t)NUMBER_OF_CHANNELS);
  write_u32_le(&payload[24], SAMPLE_FREQUENCY);
  write_u32_le(&payload[28],
               (uint32_t)(SAMPLE_FREQUENCY * NUMBER_OF_CHANNELS * SAMPLE_BIT_WIDTH /
                          8U));
  write_u16_le(&payload[32], (uint16_t)(NUMBER_OF_CHANNELS * SAMPLE_BIT_WIDTH / 8U));
  write_u16_le(&payload[34], SAMPLE_BIT_WIDTH);

  payload[36] = 'd';
  payload[37] = 'a';
  payload[38] = 't';
  payload[39] = 'a';
  write_u32_le(&payload[40], pcm_bytes);

  memcpy(&payload[PROMPT_WAV_HEADER_SIZE], samples, pcm_bytes);

  for (uint32_t retry = 0U; retry <= PROMPT_UPLOAD_RETRY_MAX; retry++) {
    char body[128];
    http_get_result_t res = {0};
    int rc = http_post_ipv4(SERVER_ADDR, PROMPT_UPLOAD_HTTP_PORT,
                           PROMPT_UPLOAD_HTTP_PATH, payload,
                           total_bytes, "audio/wav", body, sizeof(body), &res);

    if ((rc == 0) && (res.status_code >= 200) && (res.status_code < 300)) {
      printk("prompt: uploaded capture len=%u status=%d body=%s\n", sample_count,
             res.status_code, body);
      return true;
    }

    printk("prompt: upload failed rc=%d status=%d retry=%u\n", rc,
           res.status_code, retry);
    if (retry < PROMPT_UPLOAD_RETRY_MAX) {
      k_msleep(PROMPT_UPLOAD_RETRY_DELAY_MS);
    }
  }

  return false;
}

static void audio_prompt_upload_entry(void *arg1, void *arg2, void *arg3) {
  ARG_UNUSED(arg1);
  ARG_UNUSED(arg2);
  ARG_UNUSED(arg3);

  while (1) {
    prompt_upload_item_t item = {0};
    int rc = k_msgq_get(&prompt_upload_msgq, &item, K_FOREVER);

    if (rc != 0) {
      continue;
    }

    if (!audio_prompt_send_capture_http(item.samples, item.sample_count)) {
      printk("prompt upload thread: failed seq=%u len=%u\n", item.seq_no,
             item.sample_count);
    } else {
      printk("prompt upload thread: complete seq=%u len=%u\n", item.seq_no,
             item.sample_count);
    }
    if (k_msgq_num_used_get(&prompt_upload_msgq) == 0U) {
      prompt_upload_in_flight = false;
    }
  }
}

static void audio_prompt_start_uploader_thread(void) {
  if (prompt_upload_thread_started) {
    return;
  }

  prompt_upload_thread_started = true;
  k_thread_create(&prompt_upload_thread, prompt_upload_stack,
                  K_THREAD_STACK_SIZEOF(prompt_upload_stack),
                  audio_prompt_upload_entry, NULL, NULL, NULL,
                  PROMPT_UPLOAD_THREAD_PRIORITY, 0, K_NO_WAIT);
  k_thread_name_set(&prompt_upload_thread, "prompt_upload");
  printk("prompt: upload worker thread started\n");
}

static bool audio_prompt_queue_capture(const int16_t *samples,
                                      uint32_t sample_count) {
  if (samples == NULL || sample_count == 0U ||
      sample_count > PROMPT_CAPTURE_MAX_SAMPLES) {
    return false;
  }

  if (prompt_upload_in_flight) {
    printk("prompt: upload in flight, drop capture seq=%u len=%u\n",
           prompt_upload_seq + 1U, sample_count);
    return false;
  }

  memcpy(prompt_upload_buffer, samples,
         sample_count * sizeof(int16_t));

  prompt_upload_item_t item = {0};

  item.seq_no = ++prompt_upload_seq;
  item.sample_count = sample_count;
  item.samples = prompt_upload_buffer;

  int rc = k_msgq_put(&prompt_upload_msgq, &item, K_NO_WAIT);
  if (rc != 0) {
    printk("prompt: queue full, drop capture seq=%u len=%u rc=%d\n", item.seq_no,
           sample_count, rc);
    return false;
  } else {
    prompt_upload_in_flight = true;
    printk("prompt: queued seq=%u len=%u\n", item.seq_no, sample_count);
    return true;
  }
}

static void audio_prompt_start(void) {
  audio_prompt_control_set_paused(true);
  prompt_pending = false;
  prompt_active = true;
  prompt_state = PROMPT_STATE_RECORDING;
  prompt_capture_count = 0U;
  prompt_recorded_len = 0U;
  prompt_capture_wait_start_ms = 0U;
  prompt_capture_segment_index = 0U;
  prompt_src_len = 0U;
  prompt_src_ptr = NULL;
  prompt_src_index = 0U;
  prompt_repeat_remaining = 0U;
  prompt_resample_accum = 0U;
  prompt_last_play_samples = 0U;
  prompt_record_led_set(1U);
  kws_pipeline_set_input_paused(true);
  printk("prompt: capture_start\n");
}

static void audio_prompt_start_output_mode(void) {
  audio_prompt_control_set_paused(true);
  if (prompt_active || prompt_output_active) {
    return;
  }

  if (audio_prompt_output_http_open() != 0) {
    printk("prompt: failed to open output HTTP session\n");
    audio_prompt_control_set_paused(false);
    return;
  }

  prompt_output_active = true;
  prompt_output_request = false;
  prompt_output_segment = 0U;
  prompt_last_play_samples = 0U;
  prompt_src_ptr = NULL;
  prompt_src_len = 0U;
  prompt_src_index = 0U;
  prompt_repeat_remaining = 0U;
  prompt_resample_accum = 0U;
  prompt_capture_count = 0U;
  prompt_capture_segment_index = 0U;
  prompt_recorded_len = 0U;
  prompt_capture_wait_start_ms = 0U;
  prompt_pending = false;
  prompt_state = PROMPT_STATE_OUTPUT_PLAYBACK;
  prompt_active = true;
  prompt_record_led_set(1U);
  kws_pipeline_set_input_paused(true);
  printk("prompt: output_start\n");
}

static void audio_prompt_stop(void) {
  audio_prompt_control_set_paused(false);
  audio_prompt_output_http_close();
  prompt_state = PROMPT_STATE_IDLE;
  prompt_active = false;
  prompt_output_active = false;
  prompt_output_request = false;
  prompt_pending = false;
  prompt_src_ptr = NULL;
  prompt_src_len = 0U;
  prompt_capture_count = 0U;
  prompt_src_index = 0U;
  prompt_repeat_remaining = 0U;
  prompt_resample_accum = 0U;
  prompt_src_sample_rate = 0U;
  prompt_capture_wait_start_ms = 0U;
  prompt_record_led_set(0U);
  kws_pipeline_set_input_paused(false);
  printk("prompt: done samples=%u\n", prompt_last_play_samples);
}

static void audio_prompt_fill_output_block(int16_t *dst, uint32_t dst_samples) {
  if (prompt_output_segment >= PROMPT_OUTPUT_SEGMENTS) {
    audio_prompt_stop();
    return;
  }

  if ((prompt_src_ptr == NULL) || (prompt_src_len == 0U) ||
      (prompt_src_index >= prompt_src_len)) {
    uint32_t got = 0U;
    if (audio_prompt_fetch_output_chunk(prompt_output_segment, prompt_output_buffer,
                                       PROMPT_CAPTURE_MAX_SAMPLES, &got)) {
      prompt_output_segment++;
      prompt_src_ptr = prompt_output_buffer;
      prompt_src_len = got;
      prompt_src_index = 0U;
      prompt_resample_accum = 0U;
      printk("prompt: output segment=%u/%u len=%u\n",
             prompt_output_segment, PROMPT_OUTPUT_SEGMENTS, got);
    } else {
      printk("prompt: output segment=%u fetch failed\n", prompt_output_segment);
      audio_prompt_stop();
      return;
    }
  }

  if ((prompt_src_ptr == NULL) || (prompt_src_len == 0U) ||
      (prompt_src_index >= prompt_src_len)) {
    audio_prompt_stop();
    return;
  }

  for (uint32_t i = 0U; i < dst_samples; i++) {
    if (prompt_src_index < prompt_src_len) {
      dst[i] = prompt_src_ptr[prompt_src_index++];
      prompt_last_play_samples++;
    } else {
      dst[i] = 0;
    }
  }

  if (prompt_src_index >= prompt_src_len) {
    prompt_src_ptr = NULL;
  }

  if (prompt_output_segment >= PROMPT_OUTPUT_SEGMENTS &&
      prompt_src_index >= prompt_src_len) {
    audio_prompt_stop();
  }
}

static void audio_prompt_fill_block(int16_t *dst, uint32_t dst_samples) {
  if (prompt_state == PROMPT_STATE_WAITING_RESUME) {
    memset(dst, 0, dst_samples * sizeof(int16_t));

    if ((k_uptime_get() - prompt_capture_wait_start_ms) >=
        PROMPT_CAPTURE_PAUSE_MS) {
      audio_prompt_stop();
    }

    return;
  }

  uint32_t i = 0U;

  for (; i < dst_samples; i++) {
    while (1U) {
      if (prompt_src_ptr == NULL || prompt_src_len == 0U) {
        dst[i] = 0;
        for (; i < dst_samples; i++) {
          dst[i] = 0;
        }
        audio_prompt_stop();
        return;
      }

      if (prompt_src_index >= prompt_src_len) {
        if (prompt_state == PROMPT_STATE_PRESET_PLAYING &&
            prompt_recorded_len > 0U) {
          prompt_state = PROMPT_STATE_CAPTURE_PLAYING;
          prompt_src_ptr = prompt_capture_buffer;
          prompt_src_len = prompt_recorded_len;
          prompt_src_sample_rate = SAMPLE_FREQUENCY;
          prompt_src_index = 0U;
          prompt_resample_accum = 0U;
          printk("prompt: playback_switch to captured len=%u repeat=%u\n",
                 prompt_src_len, PROMPT_PLAY_REPEAT_COUNT);
        }

        if (prompt_repeat_remaining > 1U) {
          prompt_repeat_remaining--;
          prompt_src_index = 0U;
          prompt_resample_accum = 0U;
          printk("prompt: playback_repeat remaining=%u/%u\n",
                 prompt_repeat_remaining, PROMPT_PLAY_REPEAT_COUNT);
          continue;
        }

        dst[i] = 0;
        for (; i < dst_samples; i++) {
          dst[i] = 0;
        }
        audio_prompt_stop();
        return;
      }

      dst[i] = prompt_src_ptr[prompt_src_index];
      prompt_last_play_samples++;
      prompt_resample_accum += prompt_src_sample_rate;

      while (prompt_resample_accum >= SAMPLE_FREQUENCY) {
        prompt_resample_accum -= SAMPLE_FREQUENCY;
        prompt_src_index++;
        if (prompt_src_index >= prompt_src_len) {
          break;
        }
      }
      break;
    }
  }

  for (; i < dst_samples; i++) {
    dst[i] = 0;
  }
}

void audio_prompt_request_greeting(void) {
  if (prompt_pending || prompt_active || PROMPT_CAPTURE_MAX_SAMPLES == 0U) {
    return;
  }

  audio_prompt_control_set_paused(true);
  printk("prompt: request\n");
  prompt_pending = true;
}

bool audio_prompt_is_busy(void) {
  return prompt_pending || prompt_active || prompt_output_active ||
         prompt_upload_in_flight;
}

static void audio_prompt_start_control_thread(void) {
  if (prompt_control_thread_started) {
    return;
  }

  prompt_control_thread_started = true;
  k_thread_create(&prompt_control_thread, prompt_control_stack,
                  K_THREAD_STACK_SIZEOF(prompt_control_stack),
                  audio_prompt_control_entry, NULL, NULL, NULL,
                  PROMPT_CONTROL_THREAD_PRIORITY, 0, K_NO_WAIT);
  k_thread_name_set(&prompt_control_thread, "prompt_control");
  printk("prompt: control worker thread started\n");
}

bool audio_app_init(struct audio_app *app) {
  if (app == NULL) {
    return false;
  }

#if DT_NODE_HAS_STATUS(I2S_RX_NODE, okay) &&                                   \
    DT_NODE_HAS_STATUS(I2S_TX_NODE, okay)
  app->i2s_dev_rx = DEVICE_DT_GET(I2S_RX_NODE);
  app->i2s_dev_tx = DEVICE_DT_GET(I2S_TX_NODE);
#else
  printk("I2S RX/TX nodes are disabled in devicetree\n");
  return false;
#endif

  if (!audio_internal_init_buttons()) {
    return false;
  }

  if (!device_is_ready(app->i2s_dev_rx)) {
    printk("%s is not ready\n", app->i2s_dev_rx->name);
    return false;
  }

  if (app->i2s_dev_rx != app->i2s_dev_tx && !device_is_ready(app->i2s_dev_tx)) {
    printk("%s is not ready\n", app->i2s_dev_tx->name);
    return false;
  }

  app->config.word_size = SAMPLE_BIT_WIDTH;
  app->config.channels = NUMBER_OF_CHANNELS;
  app->config.format = I2S_FMT_DATA_FORMAT_I2S;
  app->config.options = I2S_OPT_BIT_CLK_MASTER | I2S_OPT_FRAME_CLK_MASTER;
  app->config.frame_clk_freq = SAMPLE_FREQUENCY;
  app->config.mem_slab = audio_internal_mem_slab();
  app->config.block_size = BLOCK_SIZE;
  app->config.timeout = I2S_TIMEOUT_MS;
  prompt_record_led_init();
  prompt_state = PROMPT_STATE_IDLE;
  prompt_output_request = false;
  prompt_output_active = false;
  prompt_control_paused = false;
  prompt_output_http_fd = -1;
  audio_prompt_start_uploader_thread();
  audio_prompt_start_control_thread();

  return audio_internal_configure_streams(app->i2s_dev_rx, app->i2s_dev_tx,
                                          &app->config);
}

bool audio_run_streaming(struct audio_app *app, audio_capture_hook_t capture_hook) {
  if (app == NULL) {
    return false;
  }

  struct k_sem *toggle_transfer = audio_internal_toggle_transfer_sem();
  printk("audio streaming: waiting start semaphore\n");

  k_sem_take(toggle_transfer, K_FOREVER);
  printk("audio streaming: semaphore acquired\n");

  if (!audio_internal_prepare_transfer(app->i2s_dev_tx)) {
    printk("audio streaming: prepare transfer failed\n");
    return false;
  }
  printk("audio streaming: prepare transfer ok\n");

  if (!audio_internal_trigger_command(app->i2s_dev_rx, app->i2s_dev_tx,
                                      I2S_TRIGGER_START)) {
    printk("audio streaming: trigger START failed\n");
    return false;
  }
  printk("audio streaming: trigger START ok\n");

  printk("Streams started\n");

  while (k_sem_take(toggle_transfer, K_NO_WAIT) != 0) {
    void *mem_block;
    uint32_t block_size;
    uint32_t sample_count;
    int ret = i2s_read(app->i2s_dev_rx, &mem_block, &block_size);

    if (ret < 0) {
      printk("Failed to read data: %d\n", ret);
      break;
    }

    if (prompt_output_request && !prompt_active &&
        prompt_state == PROMPT_STATE_IDLE) {
      audio_prompt_start_output_mode();
    }

    if (prompt_pending && !prompt_active) {
      audio_prompt_start();
    }

    sample_count = block_size / sizeof(int16_t);

    if (prompt_state == PROMPT_STATE_RECORDING) {
      uint32_t remain = PROMPT_CAPTURE_MAX_SAMPLES - prompt_capture_count;
      if (remain > 0U) {
        uint32_t copy_count =
            (sample_count < remain) ? sample_count : remain;
        memcpy(prompt_capture_buffer + prompt_capture_count, mem_block,
               copy_count * sizeof(int16_t));
        prompt_capture_count += copy_count;

        if ((prompt_capture_count % PROMPT_CAPTURE_PROGRESS_INTERVAL_SAMPLES == 0U) ||
            (prompt_capture_count >= PROMPT_CAPTURE_MAX_SAMPLES)) {
          printk("prompt: recording %u / %u\n", prompt_capture_count,
                 PROMPT_CAPTURE_MAX_SAMPLES);
        }
      }

      if (prompt_capture_count >= PROMPT_CAPTURE_MAX_SAMPLES) {
        prompt_recorded_len = prompt_capture_count;
        if (audio_prompt_queue_capture(prompt_capture_buffer, prompt_recorded_len)) {
          prompt_capture_segment_index++;
          if (prompt_capture_segment_index < PROMPT_CAPTURE_SEGMENTS) {
            prompt_capture_count = 0U;
            printk("prompt: segment %u/%u queued\n",
                   prompt_capture_segment_index, PROMPT_CAPTURE_SEGMENTS);
          } else {
            prompt_state = PROMPT_STATE_WAITING_RESUME;
            prompt_capture_wait_start_ms = k_uptime_get();
            printk("prompt: capture done. wait %ums before resume\n",
                   PROMPT_CAPTURE_PAUSE_MS);
          }
        } else {
          printk("prompt: dropped segment %u/%u\n",
                 prompt_capture_segment_index + 1U, PROMPT_CAPTURE_SEGMENTS);
          prompt_state = PROMPT_STATE_WAITING_RESUME;
          prompt_capture_wait_start_ms = k_uptime_get();
          printk("prompt: capture done. wait %ums before resume\n",
                 PROMPT_CAPTURE_PAUSE_MS);
        }
      }
    }

    if (!prompt_active && capture_hook != NULL) {
      capture_hook((const int16_t *)mem_block, sample_count);
    }

    if (prompt_active) {
      if (prompt_state == PROMPT_STATE_RECORDING) {
        for (uint32_t i = 0U; i < sample_count; i++) {
          ((int16_t *)mem_block)[i] = 0;
        }
      } else if (prompt_state == PROMPT_STATE_OUTPUT_PLAYBACK) {
        audio_prompt_fill_output_block((int16_t *)mem_block, sample_count);
      } else {
        audio_prompt_fill_block((int16_t *)mem_block, sample_count);
      }
    } else {
      audio_internal_process_block_data(mem_block, SAMPLES_PER_BLOCK);
    }

    ret = i2s_write(app->i2s_dev_tx, mem_block, block_size);
    if (ret < 0) {
      printk("Failed to write data: %d\n", ret);
      break;
    }
  }

  if (!audio_internal_trigger_command(app->i2s_dev_rx, app->i2s_dev_tx,
                                      I2S_TRIGGER_DROP)) {
    return false;
  }

  printk("Streams stopped\n");
  return true;
}
