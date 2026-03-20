#ifndef SMART_SPEAKER_AUDIO_H_
#define SMART_SPEAKER_AUDIO_H_

#include <stdbool.h>
#include <stdint.h>
#include <zephyr/drivers/i2s.h>

struct audio_app {
  const struct device *i2s_dev_rx;
  const struct device *i2s_dev_tx;
  struct i2s_config config;
};

typedef void (*audio_capture_hook_t)(const int16_t *samples,
                                      uint32_t sample_count);

bool audio_app_init(struct audio_app *app);
bool audio_run_streaming(struct audio_app *app, audio_capture_hook_t capture_hook);
void audio_prompt_request_greeting(void);
bool audio_prompt_is_busy(void);

#endif /* SMART_SPEAKER_AUDIO_H_ */
