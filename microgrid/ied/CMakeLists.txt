cmake_minimum_required(VERSION 3.16)
project(microgrid_ied C CXX)
set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)

# The copy of libIEC61850 (GPLv3) already in this repository. No download.
set(MG_IEC61850_DIR "${CMAKE_CURRENT_SOURCE_DIR}/../../libiec61850" CACHE PATH "libIEC61850 source")
set(BUILD_EXAMPLES OFF CACHE BOOL "" FORCE)
set(BUILD_PYTHON_BINDINGS OFF CACHE BOOL "" FORCE)
add_subdirectory("${MG_IEC61850_DIR}" libiec61850 EXCLUDE_FROM_ALL)

# Layer 2 GOOSE needs the Linux raw Ethernet layer. Elsewhere only the UDP
# bench peer link is built, which is NOT GOOSE.
if(CMAKE_SYSTEM_NAME STREQUAL "Linux")
  set(MG_GOOSE ON)
else()
  set(MG_GOOSE OFF)
endif()

add_library(mg-common STATIC src/peer.cpp)
target_include_directories(mg-common PUBLIC
  ${MG_IEC61850_DIR}/src/iec61850/inc
  ${MG_IEC61850_DIR}/src/mms/inc
  ${MG_IEC61850_DIR}/src/common/inc
  ${MG_IEC61850_DIR}/src/goose
  ${MG_IEC61850_DIR}/src/sampled_values
  ${MG_IEC61850_DIR}/src/logging
  ${MG_IEC61850_DIR}/src/r_session
  ${MG_IEC61850_DIR}/hal/inc
  ${CMAKE_CURRENT_BINARY_DIR}/libiec61850/config)
target_link_libraries(mg-common PUBLIC iec61850)
if(MG_GOOSE)
  target_compile_definitions(mg-common PUBLIC MG_GOOSE)
endif()

add_executable(mg-ied src/ied.cpp)
add_executable(mg-adapter src/adapter.cpp)
add_executable(mg-observer src/observer.cpp)
foreach(target mg-ied mg-adapter mg-observer)
  target_link_libraries(${target} PRIVATE mg-common)
  set_target_properties(${target} PROPERTIES
    RUNTIME_OUTPUT_DIRECTORY "${CMAKE_BINARY_DIR}/bin"
    RUNTIME_OUTPUT_DIRECTORY_RELEASE "${CMAKE_BINARY_DIR}/bin")
endforeach()

# IEC 104 gateway and control centre need lib60870 (GPLv3). It is unpacked from the
# archive named in containers/deps/prepare.cmake; without it they are not built.
set(MG_LIB60870_ARCHIVE "${CMAKE_CURRENT_SOURCE_DIR}/../../containers/deps/archives/lib60870-2.4.1.tar.gz")
set(mg_targets mg-ied mg-adapter mg-observer)
if(EXISTS "${MG_LIB60870_ARCHIVE}")
  file(SHA256 "${MG_LIB60870_ARCHIVE}" mg_lib60870_hash)
  if(NOT mg_lib60870_hash STREQUAL "d5708b9885c2c068ac9d9bae4696a624bd1d1d6645a1b1a9261c00274bc36c3a")
    message(FATAL_ERROR "SHA-256 mismatch for ${MG_LIB60870_ARCHIVE}")
  endif()
  set(mg_unpacked "${CMAKE_CURRENT_BINARY_DIR}/deps")
  if(NOT IS_DIRECTORY "${mg_unpacked}/lib60870-2.4.1")
    file(MAKE_DIRECTORY "${mg_unpacked}")
    execute_process(COMMAND "${CMAKE_COMMAND}" -E tar xzf "${MG_LIB60870_ARCHIVE}"
      WORKING_DIRECTORY "${mg_unpacked}" RESULT_VARIABLE mg_tar)
    if(NOT mg_tar EQUAL 0)
      message(FATAL_ERROR "Could not unpack lib60870")
    endif()
  endif()
  set(BUILD_HAL OFF CACHE BOOL "" FORCE)      # use the HAL already built with libIEC61850
  set(BUILD_COMMON OFF CACHE BOOL "" FORCE)
  set(BUILD_TESTS OFF CACHE BOOL "" FORCE)
  add_subdirectory("${mg_unpacked}/lib60870-2.4.1/lib60870-C" lib60870 EXCLUDE_FROM_ALL)
  add_executable(mg-gateway104 src/gateway104.cpp)
  add_executable(mg-control104 src/control104.cpp)
  foreach(target mg-gateway104 mg-control104)
    target_include_directories(${target} PRIVATE "${mg_unpacked}/lib60870-2.4.1/lib60870-C/src/inc/api")
    target_link_libraries(${target} PRIVATE lib60870 mg-common)
    set_target_properties(${target} PROPERTIES
      RUNTIME_OUTPUT_DIRECTORY "${CMAKE_BINARY_DIR}/bin"
      RUNTIME_OUTPUT_DIRECTORY_RELEASE "${CMAKE_BINARY_DIR}/bin")
  endforeach()
  list(APPEND mg_targets mg-gateway104 mg-control104)
else()
  message(STATUS "lib60870 archive absent: IEC 104 gateway not built")
endif()
add_custom_target(mg-all DEPENDS ${mg_targets})
