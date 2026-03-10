#include <math.h>
#include <stddef.h>
#include <string.h>

#include <arm_math.h>

#include "kws_preprocess.h"
#include "mel_weights_tf.h"

#define KWS_IN_SCALE 0.5847029089927673f
#define KWS_IN_ZERO 83
#define PI_F 3.14159265358979323846f

static int16_t pcm_ring[KWS_PCM_1S_SAMPLES];
static uint32_t pcm_filled;
static int64_t total_samples;
static int64_t next_frame_start;

static float hann_win[KWS_FRAME_LENGTH_SAMPLES];
static float dct_mat[KWS_NUM_MFCC][KWS_NUM_MEL_BINS];
static arm_rfft_fast_instance_f32 rfft;
static bool rfft_ready;

static float fft_in[KWS_FFT_LENGTH];
static float fft_out[KWS_FFT_LENGTH];
static float mag2[KWS_NUM_SPEC_BINS];
static float log_mel[KWS_NUM_MEL_BINS];
static float mfcc_frame_ring[KWS_NUM_FRAMES][KWS_NUM_MFCC];
static uint32_t mfcc_frame_wr;
static uint32_t mfcc_frame_filled;

static inline int clamp_i32(int v, int lo, int hi) {
  if (v < lo) {
    return lo;
  }
  if (v > hi) {
    return hi;
  }
  return v;
}

bool kws_preprocess_init(void) {
  for (uint32_t n = 0; n < KWS_FRAME_LENGTH_SAMPLES; n++) {
    float ang = 2.0f * PI_F * (float)n / (float)KWS_FRAME_LENGTH_SAMPLES;
    hann_win[n] = 0.5f - 0.5f * cosf(ang);
  }

  for (uint32_t k = 0; k < KWS_NUM_MFCC; k++) {
    float nmel = (float)KWS_NUM_MEL_BINS;
    float scale = (k == 0U) ? sqrtf(1.0f / nmel) : sqrtf(2.0f / nmel);
    for (uint32_t n = 0; n < KWS_NUM_MEL_BINS; n++) {
      float ang = PI_F / nmel * ((float)n + 0.5f) * (float)k;
      dct_mat[k][n] = scale * cosf(ang);
    }
  }

  rfft_ready = (arm_rfft_fast_init_f32(&rfft, KWS_FFT_LENGTH) == ARM_MATH_SUCCESS);
  pcm_filled = 0U;
  total_samples = 0;
  next_frame_start = 0;
  mfcc_frame_wr = 0U;
  mfcc_frame_filled = 0U;
  memset(pcm_ring, 0, sizeof(pcm_ring));
  return rfft_ready;
}

static int16_t pcm_at(int64_t abs_idx) {
  if (abs_idx < 0 || total_samples <= abs_idx) {
    return 0;
  }

  if ((total_samples - abs_idx) > (int64_t)KWS_PCM_1S_SAMPLES) {
    return 0;
  }

  return pcm_ring[(uint32_t)abs_idx % KWS_PCM_1S_SAMPLES];
}

static void compute_one_frame(int64_t frame_start) {
  float mfcc_vec[KWS_NUM_MFCC];

  memset(fft_in, 0, sizeof(fft_in));

  for (uint32_t n = 0; n < KWS_FRAME_LENGTH_SAMPLES; n++) {
    float x = (float)pcm_at(frame_start + (int64_t)n) / 32768.0f;
    fft_in[n] = x * hann_win[n];
  }

  arm_rfft_fast_f32(&rfft, fft_in, fft_out, 0);

  mag2[0] = fft_out[0] * fft_out[0];
  mag2[KWS_NUM_SPEC_BINS - 1U] = fft_out[1] * fft_out[1];
  for (uint32_t k = 1; k < (KWS_NUM_SPEC_BINS - 1U); k++) {
    float re = fft_out[2U * k];
    float im = fft_out[2U * k + 1U];
    mag2[k] = re * re + im * im;
  }

  for (uint32_t m = 0; m < KWS_NUM_MEL_BINS; m++) {
    float acc = 0.0f;
    for (uint32_t k = 0; k < KWS_NUM_SPEC_BINS; k++) {
      acc += mag2[k] * g_mel_w[m][k];
    }
    if (acc < 1e-12f) {
      acc = 1e-12f;
    }
    log_mel[m] = logf(acc);
  }

  for (uint32_t k = 0; k < KWS_NUM_MFCC; k++) {
    float s = 0.0f;
    for (uint32_t n = 0; n < KWS_NUM_MEL_BINS; n++) {
      s += log_mel[n] * dct_mat[k][n];
    }
    mfcc_vec[k] = s;
  }

  memcpy(mfcc_frame_ring[mfcc_frame_wr], mfcc_vec, sizeof(mfcc_vec));
  mfcc_frame_wr = (mfcc_frame_wr + 1U) % KWS_NUM_FRAMES;
  if (mfcc_frame_filled < KWS_NUM_FRAMES) {
    mfcc_frame_filled++;
  }
}

void kws_preprocess_push_samples(const int16_t *samples, uint32_t sample_count) {
  if (samples == NULL || sample_count == 0U) {
    return;
  }

  for (uint32_t i = 0; i < sample_count; i++) {
    pcm_ring[(uint32_t)total_samples % KWS_PCM_1S_SAMPLES] = samples[i];
    total_samples++;
    if (pcm_filled < KWS_PCM_1S_SAMPLES) {
      pcm_filled++;
    }
  }

  while ((next_frame_start + KWS_FRAME_LENGTH_SAMPLES) <= total_samples) {
    compute_one_frame(next_frame_start);
    next_frame_start += KWS_FRAME_STEP_SAMPLES;
  }
}

bool kws_preprocess_is_ready(void) { return mfcc_frame_filled >= KWS_NUM_FRAMES; }

bool kws_preprocess_build_input(int8_t *out_input, uint32_t out_count) {
  if (!rfft_ready || out_input == NULL || out_count < KWS_INPUT_SIZE ||
      !kws_preprocess_is_ready()) {
    return false;
  }

  uint32_t start = mfcc_frame_wr;
  for (uint32_t i = 0; i < KWS_INPUT_SIZE; i++) {
    uint32_t t = i / KWS_NUM_MFCC;
    uint32_t k = i % KWS_NUM_MFCC;
    uint32_t frame_idx = (start + t) % KWS_NUM_FRAMES;
    float v = mfcc_frame_ring[frame_idx][k];
    int q = (int)(v / KWS_IN_SCALE + (float)KWS_IN_ZERO +
                  ((v >= 0.0f) ? 0.5f : -0.5f));
    out_input[i] = (int8_t)clamp_i32(q, -128, 127);
  }

  return true;
}
