/* USER CODE BEGIN Header */
/**
  ******************************************************************************
  * @file           : main.c
  * @brief          : Main program body
  ******************************************************************************
  * @attention
  *
  * Copyright (c) 2026 STMicroelectronics.
  * All rights reserved.
  *
  * This software is licensed under terms that can be found in the LICENSE file
  * in the root directory of this software component.
  * If no LICENSE file comes with this software, it is provided AS-IS.
  *
  ******************************************************************************
  */
/* USER CODE END Header */
/* Includes ------------------------------------------------------------------*/
#include "main.h"
#include "dma.h"
#include "sai.h"
#include "usart.h"
#include "gpio.h"

/* Private includes ----------------------------------------------------------*/
/* USER CODE BEGIN Includes */
#include <string.h>
#include <math.h>
#include <stdio.h>

#include "arm_math.h"

#include "ai_platform.h"
#include "ai_platform_interface.h"

#include "n.h"
#include "n_data.h"
/* USER CODE END Includes */

/* Private typedef -----------------------------------------------------------*/
/* USER CODE BEGIN PTD */

/* USER CODE END PTD */

/* Private define ------------------------------------------------------------*/
/* USER CODE BEGIN PD */

/* ===== 오디오 / 프레임 파라미터 (MLCommons tiny KWS ref) ===== */
#define AUDIO_SR_HZ                 (16000)

#define FRAME_LENGTH_SAMPLES        (640)     // 40ms
#define FRAME_STEP_SAMPLES          (320)     // 20ms
#define NUM_FRAMES                  (49)      // 1초 -> 49 frames (pad_end=False)
#define FFT_LENGTH                  (1024)    // stft fft_length=1024 -> 513 bins
#define NUM_SPEC_BINS               (513)
#define NUM_MEL_BINS                (40)
#define NUM_MFCC                    (10)
#define PCM_1S_SAMPLES              (16000)

/* ===== 모델 입력/출력 크기 ===== */
#define KWS_INPUT_SIZE              (NUM_FRAMES * NUM_MFCC)  // 49*10 = 490
#define KWS_NUM_CLASSES             (12)

/* ===== 모델 입력 quant (ipynb에서 확인한 값) =====
 * input quant: (0.5847029089927673, 83)
 * output quant: (0.00390625, -128)  <-- argmax에는 필요 없음
 */
#define KWS_IN_SCALE                (0.5847029089927673f)
#define KWS_IN_ZERO                 (83)

/* stop 클래스 인덱스 (현재 출력 로그 기준으로 11이 stop으로 보임) */
#define KWS_STOP_INDEX              (7)

/* stop 점수 임계값: int8 출력이 0 초과면 stop으로 간주 */
#define KWS_STOP_SCORE_THR          (50)
/* 추론 주기(ms): 너무 자주 돌리면 부담됨 (기본 200ms) */
#define KWS_INFER_PERIOD_MS         (50)

/* USER CODE END PD */

/* Private macro -------------------------------------------------------------*/
/* USER CODE BEGIN PM */

/* USER CODE END PM */

/* Private variables ---------------------------------------------------------*/

/* USER CODE BEGIN PV */
extern SAI_HandleTypeDef hsai_BlockA1;   // INMP441 RX + 클럭(Master RX)
extern SAI_HandleTypeDef hsai_BlockB1;   // MAX98357A TX (Slave TX)

/* DMA 버퍼 크기(32-bit word 단위). stereo frame = 2 word */
#define SAI_DMA_WORDS               (2048)
#define SAI_DMA_HALF_WORDS          (SAI_DMA_WORDS / 2)

/* A가 Master이고 B가 Synchronous Slave인 구성이라면,
 * A를 Enable 해야 BCLK/LRCLK가 나오는 경우가 있음.
 */
#define START_RX_FOR_CLOCK          (1)

/* 스피커는 계속 무음(0) 유지: 과열/잡음 방지 */
static uint32_t sai_tx_dma_buf[SAI_DMA_WORDS] __attribute__((aligned(32)));

#if (START_RX_FOR_CLOCK)
static uint32_t sai_rx_dma_buf[SAI_DMA_WORDS] __attribute__((aligned(32)));
#endif

