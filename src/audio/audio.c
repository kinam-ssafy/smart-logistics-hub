/*
 * Copyright (c) 2021 Nordic Semiconductor ASA
 *
 * SPDX-License-Identifier: Apache-2.0
 */

#include <zephyr/drivers/i2s.h>
#include <zephyr/kernel.h>
#include <zephyr/sys/printk.h>
#include <string.h>

#include "../kws/kws_pipeline.h"
#include "audio.h"
#include "audio_internal.h"
#include "config.h"
#include "voice_promptWE.h"

#define PROMPT_CAPTURE_WINDOW_MS 500
#define PROMPT_CAPTURE_MAX_SAMPLES                                              \
  ((SAMPLE_FREQUENCY * PROMPT_CAPTURE_WINDOW_MS) / 1000U)
#define PROMPT_CAPTURE_PROGRESS_INTERVAL_SAMPLES                                  \
  ((SAMPLE_FREQUENCY + 3U) / 4U)
#define PROMPT_PLAY_REPEAT_COUNT 5U

typedef enum {
  PROMPT_STATE_IDLE = 0,
  PROMPT_STATE_RECORDING,
  PROMPT_STATE_PRESET_PLAYING,
  PROMPT_STATE_CAPTURE_PLAYING,
} audio_prompt_state_t;

static volatile bool prompt_pending;
static volatile bool prompt_active;
static audio_prompt_state_t prompt_state;
static int16_t prompt_capture_buffer[PROMPT_CAPTURE_MAX_SAMPLES];
static uint32_t prompt_capture_count;
static uint32_t prompt_recorded_len;
static const int16_t *prompt_src_ptr;
static uint32_t prompt_src_len;
static uint32_t prompt_src_index;
static uint32_t prompt_src_sample_rate;
static uint32_t prompt_last_play_samples;
static uint32_t prompt_repeat_remaining;
static uint32_t prompt_resample_accum;

static void audio_prompt_start(void) {
  prompt_pending = false;
  prompt_active = true;
  prompt_state = PROMPT_STATE_RECORDING;
  prompt_capture_count = 0U;
  prompt_recorded_len = 0U;
  prompt_src_len = 0U;
  prompt_src_ptr = NULL;
  prompt_src_index = 0U;
  prompt_repeat_remaining = 0U;
  prompt_resample_accum = 0U;
  prompt_last_play_samples = 0U;
  kws_pipeline_set_input_paused(true);
  printk("prompt: capture_start\n");
}

static void audio_prompt_stop(void) {
  prompt_state = PROMPT_STATE_IDLE;
  prompt_active = false;
  prompt_pending = false;
  prompt_src_ptr = NULL;
  prompt_src_len = 0U;
  prompt_capture_count = 0U;
  prompt_src_index = 0U;
  prompt_repeat_remaining = 0U;
  prompt_resample_accum = 0U;
  prompt_src_sample_rate = 0U;
  kws_pipeline_set_input_paused(false);
  printk("prompt: done samples=%u\n", prompt_last_play_samples);
}

static void audio_prompt_fill_block(int16_t *dst, uint32_t dst_samples) {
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
          prompt_repeat_remaining = PROMPT_PLAY_REPEAT_COUNT;
          prompt_resample_accum = 0U;
          printk("prompt: playback_switch to captured len=%u repeat=%u\n",
                 prompt_src_len, PROMPT_PLAY_REPEAT_COUNT);
          continue;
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

  printk("prompt: request\n");
  prompt_pending = true;
}

bool audio_prompt_is_busy(void) { return prompt_pending || prompt_active; }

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
  prompt_state = PROMPT_STATE_IDLE;

  return audio_internal_configure_streams(app->i2s_dev_rx, app->i2s_dev_tx,
                                          &app->config);
}

bool audio_run_streaming(struct audio_app *app, audio_capture_hook_t capture_hook) {
  if (app == NULL) {
    return false;
  }

  struct k_sem *toggle_transfer = audio_internal_toggle_transfer_sem();

  k_sem_take(toggle_transfer, K_FOREVER);

  if (!audio_internal_prepare_transfer(app->i2s_dev_tx)) {
    return false;
  }

  if (!audio_internal_trigger_command(app->i2s_dev_rx, app->i2s_dev_tx,
                                      I2S_TRIGGER_START)) {
    return false;
  }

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

        if (voice_prompt_pcm_len > 0U) {
          prompt_state = PROMPT_STATE_PRESET_PLAYING;
          prompt_src_ptr = voice_prompt_pcm;
          prompt_src_len = voice_prompt_pcm_len;
          prompt_src_sample_rate = voice_prompt_pcm_sample_rate;
          prompt_repeat_remaining = 1U;
          prompt_src_index = 0U;
          prompt_resample_accum = 0U;
          prompt_last_play_samples = 0U;
          printk("prompt: preset_start len=%u\n", prompt_src_len);
        } else {
          prompt_state = PROMPT_STATE_CAPTURE_PLAYING;
          prompt_src_ptr = prompt_capture_buffer;
          prompt_src_len = prompt_capture_count;
          prompt_src_sample_rate = SAMPLE_FREQUENCY;
          prompt_src_index = 0U;
          prompt_repeat_remaining = PROMPT_PLAY_REPEAT_COUNT;
          prompt_resample_accum = 0U;
          prompt_last_play_samples = 0U;
          printk("prompt: playback_start len=%u repeat=%u\n", prompt_src_len,
                 PROMPT_PLAY_REPEAT_COUNT);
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
