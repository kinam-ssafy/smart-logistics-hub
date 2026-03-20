#ifndef SMART_SPEAKER_AUDIO_H_
#define SMART_SPEAKER_AUDIO_H_

#include <stdbool.h>
#include <zephyr/drivers/i2s.h>

struct audio_app {
  const struct device *i2s_dev_rx;
  const struct device *i2s_dev_tx;
  struct i2s_config config;
};

bool audio_app_init(struct audio_app *app);
bool audio_run_streaming(struct audio_app *app);

#endif /* SMART_SPEAKER_AUDIO_H_ */