/* TX 콜백 플래그(half/full) */
static volatile uint8_t tx_half_free  = 0;
static volatile uint8_t tx_full_free  = 0;

/* ===== 1초 PCM 링버퍼 ===== */
static int16_t  pcm_ring[PCM_1S_SAMPLES];
static uint32_t pcm_wr = 0;
static uint32_t pcm_filled = 0;

/* ===== MFCC/FFT 작업 버퍼 ===== */
static float    hann_win[FRAME_LENGTH_SAMPLES];
static uint16_t mel_bin_edges[NUM_MEL_BINS + 2];          // 42 edges
static float    dct_mat[NUM_MFCC][NUM_MEL_BINS];          // 10 x 40

static arm_rfft_fast_instance_f32 rfft;
static float fft_in[FFT_LENGTH];
static float fft_out[FFT_LENGTH];
static float mag2[NUM_SPEC_BINS];
static float mel[NUM_MEL_BINS];
static float log_mel[NUM_MEL_BINS];
static float mfcc[NUM_FRAMES][NUM_MFCC];

/* ===== Cube.AI I/O ===== */
static ai_handle g_ai = AI_HANDLE_NULL;

static ai_u8 g_activations[AI_N_DATA_ACTIVATIONS_SIZE] __attribute__((aligned(32)));
static ai_i8 g_in_data[KWS_INPUT_SIZE]  __attribute__((aligned(32)));   // int8 [490]
static ai_i8 g_out_data[KWS_NUM_CLASSES] __attribute__((aligned(32)));  // int8 [12]

static ai_buffer *g_ai_input = NULL;
static ai_buffer *g_ai_output = NULL;
static ai_u16 g_ai_input_num = 0;
static ai_u16 g_ai_output_num = 0;

static uint32_t last_infer_ms = 0;
/* USER CODE END PV */

/* Private function prototypes -----------------------------------------------*/
void SystemClock_Config(void);
static void MPU_Config(void);
/* USER CODE BEGIN PFP */
static void dcache_clean_by_addr(void *addr, uint32_t len_bytes);
static void dcache_invalidate_by_addr(void *addr, uint32_t len_bytes);

static void fill_silence(uint32_t start_word, uint32_t word_count);

static void dsp_init_tables(void);
static void mel_init_edges(void);
static void dct_init_matrix(void);

static void capture_rx_half_to_ring(uint32_t rx_start_word, uint32_t word_count);

static void mfcc_extract_49x10(const int16_t *pcm_1s);
static void quantize_mfcc_to_int8(void);

static void ai_init_or_die(void);
static int  ai_run_and_get_argmax(void);

static void led_set_down(uint8_t on);

static void uart_send_scores_12(int pred);
/* USER CODE END PFP */

/* Private user code ---------------------------------------------------------*/
/* USER CODE BEGIN 0 */
/* SCB_*Cache_by_Addr는 32-byte 정렬 필요 */
static void dcache_clean_by_addr(void *addr, uint32_t len_bytes)
{
    uint32_t a = (uint32_t)addr;
    uint32_t start = a & ~((uint32_t)32 - 1U);
    uint32_t end = (a + len_bytes + 31U) & ~((uint32_t)32 - 1U);
    uint32_t size = end - start;
    SCB_CleanDCache_by_Addr((uint32_t*)start, (int32_t)size);
}

static void dcache_invalidate_by_addr(void *addr, uint32_t len_bytes)
{
    uint32_t a = (uint32_t)addr;
    uint32_t start = a & ~((uint32_t)32 - 1U);
    uint32_t end = (a + len_bytes + 31U) & ~((uint32_t)32 - 1U);
    uint32_t size = end - start;
    SCB_InvalidateDCache_by_Addr((uint32_t*)start, (int32_t)size);
}

static void fill_silence(uint32_t start_word, uint32_t word_count)
{
    memset(&sai_tx_dma_buf[start_word], 0, word_count * sizeof(uint32_t));
    dcache_clean_by_addr(&sai_tx_dma_buf[start_word], word_count * sizeof(uint32_t));
}

