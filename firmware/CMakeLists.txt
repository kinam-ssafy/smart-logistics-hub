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

# Zephyr tflite-micro samples use local static initialization in C++.
set(NO_THREADSAFE_STATICS $<TARGET_PROPERTY:compiler-cpp,no_threadsafe_statics>)
zephyr_compile_options($<$<COMPILE_LANGUAGE:CXX>:${NO_THREADSAFE_STATICS}>)

FILE(GLOB app_sources CONFIGURE_DEPENDS src/*.c)
FILE(GLOB_RECURSE app_cpp_sources CONFIGURE_DEPENDS src/*.cpp)
FILE(GLOB app_audio_sources CONFIGURE_DEPENDS src/audio/*.c)
FILE(GLOB app_net_sources CONFIGURE_DEPENDS src/net/*.c)
FILE(GLOB app_kws_sources CONFIGURE_DEPENDS src/kws/*.c)
FILE(GLOB_RECURSE app_gpio_sources CONFIGURE_DEPENDS src/gpio/*.c)
target_sources(app PRIVATE
  ${app_sources}
  ${app_cpp_sources}
  ${app_audio_sources}
  ${app_net_sources}
  ${app_kws_sources}
  ${app_gpio_sources}
)
