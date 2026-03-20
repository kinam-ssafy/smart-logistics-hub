#include <string.h>
#include <zephyr/drivers/gpio.h>
#include <zephyr/drivers/i2s.h>
#include <zephyr/kernel.h>
#include <zephyr/sys/printk.h>

#include "audio_internal.h"
#include "config.h"

#define SW0_NODE DT_ALIAS(sw0)
#ifdef CONFIG_TOGGLE_ECHO_EFFECT_SW0
static struct gpio_dt_spec sw0_spec = GPIO_DT_SPEC_GET(SW0_NODE, gpios);
#endif

/* NUCLEO-H723ZG has one user button, so SW1 maps to sw0 alias. */
#define SW1_NODE DT_ALIAS(sw0)
#ifdef CONFIG_STOP_START_STREAMS_SW1
static struct gpio_dt_spec sw1_spec = GPIO_DT_SPEC_GET(SW1_NODE, gpios);
#endif

K_MEM_SLAB_DEFINE_STATIC(mem_slab, BLOCK_SIZE, BLOCK_COUNT, 4);

static int16_t echo_block[SAMPLES_PER_BLOCK];
static volatile bool echo_enabled = false;
static K_SEM_DEFINE(toggle_transfer, 1, 1);

#ifdef CONFIG_TOGGLE_ECHO_EFFECT_SW0
static void sw0_handler(const struct device *dev, struct gpio_callback *cb,
                        uint32_t pins) {
  ARG_UNUSED(dev);
  ARG_UNUSED(cb);
  ARG_UNUSED(pins);

  echo_enabled = !echo_enabled;
  printk("Echo %sabled\n", (echo_enabled ? "en" : "dis"));
}
#endif

#ifdef CONFIG_STOP_START_STREAMS_SW1
static void sw1_handler(const struct device *dev, struct gpio_callback *cb,
                        uint32_t pins) {
  ARG_UNUSED(dev);
  ARG_UNUSED(cb);
  ARG_UNUSED(pins);

  k_sem_give(&toggle_transfer);
}
#endif

struct k_mem_slab *audio_internal_mem_slab(void) { return &mem_slab; }

struct k_sem *audio_internal_toggle_transfer_sem(void) {
  return &toggle_transfer;
}

bool audio_internal_init_buttons(void) {
  int ret;

#ifdef CONFIG_TOGGLE_ECHO_EFFECT_SW0
  static struct gpio_callback sw0_cb_data;

  if (!gpio_is_ready_dt(&sw0_spec)) {
    printk("%s is not ready\n", sw0_spec.port->name);
    return false;
  }

  ret = gpio_pin_configure_dt(&sw0_spec, GPIO_INPUT);
  if (ret < 0) {
    printk("Failed to configure %s pin %d: %d\n", sw0_spec.port->name,
           sw0_spec.pin, ret);
    return false;
  }

  ret = gpio_pin_interrupt_configure_dt(&sw0_spec, GPIO_INT_EDGE_TO_ACTIVE);
  if (ret < 0) {
    printk("Failed to configure interrupt on %s pin %d: %d\n",
           sw0_spec.port->name, sw0_spec.pin, ret);
    return false;
  }

  gpio_init_callback(&sw0_cb_data, sw0_handler, BIT(sw0_spec.pin));
  gpio_add_callback(sw0_spec.port, &sw0_cb_data);
#endif

#ifdef CONFIG_STOP_START_STREAMS_SW1
  static struct gpio_callback sw1_cb_data;

  if (!gpio_is_ready_dt(&sw1_spec)) {
    printk("%s is not ready\n", sw1_spec.port->name);
    return false;
  }

  ret = gpio_pin_configure_dt(&sw1_spec, GPIO_INPUT);
  if (ret < 0) {
    printk("Failed to configure %s pin %d: %d\n", sw1_spec.port->name,
           sw1_spec.pin, ret);
    return false;
  }

  ret = gpio_pin_interrupt_configure_dt(&sw1_spec, GPIO_INT_EDGE_TO_ACTIVE);
  if (ret < 0) {
    printk("Failed to configure interrupt on %s pin %d: %d\n",
           sw1_spec.port->name, sw1_spec.pin, ret);
    return false;
  }

  gpio_init_callback(&sw1_cb_data, sw1_handler, BIT(sw1_spec.pin));
  gpio_add_callback(sw1_spec.port, &sw1_cb_data);
#endif

  (void)ret;
  return true;
}