static void uart_send_scores_12(int pred)
{
    static char line[256];
    int len = 0;

    len += snprintf(line + len, (int)(sizeof(line) - len), "pred=%d out:", pred);
    for (int i = 0; i < KWS_NUM_CLASSES; i++)
    {
        len += snprintf(line + len, (int)(sizeof(line) - len), " %d", (int)g_out_data[i]);
    }
    len += snprintf(line + len, (int)(sizeof(line) - len), "\r\n");

    HAL_UART_Transmit(&huart3, (uint8_t*)line, (uint16_t)len, 100);
}

/* ===== DSP 테이블 초기화 ===== */
static float hz_to_mel(float hz)
{
    return 2595.0f * log10f(1.0f + hz / 700.0f);
}

static float mel_to_hz(float melv)
{
    return 700.0f * (powf(10.0f, melv / 2595.0f) - 1.0f);
}

static void mel_init_edges(void)
{
    /* TF 설정과 동일:
       num_mel_bins=40, fmin=20Hz, fmax=4000Hz, sr=16000, fft_length=1024
    */
    const float fmin = 20.0f;
    const float fmax = 4000.0f;

    float mel_min = hz_to_mel(fmin);
    float mel_max = hz_to_mel(fmax);

    for (int i = 0; i < (NUM_MEL_BINS + 2); i++)
    {
        float t = (float)i / (float)(NUM_MEL_BINS + 1);
        float melv = mel_min + (mel_max - mel_min) * t;
        float hz = mel_to_hz(melv);

        int bin = (int)floorf((hz * (float)FFT_LENGTH) / (float)AUDIO_SR_HZ);
        if (bin < 0) bin = 0;
        if (bin > (NUM_SPEC_BINS - 1)) bin = (NUM_SPEC_BINS - 1);

        mel_bin_edges[i] = (uint16_t)bin;
    }

    /* edge가 같은 값으로 뭉치지 않도록 최소 보정(아주 드물게 발생) */
    for (int i = 1; i < (NUM_MEL_BINS + 2); i++)
    {
        if (mel_bin_edges[i] <= mel_bin_edges[i-1])
            mel_bin_edges[i] = mel_bin_edges[i-1] + 1;
        if (mel_bin_edges[i] > (NUM_SPEC_BINS - 1))
            mel_bin_edges[i] = (NUM_SPEC_BINS - 1);
    }
}

static void dct_init_matrix(void)
{
    /* DCT-II (ortho) : tf.signal.mfccs_from_log_mel_spectrograms와 유사 */
    const float N = (float)NUM_MEL_BINS;

    for (int k = 0; k < NUM_MFCC; k++)
    {
        float scale = (k == 0) ? sqrtf(1.0f / N) : sqrtf(2.0f / N);

        for (int n = 0; n < NUM_MEL_BINS; n++)
        {
            float ang = (float)M_PI / N * ((float)n + 0.5f) * (float)k;
            dct_mat[k][n] = scale * cosf(ang);
        }
    }
}

static void dsp_init_tables(void)
{
    /* Hann window (periodic) : w[n] = 0.5 - 0.5*cos(2*pi*n/N) */
    for (int n = 0; n < FRAME_LENGTH_SAMPLES; n++)
    {
        float ang = 2.0f * (float)M_PI * (float)n / (float)FRAME_LENGTH_SAMPLES;
        hann_win[n] = 0.5f - 0.5f * cosf(ang);
    }

    mel_init_edges();
    dct_init_matrix();

    arm_rfft_fast_init_f32(&rfft, FFT_LENGTH);
}

/* ===== RX half -> 1초 PCM 링버퍼에 적재 ===== */
static void capture_rx_half_to_ring(uint32_t rx_start_word, uint32_t word_count)
{
#if (START_RX_FOR_CLOCK)
    dcache_invalidate_by_addr(&sai_rx_dma_buf[rx_start_word], word_count * sizeof(uint32_t));
#endif

    uint32_t frames = word_count / 2;  // 2 word = 1 frame

    for (uint32_t f = 0; f < frames; f++)
    {
        uint32_t base = rx_start_word + 2U * f;

#if (START_RX_FOR_CLOCK)
        /* INMP441 L/R=GND -> 보통 Left 슬롯(word0)에 데이터.
           24-bit MSB 정렬이면 raw>>16이 16-bit 근사. */
        int32_t raw = (int32_t)sai_rx_dma_buf[base + 0];
#else
        int32_t raw = 0;
#endif

        int16_t s16 = (int16_t)(raw >> 16);

        pcm_ring[pcm_wr++] = s16;
        if (pcm_wr >= PCM_1S_SAMPLES) pcm_wr = 0;

        if (pcm_filled < PCM_1S_SAMPLES) pcm_filled++;
    }
}

