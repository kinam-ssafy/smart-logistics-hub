#ifndef SMART_SPEAKER_KWS_INFER_H_
#define SMART_SPEAKER_KWS_INFER_H_

#include <stdbool.h>
#include <stdint.h>

#define KWS_INFER_OUTPUT_SIZE 12U

#ifdef __cplusplus
extern "C" {
#endif

bool kws_infer_init(void);
bool kws_infer_run(const int8_t *input, uint32_t input_len, int8_t *output,
                   uint32_t output_len, int *argmax, int8_t *argmax_score);

#ifdef __cplusplus
}
#endif

#endif /* SMART_SPEAKER_KWS_INFER_H_ */