void audio_internal_process_block_data(void *mem_block, uint32_t sample_count) {
  static bool clear_echo_block;

  if (echo_enabled) {
    for (uint32_t i = 0; i < sample_count; i++) {
      int16_t *sample = &((int16_t *)mem_block)[i];
      *sample += echo_block[i];
      *sample /= OUTPUT_GAIN_DIV;
      echo_block[i] = (*sample) / 2;
    }
    clear_echo_block = true;
  } else if (clear_echo_block) {
    clear_echo_block = false;
    memset(echo_block, 0, sizeof(echo_block));
  }
}

bool audio_internal_configure_streams(const struct device *i2s_dev_rx,
                                      const struct device *i2s_dev_tx,
                                      const struct i2s_config *config) {
  int ret;
  struct i2s_config rx_config = *config;
  struct i2s_config tx_config = *config;

  if (i2s_dev_rx == i2s_dev_tx) {
    ret = i2s_configure(i2s_dev_rx, I2S_DIR_BOTH, config);
    if (ret == 0) {
      return true;
    }
    if (ret != -ENOSYS) {
      printk("Failed to configure streams: %d\n", ret);
      return false;
    }
  }

  rx_config.options = I2S_OPT_BIT_CLK_SLAVE | I2S_OPT_FRAME_CLK_SLAVE;
  tx_config.options = I2S_OPT_BIT_CLK_MASTER | I2S_OPT_FRAME_CLK_MASTER;

  ret = i2s_configure(i2s_dev_rx, I2S_DIR_RX, &rx_config);
  if (ret < 0) {
    printk("Failed to configure RX stream: %d\n", ret);
    return false;
  }

  ret = i2s_configure(i2s_dev_tx, I2S_DIR_TX, &tx_config);
  if (ret < 0) {
    printk("Failed to configure TX stream: %d\n", ret);
    return false;
  }

  return true;
}

bool audio_internal_prepare_transfer(const struct device *i2s_dev_tx) {
  printk("i2s init: preparing tx blocks count=%d\n", INITIAL_BLOCKS);
  for (int i = 0; i < INITIAL_BLOCKS; i++) {
    void *mem_block;
    int ret = k_mem_slab_alloc(&mem_slab, &mem_block, K_NO_WAIT);
    if (ret < 0) {
      printk("Failed to allocate TX block %d: %d\n", i, ret);
      return false;
    }
    printk("i2s init: prepared tx block %d @%p\n", i, mem_block);

    memset(mem_block, 0, BLOCK_SIZE);
    ret = i2s_write(i2s_dev_tx, mem_block, BLOCK_SIZE);
    if (ret < 0) {
      printk("Failed to write block %d: %d\n", i, ret);
      return false;
    }
  }

  return true;
}

bool audio_internal_trigger_command(const struct device *i2s_dev_rx,
                                    const struct device *i2s_dev_tx,
                                    enum i2s_trigger_cmd cmd) {
  int ret;
  printk("i2s trigger: cmd=%d (%s)\n", (int)cmd,
         (i2s_dev_rx == i2s_dev_tx) ? "both" : "separate");

  if (i2s_dev_rx == i2s_dev_tx) {
    ret = i2s_trigger(i2s_dev_rx, I2S_DIR_BOTH, cmd);
    if (ret == 0) {
      printk("i2s trigger success (both), cmd=%d\n", (int)cmd);
      return true;
    }
    if (ret != -ENOSYS) {
      printk("Failed to trigger command %d: %d\n", cmd, ret);
      return false;
    }
  }

  ret = i2s_trigger(i2s_dev_rx, I2S_DIR_RX, cmd);
  if (ret < 0) {
    printk("Failed to trigger command %d on RX: %d\n", cmd, ret);
    printk("i2s trigger: RX failed cmd=%d\n", (int)cmd);
    return false;
  }

  ret = i2s_trigger(i2s_dev_tx, I2S_DIR_TX, cmd);
  if (ret < 0) {
    printk("Failed to trigger command %d on TX: %d\n", cmd, ret);
    printk("i2s trigger: TX failed cmd=%d\n", (int)cmd);
    return false;
  }

  printk("i2s trigger success: cmd=%d\n", (int)cmd);
  return true;
}