/* ===== MFCC 49x10 추출 (MLCommons 파라미터) ===== */
static void mfcc_extract_49x10(const int16_t *pcm_1s)
{
    /* pcm_1s: 16000 samples, int16 */
    for (int t = 0; t < NUM_FRAMES; t++)
    {
        int offset = t * FRAME_STEP_SAMPLES;

        /* 1) window + zero pad to 1024 */
        memset(fft_in, 0, sizeof(fft_in));

        for (int n = 0; n < FRAME_LENGTH_SAMPLES; n++)
        {
            float x = (float)pcm_1s[offset + n] / 32768.0f;
            fft_in[n] = x * hann_win[n];
        }

        /* 2) RFFT */
        arm_rfft_fast_f32(&rfft, fft_in, fft_out, 0);

        /* 3) magnitude^2 for 513 bins */
        /* k=0 */
        mag2[0] = fft_out[0] * fft_out[0];
        /* k=Nyquist (512) stored at out[1] */
        mag2[NUM_SPEC_BINS - 1] = fft_out[1] * fft_out[1];

        for (int k = 1; k < (NUM_SPEC_BINS - 1); k++)
        {
            float re = fft_out[2 * k];
            float im = fft_out[2 * k + 1];
            mag2[k] = re * re + im * im;
        }

        /* 4) mel filterbank (triangular) */
        for (int m = 0; m < NUM_MEL_BINS; m++)
        {
            int left   = mel_bin_edges[m];
            int center = mel_bin_edges[m + 1];
            int right  = mel_bin_edges[m + 2];

            float acc = 0.0f;

            if (center > left)
            {
                for (int k = left; k < center; k++)
                {
                    float w = (float)(k - left) / (float)(center - left);
                    acc += mag2[k] * w;
                }
            }

            if (right > center)
            {
                for (int k = center; k < right; k++)
                {
                    float w = (float)(right - k) / (float)(right - center);
                    acc += mag2[k] * w;
                }
            }

            mel[m] = (acc > 1e-12f) ? acc : 1e-12f;
            log_mel[m] = logf(mel[m]);   // natural log
        }

        /* 5) DCT -> MFCC(10) */
        for (int k = 0; k < NUM_MFCC; k++)
        {
            float s = 0.0f;
            for (int n = 0; n < NUM_MEL_BINS; n++)
            {
                s += log_mel[n] * dct_mat[k][n];
            }
            mfcc[t][k] = s;
        }
    }
}

/* ===== MFCC float -> int8 quant input (1,49,10,1) flat 490 ===== */
static void quantize_mfcc_to_int8(void)
{
    for (int i = 0; i < KWS_INPUT_SIZE; i++)
    {
        int t = i / NUM_MFCC;
        int k = i % NUM_MFCC;

        float v = mfcc[t][k];

        int q = (int)lroundf(v / KWS_IN_SCALE + (float)KWS_IN_ZERO);
        if (q < -128) q = -128;
        if (q > 127)  q = 127;

        g_in_data[i] = (ai_i8)q;
    }
}

