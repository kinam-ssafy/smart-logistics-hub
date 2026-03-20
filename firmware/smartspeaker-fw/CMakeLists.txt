cmake_minimum_required(VERSION 3.20.0)

set(APP_DEFAULT_DTC_OVERLAY
    "${CMAKE_CURRENT_SOURCE_DIR}/boards/nucleo_h723zg.overlay")

if(EXISTS "${APP_DEFAULT_DTC_OVERLAY}" AND
   (NOT DEFINED DTC_OVERLAY_FILE OR DTC_OVERLAY_FILE STREQUAL ""))
  # Ensure overlay is applied even when a previous build cached DTC_OVERLAY_FILE as empty.
  set(DTC_OVERLAY_FILE
      "${APP_DEFAULT_DTC_OVERLAY}"
      CACHE STRING "Devicetree overlay file" FORCE)
endif()

find_package(Zephyr REQUIRED HINTS $ENV{ZEPHYR_BASE})
project(smart_speaker)

FILE(GLOB app_sources src/*.c)
FILE(GLOB app_audio_sources src/audio/*.c)
FILE(GLOB app_net_sources src/net/*.c)
FILE(GLOB_RECURSE app_gpio_sources src/gpio/*.c)
target_sources(app PRIVATE
  ${app_sources}
  ${app_audio_sources}
  ${app_net_sources}
  ${app_gpio_sources}
)
