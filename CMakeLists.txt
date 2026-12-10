# SPDX-License-Identifier: GPL-3.0-only
cmake_minimum_required(VERSION 3.25)
project(sr18_emu VERSION 0.1.0 LANGUAGES CXX)

include(CTest)
set(CMAKE_EXPORT_COMPILE_COMMANDS ON)

add_executable(sr18-emu src/app/main.cpp)
set_target_properties(sr18-emu PROPERTIES
  CXX_STANDARD 23
  CXX_STANDARD_REQUIRED ON
  CXX_EXTENSIONS OFF)
target_compile_definitions(sr18-emu PRIVATE SR18_EMU_VERSION="${PROJECT_VERSION}")
target_compile_options(sr18-emu PRIVATE -Wall -Wextra -Wpedantic -Wconversion -Wshadow -Werror)

option(SR18_SANITIZERS "Enable AddressSanitizer and UndefinedBehaviorSanitizer" OFF)
if(SR18_SANITIZERS)
  target_compile_options(sr18-emu PRIVATE
    -fsanitize=address,undefined -fno-omit-frame-pointer -fno-sanitize-recover=all)
  target_link_options(sr18-emu PRIVATE -fsanitize=address,undefined)
endif()

if(BUILD_TESTING)
  add_test(NAME cli.help COMMAND sr18-emu --help)
  set_tests_properties(cli.help PROPERTIES PASS_REGULAR_EXPRESSION "Usage: sr18-emu")
  add_test(NAME cli.version COMMAND sr18-emu --version)
  set_tests_properties(cli.version PROPERTIES PASS_REGULAR_EXPRESSION "sr18-emu ${PROJECT_VERSION}")
  add_test(NAME cli.invalid_option COMMAND sr18-emu --invalid)
  set_tests_properties(cli.invalid_option PROPERTIES WILL_FAIL TRUE)
endif()