/* ===== Cube.AI init/run ===== */
static void ai_init_or_die(void)
{
    ai_error err;

    err = ai_n_create(&g_ai, AI_N_DATA_CONFIG);
    if (err.type != AI_ERROR_NONE)
    {
        Error_Handler();
    }

    ai_network_params params = AI_NETWORK_PARAMS_INIT(
        AI_N_DATA_WEIGHTS(ai_n_data_weights_get()),
        AI_N_DATA_ACTIVATIONS(g_activations)
    );

    if (!ai_n_init(g_ai, &params))
    {
        Error_Handler();
    }
    g_ai_input  = ai_n_inputs_get(g_ai, &g_ai_input_num);
    g_ai_output = ai_n_outputs_get(g_ai, &g_ai_output_num);

    if ((!g_ai_input) || (!g_ai_output)) {
        Error_Handler();
    }
    if ((g_ai_input_num != AI_N_IN_NUM) || (g_ai_output_num != AI_N_OUT_NUM)) {
        Error_Handler();
    }
    g_ai_input[0].data  = AI_HANDLE_PTR(g_in_data);
    g_ai_output[0].data = AI_HANDLE_PTR(g_out_data);
}

static int ai_run_and_get_argmax(void)
{
    ai_i32 n_batch = ai_n_run(g_ai, g_ai_input, g_ai_output);
    if (n_batch != 1)
    {
        return -1;
    }

    int best_i = 0;
    int8_t best_v = g_out_data[0];

    for (int i = 1; i < KWS_NUM_CLASSES; i++)
    {
        int8_t v = g_out_data[i];
        if (v > best_v)
        {
            best_v = v;
            best_i = i;
        }
    }

    return best_i;
}

static void led_set_down(uint8_t on)
{
    /* NUCLEO-H723ZG LD1: 너 프로젝트에서 PB0로 쓰고 있었음 */
    HAL_GPIO_WritePin(GPIOB, GPIO_PIN_0, on ? GPIO_PIN_SET : GPIO_PIN_RESET);
}
/* USER CODE END 0 */

/**
  * @brief  The application entry point.
  * @retval int
  */
int main(void)
{
  /* USER CODE BEGIN 1 */

  /* USER CODE END 1 */

  /* MPU Configuration--------------------------------------------------------*/
  MPU_Config();

  /* Enable the CPU Cache */

  /* Enable I-Cache---------------------------------------------------------*/
  SCB_EnableICache();

  /* Enable D-Cache---------------------------------------------------------*/
  SCB_EnableDCache();

  /* MCU Configuration--------------------------------------------------------*/

  /* Reset of all peripherals, Initializes the Flash interface and the Systick. */
  HAL_Init();

  /* USER CODE BEGIN Init */

  /* USER CODE END Init */

  /* Configure the system clock */
  SystemClock_Config();

  /* USER CODE BEGIN SysInit */

  /* USER CODE END SysInit */

  /* Initialize all configured peripherals */
  MX_GPIO_Init();
  MX_DMA_Init();
  MX_SAI1_Init();
  MX_USART3_UART_Init();
  /* USER CODE BEGIN 2 */

  /* LD1 기본 OFF */
  led_set_down(0);

  /* DSP 테이블/AI 초기화 */
  dsp_init_tables();
  ai_init_or_die();

  /* TX는 무음으로 시작(스피커 과열/잡음 방지) */
  fill_silence(0, SAI_DMA_WORDS);

#if (START_RX_FOR_CLOCK)
  /* A(RX) 시작: 클럭 + 마이크 입력 수집 */
  if (HAL_SAI_Receive_DMA(&hsai_BlockA1, (uint8_t *)sai_rx_dma_buf, SAI_DMA_WORDS) != HAL_OK)
  {
      Error_Handler();
  }
  else
  {
      if (hsai_BlockA1.hdmarx)
      {
          __HAL_DMA_ENABLE_IT(hsai_BlockA1.hdmarx, DMA_IT_HT);
          __HAL_DMA_ENABLE_IT(hsai_BlockA1.hdmarx, DMA_IT_TC);
          __HAL_DMA_ENABLE_IT(hsai_BlockA1.hdmarx, DMA_IT_TE);
      }
  }
#endif

  /* B(TX) 시작: 무음 출력 유지(루프백 복사 안 함) */
  if (HAL_SAI_Transmit_DMA(&hsai_BlockB1, (uint8_t *)sai_tx_dma_buf, SAI_DMA_WORDS) != HAL_OK)
  {
      Error_Handler();
  }
  else
  {
      if (hsai_BlockB1.hdmatx)
      {
          __HAL_DMA_ENABLE_IT(hsai_BlockB1.hdmatx, DMA_IT_HT);
          __HAL_DMA_ENABLE_IT(hsai_BlockB1.hdmatx, DMA_IT_TC);
          __HAL_DMA_ENABLE_IT(hsai_BlockB1.hdmatx, DMA_IT_TE);
      }
  }

  /* USER CODE END 2 */

  /* Infinite loop */
  /* USER CODE BEGIN WHILE */

  while (1)
  {
      /* TX 이벤트 기준으로 안전한 RX half를 링버퍼에 쌓음 */
      if (tx_half_free)
      {
          tx_half_free = 0;
          capture_rx_half_to_ring(0, SAI_DMA_HALF_WORDS);
      }

      if (tx_full_free)
      {
          tx_full_free = 0;
          capture_rx_half_to_ring(SAI_DMA_HALF_WORDS, SAI_DMA_HALF_WORDS);
      }

      /* 1초 버퍼가 찼고, 일정 주기마다 추론 */
      if (pcm_filled >= PCM_1S_SAMPLES)
      {
          uint32_t now = HAL_GetTick();
          if (now - last_infer_ms >= KWS_INFER_PERIOD_MS)
          {
              last_infer_ms = now;

              /* 링버퍼(원형) -> 연속 1초 배열로 복사 */
              static int16_t pcm_1s[PCM_1S_SAMPLES];

              uint32_t start = pcm_wr;  // next write = oldest (full일 때)
              for (uint32_t i = 0; i < PCM_1S_SAMPLES; i++)
              {
                  uint32_t idx = start + i;
                  if (idx >= PCM_1S_SAMPLES) idx -= PCM_1S_SAMPLES;
                  pcm_1s[i] = pcm_ring[idx];
              }

              /* MFCC -> quant -> inference */
              mfcc_extract_49x10(pcm_1s);
              quantize_mfcc_to_int8();

              int pred = ai_run_and_get_argmax();
              uart_send_scores_12(pred);

              /* stop 점수 기준으로 LED 제어 */
              int8_t stop_score = (int8_t)g_out_data[KWS_STOP_INDEX];
              if (stop_score > KWS_STOP_SCORE_THR)
              {
                  led_set_down(1);
              }
              else
              {
                  led_set_down(0);
              }
          }
      }
  }
    /* USER CODE END WHILE */

    /* USER CODE BEGIN 3 */
  /* USER CODE END 3 */
}

