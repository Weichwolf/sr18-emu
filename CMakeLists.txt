# SPDX-License-Identifier: GPL-3.0-only
cmake_minimum_required(VERSION 3.25)
project(sr18_emu VERSION 0.1.0 LANGUAGES CXX)

include(CTest)
set(CMAKE_EXPORT_COMPILE_COMMANDS ON)
option(SR18_SANITIZERS "Enable AddressSanitizer and UndefinedBehaviorSanitizer" OFF)

if(NOT DEFINED CMAKE_INTERPROCEDURAL_OPTIMIZATION_RELEASE AND
   NOT DEFINED CMAKE_INTERPROCEDURAL_OPTIMIZATION)
  include(CheckIPOSupported)
  check_ipo_supported(RESULT sr18_release_ipo LANGUAGES CXX)
  set(CMAKE_INTERPROCEDURAL_OPTIMIZATION_RELEASE "${sr18_release_ipo}")
endif()

set(SR18_BLACKFIN_SOURCE_DIR "${CMAKE_CURRENT_SOURCE_DIR}/../blackfin" CACHE PATH "Blackfin core source checkout")
if(SR18_BLACKFIN_SOURCE_DIR AND EXISTS "${SR18_BLACKFIN_SOURCE_DIR}/CMakeLists.txt")
  if(NOT DEFINED BLACKFIN_SANITIZERS)
    set(BLACKFIN_SANITIZERS ${SR18_SANITIZERS})
  endif()
  add_subdirectory("${SR18_BLACKFIN_SOURCE_DIR}" blackfin)
else()
  find_package(blackfin CONFIG REQUIRED)
endif()

add_library(sr18_vi STATIC
  src/vi/board.cpp
  src/vi/boot.cpp
  src/vi/dma2.cpp
  src/vi/mdma.cpp
  src/vi/serial_flash.cpp
  src/vi/sound_rom.cpp
  src/vi/spi.cpp
  src/vi/sport.cpp
  src/vi/timers.cpp
  src/vi/uart.cpp)
add_executable(sr18-emu src/app/main.cpp src/host/aot/cache.cpp)
target_compile_features(sr18_vi PUBLIC cxx_std_23)
set_target_properties(sr18_vi sr18-emu PROPERTIES CXX_EXTENSIONS OFF)
target_compile_definitions(sr18-emu PRIVATE SR18_EMU_VERSION="${PROJECT_VERSION}")
target_include_directories(sr18_vi PUBLIC src)
target_link_libraries(sr18_vi PUBLIC blackfin::core)
target_link_libraries(sr18-emu PRIVATE sr18_vi)

find_package(PkgConfig QUIET)
if(PkgConfig_FOUND)
  pkg_check_modules(SAMPLERATE QUIET IMPORTED_TARGET samplerate)
  pkg_check_modules(JACK QUIET IMPORTED_TARGET jack)
endif()
set(sr18_targets sr18_vi sr18-emu)
if(TARGET PkgConfig::SAMPLERATE)
  add_library(sr18_audio STATIC src/host/audio/pcm.cpp src/host/audio/wav.cpp)
  target_compile_features(sr18_audio PUBLIC cxx_std_23)
  set_target_properties(sr18_audio PROPERTIES CXX_EXTENSIONS OFF)
  target_include_directories(sr18_audio PUBLIC src)
  target_link_libraries(sr18_audio PRIVATE PkgConfig::SAMPLERATE)
  target_link_libraries(sr18-emu PRIVATE sr18_audio)
  target_compile_definitions(sr18-emu PRIVATE SR18_HAS_WAV)
  add_executable(sr18-pattern-bench EXCLUDE_FROM_ALL test/pattern_bench.cpp src/host/aot/cache.cpp)
  set_target_properties(sr18-pattern-bench PROPERTIES CXX_EXTENSIONS OFF)
  target_link_libraries(sr18-pattern-bench PRIVATE sr18_vi sr18_audio)
  list(APPEND sr18_targets sr18_audio sr18-pattern-bench)
