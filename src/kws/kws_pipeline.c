#include <zephyr/kernel.h>
#include <zephyr/sys/printk.h>

#include "../audio/audio.h"
#include "../audio/config.h"
#include "kws_pipeline.h"
#include "kws_infer.h"
#include "kws_preprocess.h"

#define KWS_WORKER_STACK_SIZE 8192
#define KWS_WORKER_PRIORITY 7
#define KWS_PREPROCESS_PERIOD_MS 70
#define KWS_RESAMPLED_MAX ((SAMPLES_PER_BLOCK * KWS_AUDIO_SR_HZ) / SAMPLE_FREQUENCY + 8)
#define KWS_PROMPT_TRIGGER_CLASS 0
#define KWS_PROMPT_TRIGGER_SCORE 10
#define KWS_PROMPT_COOLDOWN_MS 1500
#define KWS_PROMPT_REARM_NONZERO_FRAMES 5

static bool pipeline_ready;
static int8_t model_input[KWS_INPUT_SIZE];
static int8_t model_output[KWS_INFER_OUTPUT_SIZE];
static uint32_t resample_accum;
static int16_t resampled_block[KWS_RESAMPLED_MAX];
static volatile bool input_paused;
static bool worker_started;
static struct k_thread worker_thread;
K_THREAD_STACK_DEFINE(worker_stack, KWS_WORKER_STACK_SIZE);
static int64_t last_prompt_req_ms;
static bool prompt_latched;
static uint8_t nonzero_pred_streak;

static void kws_worker(void *arg1, void *arg2, void *arg3) {
  ARG_UNUSED(arg1);
  ARG_UNUSED(arg2);
  ARG_UNUSED(arg3);

  while (1) {
    int64_t now_ms = k_uptime_get();
    int pred = -1;
    int8_t score = -128;

    if (input_paused) {
      printk("kws t=%lld paused\n", now_ms);
      k_sleep(K_MSEC(KWS_PREPROCESS_PERIOD_MS));
      continue;
    }

    if (pipeline_ready && kws_preprocess_build_input(model_input, KWS_INPUT_SIZE) &&
        kws_infer_run(model_input, KWS_INPUT_SIZE, model_output,
                      KWS_INFER_OUTPUT_SIZE, &pred, &score)) {
      if (pred != KWS_PROMPT_TRIGGER_CLASS) {
        if (nonzero_pred_streak < 255U) {
          nonzero_pred_streak++;
        }
        if (nonzero_pred_streak >= KWS_PROMPT_REARM_NONZERO_FRAMES) {
          prompt_latched = false;
        }
      } else {
        nonzero_pred_streak = 0U;
      }

      if (!prompt_latched && pred == KWS_PROMPT_TRIGGER_CLASS &&
          score >= KWS_PROMPT_TRIGGER_SCORE && !audio_prompt_is_busy() &&
          (now_ms - last_prompt_req_ms) > KWS_PROMPT_COOLDOWN_MS) {
        audio_prompt_request_greeting();
        last_prompt_req_ms = now_ms;
        prompt_latched = true;
      }

      printk(
          "kws t=%lld pred=%d score=%d out=[%d %d %d %d %d %d %d %d %d %d %d "
          "%d] in=[%d %d %d %d]\n",
          now_ms, pred, score, model_output[0], model_output[1], model_output[2],
          model_output[3], model_output[4], model_output[5], model_output[6],
          model_output[7], model_output[8], model_output[9], model_output[10],
          model_output[11], model_input[0], model_input[1], model_input[2],
          model_input[3]);
    } else {
      printk("kws t=%lld waiting\n", now_ms);
    }

    k_sleep(K_MSEC(KWS_PREPROCESS_PERIOD_MS));
  }
}

bool kws_pipeline_init(void) {
  pipeline_ready = kws_preprocess_init() && kws_infer_init();
  resample_accum = 0;
  input_paused = false;
  last_prompt_req_ms = 0;
  prompt_latched = false;
  nonzero_pred_streak = 0U;

  if (pipeline_ready && !worker_started) {
    k_thread_create(&worker_thread, worker_stack, KWS_WORKER_STACK_SIZE,
                    kws_worker, NULL, NULL, NULL, KWS_WORKER_PRIORITY, 0,
                    K_NO_WAIT);
    worker_started = true;
  }

  return pipeline_ready;
}

void kws_pipeline_feed(const int16_t *samples, uint32_t sample_count) {
  if (!pipeline_ready || input_paused) {
    return;
  }

#if SAMPLE_FREQUENCY == KWS_AUDIO_SR_HZ
  kws_preprocess_push_samples(samples, sample_count);
#else
  uint32_t out_count = 0;

  for (uint32_t i = 0; i < sample_count; i++) {
    resample_accum += KWS_AUDIO_SR_HZ;
    if (resample_accum >= SAMPLE_FREQUENCY) {
      resample_accum -= SAMPLE_FREQUENCY;
      if (out_count < KWS_RESAMPLED_MAX) {
        resampled_block[out_count++] = samples[i];
      }
    }
  }

  if (out_count > 0) {
    kws_preprocess_push_samples(resampled_block, out_count);
  }
#endif
}

void kws_pipeline_set_input_paused(bool paused) { input_paused = paused; }

bool kws_pipeline_is_input_paused(void) { return input_paused; }
