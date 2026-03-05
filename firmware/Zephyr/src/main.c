#include <zephyr/kernel.h>
#include <zephyr/device.h>
#include <zephyr/drivers/gpio.h>

/* NUCLEO-H723ZG user LEDs (Zephyr DTS 기본):
 * LD1 = PB0, LD2 = PE1, LD3 = PB14  :contentReference[oaicite:3]{index=3}
 * 단, LD1은 보드 솔더브릿지에 따라 PA5(D13)로 바뀔 수 있음 :contentReference[oaicite:4]{index=4}
 */

static const struct device *gpioa;
static const struct device *gpiob;
static const struct device *gpioe;

static void safe_cfg(const struct device *port, gpio_pin_t pin)
{
	if (port && device_is_ready(port)) {
		gpio_pin_configure(port, pin, GPIO_OUTPUT_INACTIVE);
	}
}

static void safe_tgl(const struct device *port, gpio_pin_t pin)
{
	if (port && device_is_ready(port)) {
		gpio_pin_toggle(port, pin);
	}
}

int main(void)
{
	gpioa = DEVICE_DT_GET(DT_NODELABEL(gpioa));
	gpiob = DEVICE_DT_GET(DT_NODELABEL(gpiob));
	gpioe = DEVICE_DT_GET(DT_NODELABEL(gpioe));

	/* 후보 핀 4개 모두 출력으로 설정 */
	safe_cfg(gpiob, 0);   /* LD1 후보(Zephyr 기본) */
	safe_cfg(gpioa, 5);   /* LD1 후보(D13) */
	safe_cfg(gpioe, 1);   /* LD2 */
	safe_cfg(gpiob, 14);  /* LD3 */

	/* 부팅 마크: 2번 빠르게(모든 후보 핀 동시에) */
	for (int i = 0; i < 2; i++) {
		safe_tgl(gpiob, 0);
		safe_tgl(gpioa, 5);
		safe_tgl(gpioe, 1);
		safe_tgl(gpiob, 14);
		k_msleep(80);

		safe_tgl(gpiob, 0);
		safe_tgl(gpioa, 5);
		safe_tgl(gpioe, 1);
		safe_tgl(gpiob, 14);
		k_msleep(80);
	}

	/* 계속 토글 */
	while (1) {
		safe_tgl(gpiob, 0);
		safe_tgl(gpioa, 5);
		safe_tgl(gpioe, 1);
		safe_tgl(gpiob, 14);
		k_msleep(200);
	}
}