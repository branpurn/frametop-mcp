cmake_minimum_required(VERSION 3.16)
project(frametop-mcp VERSION 1.1.0 LANGUAGES CXX)

set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_RUNTIME_OUTPUT_DIRECTORY ${CMAKE_BINARY_DIR})

add_compile_options(-Wall -Wextra)

add_executable(aicursor-test tests/aicursor-test.cpp)
target_include_directories(aicursor-test PRIVATE ${CMAKE_SOURCE_DIR})

add_executable(space3d-test tests/space3d-test.cpp)
target_include_directories(space3d-test PRIVATE ${CMAKE_SOURCE_DIR})
target_compile_options(space3d-test PRIVATE -Werror)
target_link_libraries(space3d-test PRIVATE pthread)

add_executable(ft-aicursor-probe aicursor/ft-aicursor.cpp)
target_compile_definitions(ft-aicursor-probe PRIVATE FT_PROBE_ONLY)
target_compile_options(ft-aicursor-probe PRIVATE -Wno-missing-field-initializers)
target_include_directories(ft-aicursor-probe PRIVATE ${CMAKE_SOURCE_DIR})

add_executable(ft-space3d-probe space3d/ft-space3d.cpp)
target_include_directories(ft-space3d-probe PRIVATE ${CMAKE_SOURCE_DIR})

add_executable(ft-space3d space3d/ft-space3d.cpp)
target_include_directories(ft-space3d PRIVATE ${CMAKE_SOURCE_DIR})

# Optional SteamVR overlay. Frametop and OpenVR are runtime/build extras, not a sibling checkout.
find_package(PkgConfig QUIET)
if(PkgConfig_FOUND)
  pkg_check_modules(GBM gbm)
  pkg_check_modules(LIBDRM libdrm)
endif()
if(DEFINED ENV{OPENVR_CFLAGS} AND GBM_FOUND AND LIBDRM_FOUND)
  add_executable(ft-aicursor
    aicursor/ft-aicursor.cpp
    screens/overlaytex.cpp
    screens/rendernode.cpp)
  separate_arguments(OPENVR_CFLAGS_LIST NATIVE_COMMAND "$ENV{OPENVR_CFLAGS}")
  separate_arguments(OPENVR_LIBS_LIST NATIVE_COMMAND "$ENV{OPENVR_LIBS}")
  target_compile_options(ft-aicursor PRIVATE -Wno-missing-field-initializers ${OPENVR_CFLAGS_LIST} ${GBM_CFLAGS} ${LIBDRM_CFLAGS})
  target_include_directories(ft-aicursor PRIVATE ${CMAKE_SOURCE_DIR} ${CMAKE_SOURCE_DIR}/screens)
  target_link_libraries(ft-aicursor PRIVATE ${OPENVR_LIBS_LIST} ${GBM_LIBRARIES} ${LIBDRM_LIBRARIES})
endif()

enable_testing()
add_test(NAME aicursor-test COMMAND aicursor-test)
add_test(NAME space3d-test COMMAND space3d-test)
