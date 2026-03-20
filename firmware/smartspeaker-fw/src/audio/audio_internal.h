#ifndef SMART_SPEAKER_AUDIO_INTERNAL_H_
#define SMART_SPEAKER_AUDIO_INTERNAL_H_

#include <stdbool.h>
#include <stdint.h>
#include <zephyr/drivers/i2s.h>
#include <zephyr/kernel.h>

bool audio_internal_init_buttons(void);
void audio_internal_process_block_data(void *mem_block, uint32_t sample_count);

bool audio_internal_configure_streams(const struct device *i2s_dev_rx,
                                      const struct device *i2s_dev_tx,
                                      const struct i2s_config *config);
bool audio_internal_prepare_transfer(const struct device *i2s_dev_tx);
bool audio_internal_trigger_command(const struct device *i2s_dev_rx,
                                    const struct device *i2s_dev_tx,
                                    enum i2s_trigger_cmd cmd);

struct k_mem_slab *audio_internal_mem_slab(void);
struct k_sem *audio_internal_toggle_transfer_sem(void);

#endif /* SMART_SPEAKER_AUDIO_INTERNAL_H_ */
