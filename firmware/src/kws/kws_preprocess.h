#ifndef SMART_SPEAKER_KWS_PREPROCESS_H_
#define SMART_SPEAKER_KWS_PREPROCESS_H_

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#define KWS_AUDIO_SR_HZ 16000U
#define KWS_FRAME_LENGTH_SAMPLES 640U
#define KWS_FRAME_STEP_SAMPLES 320U
#define KWS_NUM_FRAMES 49U
#define KWS_FFT_LENGTH 1024U
#define KWS_NUM_SPEC_BINS 513U
#define KWS_NUM_MEL_BINS 40U
#define KWS_NUM_MFCC 10U
#define KWS_PCM_1S_SAMPLES 16000U
#define KWS_INPUT_SIZE (KWS_NUM_FRAMES * KWS_NUM_MFCC)

bool kws_preprocess_init(void);
void kws_preprocess_push_samples(const int16_t *samples, uint32_t sample_count);
bool kws_preprocess_is_ready(void);
bool kws_preprocess_build_input(int8_t *out_input, uint32_t out_count);

#endif /* SMART_SPEAKER_KWS_PREPROCESS_H_ */
