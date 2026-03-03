/**
  ******************************************************************************
  * @file    n_data_params.h
  * @author  AST Embedded Analytics Research Platform
  * @date    2026-03-02T21:57:11+0900
  * @brief   AI Tool Automatic Code Generator for Embedded NN computing
  ******************************************************************************
  * Copyright (c) 2026 STMicroelectronics.
  * All rights reserved.
  *
  * This software is licensed under terms that can be found in the LICENSE file
  * in the root directory of this software component.
  * If no LICENSE file comes with this software, it is provided AS-IS.
  ******************************************************************************
  */

#ifndef N_DATA_PARAMS_H
#define N_DATA_PARAMS_H

#include "ai_platform.h"

/*
#define AI_N_DATA_WEIGHTS_PARAMS \
  (AI_HANDLE_PTR(&ai_n_data_weights_params[1]))
*/

#define AI_N_DATA_CONFIG               (NULL)


#define AI_N_DATA_ACTIVATIONS_SIZES \
  { 18252, }
#define AI_N_DATA_ACTIVATIONS_SIZE     (18252)
#define AI_N_DATA_ACTIVATIONS_COUNT    (1)
#define AI_N_DATA_ACTIVATION_1_SIZE    (18252)



#define AI_N_DATA_WEIGHTS_SIZES \
  { 24368, }
#define AI_N_DATA_WEIGHTS_SIZE         (24368)
#define AI_N_DATA_WEIGHTS_COUNT        (1)
#define AI_N_DATA_WEIGHT_1_SIZE        (24368)



#define AI_N_DATA_ACTIVATIONS_TABLE_GET() \
  (&g_n_activations_table[1])

extern ai_handle g_n_activations_table[1 + 2];



#define AI_N_DATA_WEIGHTS_TABLE_GET() \
  (&g_n_weights_table[1])

extern ai_handle g_n_weights_table[1 + 2];


#endif    /* N_DATA_PARAMS_H */