endif()
if(TARGET sr18_audio AND TARGET PkgConfig::JACK)
  target_sources(sr18-emu PRIVATE src/host/linux/jack/runtime.cpp)
  target_link_libraries(sr18-emu PRIVATE PkgConfig::JACK)
  target_compile_definitions(sr18-emu PRIVATE SR18_HAS_JACK)
endif()

foreach(target IN LISTS sr18_targets)
  target_compile_options(${target} PRIVATE -Wall -Wextra -Wpedantic -Wconversion -Wshadow -Werror)
  if(SR18_SANITIZERS)
    target_compile_options(${target} PRIVATE
      -fsanitize=address,undefined -fno-omit-frame-pointer -fno-sanitize-recover=all)
  endif()
endforeach()
if(SR18_SANITIZERS)
  target_link_options(sr18_vi INTERFACE -fsanitize=address,undefined)
  if(TARGET sr18_audio)
    target_link_options(sr18_audio INTERFACE -fsanitize=address,undefined)
  endif()
endif()

if(BUILD_TESTING)
  find_package(Python3 3.11 REQUIRED COMPONENTS Interpreter)
  add_test(NAME cli.help COMMAND sr18-emu --help)
  set_tests_properties(cli.help PROPERTIES PASS_REGULAR_EXPRESSION "Usage: sr18-emu")
  add_test(NAME cli.version COMMAND sr18-emu --version)
  set_tests_properties(cli.version PROPERTIES PASS_REGULAR_EXPRESSION "sr18-emu ${PROJECT_VERSION}")
  add_test(NAME cli.invalid_option COMMAND sr18-emu --invalid)
  set_tests_properties(cli.invalid_option PROPERTIES WILL_FAIL TRUE)
  add_test(NAME boot.loader COMMAND "${Python3_EXECUTABLE}" "${PROJECT_SOURCE_DIR}/test/boot.py" "$<TARGET_FILE:sr18-emu>")
  set_tests_properties(boot.loader PROPERTIES TIMEOUT 30)

  add_executable(sr18-preload-test test/preload.cpp src/host/aot/cache.cpp)
  set_target_properties(sr18-preload-test PROPERTIES CXX_EXTENSIONS OFF)
  target_link_libraries(sr18-preload-test PRIVATE sr18_vi)
  target_compile_options(sr18-preload-test PRIVATE -Wall -Wextra -Wpedantic -Wconversion -Wshadow -Werror)
  if(SR18_SANITIZERS)
    target_compile_options(sr18-preload-test PRIVATE
      -fsanitize=address,undefined -fno-omit-frame-pointer -fno-sanitize-recover=all)
  endif()
  add_test(NAME host.preload COMMAND sr18-preload-test)

  find_package(Threads REQUIRED)
  add_executable(sr18-render-timing-test test/render_timing.cpp)
  target_link_libraries(sr18-render-timing-test PRIVATE Threads::Threads)
  set_target_properties(sr18-render-timing-test PROPERTIES CXX_EXTENSIONS OFF)
  target_include_directories(sr18-render-timing-test PRIVATE src)
  target_compile_features(sr18-render-timing-test PRIVATE cxx_std_23)
  target_compile_options(sr18-render-timing-test PRIVATE -Wall -Wextra -Wpedantic -Wconversion -Wshadow -Werror)
  if(SR18_SANITIZERS)
    target_link_options(sr18-render-timing-test PRIVATE -fsanitize=address,undefined)
    target_compile_options(sr18-render-timing-test PRIVATE
      -fsanitize=address,undefined -fno-omit-frame-pointer -fno-sanitize-recover=all)
  endif()
  add_test(NAME host.render_timing COMMAND sr18-render-timing-test)
  set_tests_properties(host.render_timing PROPERTIES TIMEOUT 10)

  add_executable(sr18-stream-test test/stream.cpp)
  set_target_properties(sr18-stream-test PROPERTIES CXX_EXTENSIONS OFF)
  target_link_libraries(sr18-stream-test PRIVATE sr18_vi)
  target_compile_options(sr18-stream-test PRIVATE -Wall -Wextra -Wpedantic -Wconversion -Wshadow -Werror)
  add_test(NAME vi.stream COMMAND sr18-stream-test)

  if(TARGET sr18_audio)
    add_executable(sr18-pcm-test test/pcm.cpp)
    set_target_properties(sr18-pcm-test PROPERTIES CXX_EXTENSIONS OFF)
    target_link_libraries(sr18-pcm-test PRIVATE sr18_audio PkgConfig::SAMPLERATE)
    target_compile_options(sr18-pcm-test PRIVATE -Wall -Wextra -Wpedantic -Wconversion -Wshadow -Werror)
    if(SR18_SANITIZERS)
      target_compile_options(sr18-pcm-test PRIVATE
        -fsanitize=address,undefined -fno-omit-frame-pointer -fno-sanitize-recover=all)
    endif()
    add_test(NAME host.pcm COMMAND sr18-pcm-test)
  endif()

  add_executable(sr18-timers-test test/timers.cpp src/vi/timers.cpp)
  target_include_directories(sr18-timers-test PRIVATE src)
  target_link_libraries(sr18-timers-test PRIVATE blackfin::core)
  target_compile_options(sr18-timers-test PRIVATE -Wall -Wextra -Wpedantic -Wconversion -Wshadow -Werror)
  add_test(NAME vi.timers COMMAND sr18-timers-test)

  add_executable(sr18-mdma-test test/mdma.cpp src/vi/mdma.cpp)
  target_include_directories(sr18-mdma-test PRIVATE src)
  target_link_libraries(sr18-mdma-test PRIVATE blackfin::core)
  target_compile_options(sr18-mdma-test PRIVATE -Wall -Wextra -Wpedantic -Wconversion -Wshadow -Werror)
  if(SR18_SANITIZERS)
    target_compile_options(sr18-mdma-test PRIVATE
      -fsanitize=address,undefined -fno-omit-frame-pointer -fno-sanitize-recover=all)
    target_link_options(sr18-mdma-test PRIVATE -fsanitize=address,undefined)
  endif()
  add_test(NAME vi.mdma COMMAND sr18-mdma-test)

  add_executable(sr18-spi-test test/spi.cpp src/vi/spi.cpp src/vi/serial_flash.cpp)
  target_compile_features(sr18-spi-test PRIVATE cxx_std_23)
  target_include_directories(sr18-spi-test PRIVATE src)
  target_compile_options(sr18-spi-test PRIVATE -Wall -Wextra -Wpedantic -Wconversion -Wshadow -Werror)
  add_test(NAME vi.spi COMMAND sr18-spi-test)

  add_executable(sr18-uart-test test/uart.cpp src/vi/uart.cpp)
  target_compile_features(sr18-uart-test PRIVATE cxx_std_23)
  target_include_directories(sr18-uart-test PRIVATE src)
  target_compile_options(sr18-uart-test PRIVATE -Wall -Wextra -Wpedantic -Wconversion -Wshadow -Werror)
  add_test(NAME vi.uart COMMAND sr18-uart-test)

  set(SR18_TEST_FIRMWARE "" CACHE FILEPATH "Optional local SR-18 v1.02 application loader for the boot regression")
  if(SR18_TEST_FIRMWARE)
    add_test(NAME boot.sr18_v102 COMMAND "${Python3_EXECUTABLE}"
      "${PROJECT_SOURCE_DIR}/test/original_boot.py" "$<TARGET_FILE:sr18-emu>" "${SR18_TEST_FIRMWARE}")
    set_tests_properties(boot.sr18_v102 PROPERTIES TIMEOUT 95)
  endif()
endif()
