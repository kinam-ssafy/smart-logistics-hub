#include "kws_infer.h"

#include <stddef.h>
#include <string.h>

#include <zephyr/sys/printk.h>

#include "model_data.h"

#include <tensorflow/lite/micro/micro_interpreter.h>
#include <tensorflow/lite/micro/micro_mutable_op_resolver.h>
#include <tensorflow/lite/schema/schema_generated.h>

namespace {

constexpr int kTensorArenaSize = 96 * 1024;
alignas(16) static uint8_t tensor_arena[kTensorArenaSize];

const tflite::Model *model = nullptr;
tflite::MicroInterpreter *interpreter = nullptr;
TfLiteTensor *input_tensor = nullptr;
TfLiteTensor *output_tensor = nullptr;
bool initialized = false;

}  // namespace

bool kws_infer_init(void) {
  if (initialized) {
    return true;
  }

  model = tflite::GetModel(g_model);
  if (model == nullptr || model->version() != TFLITE_SCHEMA_VERSION) {
    printk("kws infer: bad model/schema\n");
    return false;
  }

  static tflite::MicroMutableOpResolver<12> resolver;
  (void)resolver.AddConv2D();
  (void)resolver.AddDepthwiseConv2D();
  (void)resolver.AddFullyConnected();
  (void)resolver.AddMaxPool2D();
  (void)resolver.AddAveragePool2D();
  (void)resolver.AddReshape();
  (void)resolver.AddSoftmax();
  (void)resolver.AddRelu();
  (void)resolver.AddRelu6();
  (void)resolver.AddQuantize();
  (void)resolver.AddDequantize();
  (void)resolver.AddMul();

  static tflite::MicroInterpreter static_interpreter(model, resolver, tensor_arena,
                                                     kTensorArenaSize);
  interpreter = &static_interpreter;

  if (interpreter->AllocateTensors() != kTfLiteOk) {
    printk("kws infer: AllocateTensors failed\n");
    return false;
  }

  input_tensor = interpreter->input(0);
  output_tensor = interpreter->output(0);
  if (input_tensor == nullptr || output_tensor == nullptr) {
    printk("kws infer: tensor lookup failed\n");
    return false;
  }

  if (input_tensor->type != kTfLiteInt8 || output_tensor->type != kTfLiteInt8) {
    printk("kws infer: expected int8 in/out\n");
    return false;
  }

  printk("kws infer: in_bytes=%d out_bytes=%d\n", input_tensor->bytes,
         output_tensor->bytes);
  initialized = true;
  return true;
}

bool kws_infer_run(const int8_t *input, uint32_t input_len, int8_t *output,
                   uint32_t output_len, int *argmax, int8_t *argmax_score) {
  if (!initialized || interpreter == nullptr || input_tensor == nullptr ||
      output_tensor == nullptr || input == nullptr || output == nullptr) {
    return false;
  }

  if (input_len < (uint32_t)input_tensor->bytes ||
      output_len < (uint32_t)output_tensor->bytes) {
    return false;
  }

  memcpy(input_tensor->data.int8, input, input_tensor->bytes);

  if (interpreter->Invoke() != kTfLiteOk) {
    printk("kws infer: invoke failed\n");
    return false;
  }

  memcpy(output, output_tensor->data.int8, output_tensor->bytes);

  if (argmax != nullptr || argmax_score != nullptr) {
    int best_idx = 0;
    int8_t best_score = output_tensor->data.int8[0];
    for (size_t i = 1; i < (size_t)output_tensor->bytes; i++) {
      if (output_tensor->data.int8[i] > best_score) {
        best_score = output_tensor->data.int8[i];
        best_idx = (int)i;
      }
    }

    if (argmax != nullptr) {
      *argmax = best_idx;
    }
    if (argmax_score != nullptr) {
      *argmax_score = best_score;
    }
  }

  return true;
}
