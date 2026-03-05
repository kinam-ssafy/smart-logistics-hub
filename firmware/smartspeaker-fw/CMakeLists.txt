cmake_minimum_required(VERSION 3.20.0)

find_package(Zephyr REQUIRED HINTS $ENV{ZEPHYR_BASE})
project(smart_speaker)

FILE(GLOB app_sources src/*.c)
FILE(GLOB app_net_sources src/net/*.c)
target_sources(app PRIVATE ${app_sources} ${app_net_sources})