/**
  * @brief System Clock Configuration
  * @retval None
  */
void SystemClock_Config(void)
{
  RCC_OscInitTypeDef RCC_OscInitStruct = {0};
  RCC_ClkInitTypeDef RCC_ClkInitStruct = {0};

  /** Supply configuration update enable
  */
  HAL_PWREx_ConfigSupply(PWR_LDO_SUPPLY);

  /** Configure the main internal regulator output voltage
  */
  __HAL_PWR_VOLTAGESCALING_CONFIG(PWR_REGULATOR_VOLTAGE_SCALE0);

  while(!__HAL_PWR_GET_FLAG(PWR_FLAG_VOSRDY)) {}

  /** Initializes the RCC Oscillators according to the specified parameters
  * in the RCC_OscInitTypeDef structure.
  */
  RCC_OscInitStruct.OscillatorType = RCC_OSCILLATORTYPE_HSE;
  RCC_OscInitStruct.HSEState = RCC_HSE_BYPASS;
  RCC_OscInitStruct.PLL.PLLState = RCC_PLL_ON;
  RCC_OscInitStruct.PLL.PLLSource = RCC_PLLSOURCE_HSE;
  RCC_OscInitStruct.PLL.PLLM = 4;
  RCC_OscInitStruct.PLL.PLLN = 275;
  RCC_OscInitStruct.PLL.PLLP = 1;
  RCC_OscInitStruct.PLL.PLLQ = 4;
  RCC_OscInitStruct.PLL.PLLR = 2;
  RCC_OscInitStruct.PLL.PLLRGE = RCC_PLL1VCIRANGE_1;
  RCC_OscInitStruct.PLL.PLLVCOSEL = RCC_PLL1VCOWIDE;
  RCC_OscInitStruct.PLL.PLLFRACN = 0;
  if (HAL_RCC_OscConfig(&RCC_OscInitStruct) != HAL_OK)
  {
    Error_Handler();
  }

  /** Initializes the CPU, AHB and APB buses clocks
  */
  RCC_ClkInitStruct.ClockType = RCC_CLOCKTYPE_HCLK|RCC_CLOCKTYPE_SYSCLK
                              |RCC_CLOCKTYPE_PCLK1|RCC_CLOCKTYPE_PCLK2
                              |RCC_CLOCKTYPE_D3PCLK1|RCC_CLOCKTYPE_D1PCLK1;
  RCC_ClkInitStruct.SYSCLKSource = RCC_SYSCLKSOURCE_PLLCLK;
  RCC_ClkInitStruct.SYSCLKDivider = RCC_SYSCLK_DIV1;
  RCC_ClkInitStruct.AHBCLKDivider = RCC_HCLK_DIV2;
  RCC_ClkInitStruct.APB3CLKDivider = RCC_APB3_DIV2;
  RCC_ClkInitStruct.APB1CLKDivider = RCC_APB1_DIV2;
  RCC_ClkInitStruct.APB2CLKDivider = RCC_APB2_DIV2;
  RCC_ClkInitStruct.APB4CLKDivider = RCC_APB4_DIV2;

  if (HAL_RCC_ClockConfig(&RCC_ClkInitStruct, FLASH_LATENCY_3) != HAL_OK)
  {
    Error_Handler();
  }
}

