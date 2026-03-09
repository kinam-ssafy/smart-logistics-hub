/*
 * Copyright (c) 2021 Nordic Semiconductor ASA
 *
 * SPDX-License-Identifier: Apache-2.0
 */

#include <zephyr/drivers/i2s.h>
#include <zephyr/kernel.h>
#include <zephyr/sys/printk.h>

#include "audio.h"
#include "audio_internal.h"
#include "config.h"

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

  return audio_internal_configure_streams(app->i2s_dev_rx, app->i2s_dev_tx,
                                          &app->config);
}

bool audio_run_streaming(struct audio_app *app) {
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
    int ret = i2s_read(app->i2s_dev_rx, &mem_block, &block_size);

    if (ret < 0) {
      printk("Failed to read data: %d\n", ret);
      break;
    }

    audio_internal_process_block_data(mem_block, SAMPLES_PER_BLOCK);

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
