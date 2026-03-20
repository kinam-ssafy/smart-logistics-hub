#include <inttypes.h>
#include <zephyr/drivers/gpio.h>
#include <zephyr/kernel.h>
#include <zephyr/sys/printk.h>
#include <zephyr/sys/util.h>

#include "button.h"

#define SW2_NODE DT_ALIAS(sw2)

#if !DT_NODE_HAS_STATUS_OKAY(SW2_NODE)
#error "sw2 devicetree alias is not defined"
#endif

static const struct gpio_dt_spec button =
    GPIO_DT_SPEC_GET_OR(SW2_NODE, gpios, {0});
static struct gpio_callback button_cb_data;
static struct gpio_dt_spec led =
    GPIO_DT_SPEC_GET_OR(DT_ALIAS(led0), gpios, {0});

static void button_pressed(const struct device *dev, struct gpio_callback *cb,
                           uint32_t pins) {
  ARG_UNUSED(dev);
  ARG_UNUSED(cb);
  ARG_UNUSED(pins);

  printk("Button pressed at %" PRIu32 "\n", k_cycle_get_32());

  if (led.port) {
    gpio_pin_toggle_dt(&led);
  }
}

bool button_led_init(void) {
  int ret;

  if (!gpio_is_ready_dt(&button)) {
    printk("Error: button device %s is not ready\n", button.port->name);
    return false;
  }

  ret = gpio_pin_configure_dt(&button, GPIO_INPUT);
  if (ret != 0) {
    printk("Error %d: failed to configure %s pin %d\n", ret, button.port->name,
           button.pin);
    return false;
  }

  ret = gpio_pin_interrupt_configure_dt(&button, GPIO_INT_EDGE_TO_ACTIVE);
  if (ret != 0) {
    printk("Error %d: failed to configure interrupt on %s pin %d\n", ret,
           button.port->name, button.pin);
    return false;
  }

  gpio_init_callback(&button_cb_data, button_pressed, BIT(button.pin));
  gpio_add_callback(button.port, &button_cb_data);
  printk("Set up button at %s pin %d\n", button.port->name, button.pin);

  if (led.port && !gpio_is_ready_dt(&led)) {
    printk("Error: LED device %s is not ready; ignoring it\n", led.port->name);
    led.port = NULL;
  }

  if (led.port) {
    ret = gpio_pin_configure_dt(&led, GPIO_OUTPUT);
    if (ret != 0) {
      printk("Error %d: failed to configure LED %s pin %d\n", ret,
             led.port->name, led.pin);
      led.port = NULL;
    } else {
      printk("Set up LED at %s pin %d\n", led.port->name, led.pin);
    }
  }

  return true;
}
