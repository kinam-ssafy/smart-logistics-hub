#ifndef SMART_SPEAKER_KWS_PIPELINE_H_
#define SMART_SPEAKER_KWS_PIPELINE_H_

#include <stdbool.h>
#include <stdint.h>

bool kws_pipeline_init(void);
void kws_pipeline_feed(const int16_t *samples, uint32_t sample_count);
void kws_pipeline_set_input_paused(bool paused);
bool kws_pipeline_is_input_paused(void);

#endif /* SMART_SPEAKER_KWS_PIPELINE_H_ */
