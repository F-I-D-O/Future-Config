cmake_minimum_required(VERSION 3.31)

# Only the tested configuration of future-config is installed, so the multi-config generators must not generate the other
# configurations (vcpkg maps them to the Release configuration of the imported targets, which may not exist).
get_property(FCONFIG_TEST_MULTI_CONFIG GLOBAL PROPERTY GENERATOR_IS_MULTI_CONFIG)
if(FCONFIG_TEST_MULTI_CONFIG)
	set(CMAKE_CONFIGURATION_TYPES ${CMAKE_BUILD_TYPE})
endif()

project(future-config-usage-test)

set(CMAKE_CXX_STANDARD 20)

include(CTest)

# set the MSVC runtime library to /MT or MTd if we link to a static library
if(CMAKE_CXX_COMPILER_ID STREQUAL "MSVC" AND NOT FCONFIG_TEST_BUILD_SHARED AND NOT VCPKG_TARGET_TRIPLET STREQUAL "x64-windows")
	set(CMAKE_MSVC_RUNTIME_LIBRARY "MultiThreaded$<$<CONFIG:Debug>:Debug>")
	message(STATUS "Setting static runtime library")
endif()


find_package(future-config CONFIG REQUIRED) # Find the future-config package

add_executable(usage_test_executable
	src/main.cpp
)

target_link_libraries(usage_test_executable PRIVATE future-config::future-config) # Link the library

# The source directory has to be in the include directories, so that the generated headers in src/config are found by
# all compilers (only MSVC searches the directories of the including files).
target_include_directories(usage_test_executable PRIVATE ${CMAKE_SOURCE_DIR}/src)

# Copy shared libraries to the build directory (required by the Visual Studio generator)
if(CMAKE_GENERATOR MATCHES "Visual Studio.*" AND (FCONFIG_TEST_BUILD_SHARED OR VCPKG_TARGET_TRIPLET STREQUAL "x64-windows"))
	add_custom_command(
		TARGET usage_test_executable
		POST_BUILD
		COMMAND ${CMAKE_COMMAND} -E copy $<TARGET_RUNTIME_DLLS:usage_test_executable> $<TARGET_FILE_DIR:usage_test_executable>
		COMMAND_EXPAND_LISTS
	)
endif()

setup_fconfig(
	MAIN_CONFIG_PATHS ${CMAKE_SOURCE_DIR}/data/config.yaml
	TARGET_NAMES usage_test_executable
)

# move the "custom" config file to the build directory (used as argv[1])
add_custom_command(
	TARGET usage_test_executable
	POST_BUILD
	COMMAND ${CMAKE_COMMAND} -E copy ${CMAKE_SOURCE_DIR}/config.yaml $<TARGET_FILE_DIR:usage_test_executable>/config.yaml
)

# add test that executes the built executable
add_test(NAME usage_test COMMAND usage_test_executable $<TARGET_FILE_DIR:usage_test_executable>/config.yaml)
set_property(TEST usage_test PROPERTY PASS_REGULAR_EXPRESSION "2")