/* USER CODE BEGIN 4 */
void HAL_SAI_TxHalfCpltCallback(SAI_HandleTypeDef *hsai)
{
    if (hsai == &hsai_BlockB1)
    {
        tx_half_free = 1;
    }
}

void HAL_SAI_TxCpltCallback(SAI_HandleTypeDef *hsai)
{
    if (hsai == &hsai_BlockB1)
    {
        tx_full_free = 1;
    }
}

void HAL_SAI_ErrorCallback(SAI_HandleTypeDef *hsai)
{
    (void)hsai;
}
/* USER CODE END 4 */

 /* MPU Configuration */

void MPU_Config(void)
{
  MPU_Region_InitTypeDef MPU_InitStruct = {0};

  /* Disables the MPU */
  HAL_MPU_Disable();

  /** Initializes and configures the Region and the memory to be protected
  */
  MPU_InitStruct.Enable = MPU_REGION_ENABLE;
  MPU_InitStruct.Number = MPU_REGION_NUMBER0;
  MPU_InitStruct.BaseAddress = 0x0;
  MPU_InitStruct.Size = MPU_REGION_SIZE_4GB;
  MPU_InitStruct.SubRegionDisable = 0x87;
  MPU_InitStruct.TypeExtField = MPU_TEX_LEVEL0;
  MPU_InitStruct.AccessPermission = MPU_REGION_NO_ACCESS;
  MPU_InitStruct.DisableExec = MPU_INSTRUCTION_ACCESS_DISABLE;
  MPU_InitStruct.IsShareable = MPU_ACCESS_SHAREABLE;
  MPU_InitStruct.IsCacheable = MPU_ACCESS_NOT_CACHEABLE;
  MPU_InitStruct.IsBufferable = MPU_ACCESS_NOT_BUFFERABLE;

  HAL_MPU_ConfigRegion(&MPU_InitStruct);
  /* Enables the MPU */
  HAL_MPU_Enable(MPU_PRIVILEGED_DEFAULT);

}

/**
  * @brief  This function is executed in case of error occurrence.
  * @retval None
  */
void Error_Handler(void)
{
  /* USER CODE BEGIN Error_Handler_Debug */
  __disable_irq();
  while (1)
  {
  }
  /* USER CODE END Error_Handler_Debug */
}
#ifdef USE_FULL_ASSERT
/**
  * @brief  Reports the name of the source file and the source line number
  *         where the assert_param error has occurred.
  * @param  file: pointer to the source file name
  * @param  line: assert_param error line source number
  * @retval None
  */
void assert_failed(uint8_t *file, uint32_t line)
{
  /* USER CODE BEGIN 6 */
  /* USER CODE END 6 */
}
#endif /* USE_FULL_ASSERT */
