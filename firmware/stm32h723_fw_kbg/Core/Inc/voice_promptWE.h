#ifndef VOICE_PROMPT_H
#define VOICE_PROMPT_H

#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

extern const int16_t voice_promptWE_pcm[];
extern const uint32_t voice_promptWE_pcm_len;         // sample count
extern const uint32_t voice_promptWE_pcm_sample_rate; // Hz

#ifdef __cplusplus
}
#endif

#endif /* VOICE_PROMPT_H */
