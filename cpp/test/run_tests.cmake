# Runs the platform tests: the main, usage, and vcpkg tests for all the supported platforms.
#
# Usage:
#   cmake [-D <variable>=<value> ...] -P run_tests.cmake
#
# The Linux variants are run in containers (docker is required), so they can be run on any system. The Windows variants
# are run natively, and therefore, they are skipped if the script is not run on Windows. On Windows, the VCPKG_ROOT
# environment variable has to be set to the root directory of the vcpkg installation.
#
# Variables:
#   FCONFIG_TEST_SUITES: list of suites to run: main, usage, vcpkg (default: all)
#   FCONFIG_TEST_VARIANTS: regular expression selecting the variants by their name, e.g. "gcc-11" or "^usage-windows"
#     (default: all variants)
#   FCONFIG_TEST_SUBMIT: if OFF, the results are not submitted to CDash (default: ON)
#   FCONFIG_TEST_BUILD_ROOT: directory for the build directories of the native variants, the logs, and the sources
#     prepared for the containers (default: cpp/ctest-build)
#   FCONFIG_TEST_LIST_ONLY: if ON, the selected variants are only listed

cmake_minimum_required(VERSION 3.31)

cmake_path(GET CMAKE_CURRENT_LIST_DIR PARENT_PATH FCONFIG_CPP_DIR)
cmake_path(GET FCONFIG_CPP_DIR PARENT_PATH FCONFIG_REPOSITORY_DIR)

if(NOT FCONFIG_TEST_SUITES)
	set(FCONFIG_TEST_SUITES main usage vcpkg)
endif()
if(NOT DEFINED FCONFIG_TEST_SUBMIT)
	set(FCONFIG_TEST_SUBMIT ON)
endif()
if(NOT FCONFIG_TEST_BUILD_ROOT)
	set(FCONFIG_TEST_BUILD_ROOT "${FCONFIG_CPP_DIR}/ctest-build")
endif()

# starter scripts of the suites, relative to the cpp directory
set(FCONFIG_STARTER_main test/ctest_starter.cmake)
set(FCONFIG_STARTER_usage test/usage_test/ctest_starter.cmake)
set(FCONFIG_STARTER_vcpkg test/vcpkg_tests/ctest_starter.cmake)


# CONTAINER IMAGES
# Each image is built from docker/Dockerfile with the listed build arguments.
set(FCONFIG_IMAGES gcc-latest gcc-11)
set(FCONFIG_IMAGE_ARGS_gcc-latest BASE_IMAGE=gcc:latest)
set(FCONFIG_IMAGE_ARGS_gcc-11 BASE_IMAGE=ubuntu:22.04 COMPILER_PACKAGES=g++)


# VARIANTS
# add_variant(<suite> <name> <platform> <triplet> [SHARED] [VCPKG_INSTALL] [CONFIGURATION <configuration>])
# The platform is either "windows" (run natively) or the name of a container image. The full name of the variant is
# <suite>-<name>.
set(FCONFIG_VARIANTS)
function(add_variant suite name platform triplet)
	cmake_parse_arguments(PARSE_ARGV 4 VARIANT "SHARED;VCPKG_INSTALL" "CONFIGURATION" "")
	if(NOT VARIANT_CONFIGURATION)
		set(VARIANT_CONFIGURATION Release)
	endif()

	set(variant "${suite}-${name}")
	set(arguments
		-D FCONFIG_TEST_PLATFORM_NAME=${name}
		-D FCONFIG_VCPKG_TRIPLET=${triplet}
		-D FCONFIG_CTEST_CONFIGURATION=${VARIANT_CONFIGURATION}
		-D FCONFIG_TEST_BUILD_SHARED=${VARIANT_SHARED}
		-D FCONFIG_VCPKG_INSTALL=${VARIANT_VCPKG_INSTALL}
		-D FCONFIG_TEST_SUBMIT=${FCONFIG_TEST_SUBMIT}
	)

	list(APPEND FCONFIG_VARIANTS ${variant})
	set(FCONFIG_VARIANTS ${FCONFIG_VARIANTS} PARENT_SCOPE)
	set(FCONFIG_VARIANT_SUITE_${variant} ${suite} PARENT_SCOPE)
	set(FCONFIG_VARIANT_PLATFORM_${variant} ${platform} PARENT_SCOPE)
	set(FCONFIG_VARIANT_CONFIGURATION_${variant} ${VARIANT_CONFIGURATION} PARENT_SCOPE)
	set(FCONFIG_VARIANT_ARGUMENTS_${variant} ${arguments} PARENT_SCOPE)
endfunction()

# main tests: configuration, build, and unit tests
add_variant(main windows windows x64-windows)
add_variant(main windows-shared windows x64-windows SHARED)
add_variant(main gcc-latest gcc-latest x64-linux)
add_variant(main gcc-latest-shared gcc-latest x64-linux SHARED)
add_variant(main gcc-11 gcc-11 x64-linux)

# usage tests, future-config installed using CMake
add_variant(usage windows windows x64-windows-static)
add_variant(usage windows-shared windows x64-windows SHARED)
add_variant(usage windows-shared-debug windows x64-windows SHARED CONFIGURATION Debug)
add_variant(usage gcc-latest gcc-latest x64-linux)
add_variant(usage gcc-11 gcc-11 x64-linux)

# usage tests, future-config installed using vcpkg
add_variant(usage windows-vcpkg windows x64-windows-static VCPKG_INSTALL)
add_variant(usage windows-shared-vcpkg windows x64-windows SHARED VCPKG_INSTALL)
add_variant(usage gcc-latest-vcpkg gcc-latest x64-linux VCPKG_INSTALL)

# vcpkg tests: installation of the vcpkg port
add_variant(vcpkg x64-windows windows x64-windows)
add_variant(vcpkg x64-windows-static windows x64-windows-static)
add_variant(vcpkg x64-windows-static-md windows x64-windows-static-md)
add_variant(vcpkg x64-linux-gcc-latest gcc-latest x64-linux)
add_variant(vcpkg x64-linux-gcc-11 gcc-11 x64-linux)


# SELECTION
foreach(suite IN LISTS FCONFIG_TEST_SUITES)
	if(NOT DEFINED FCONFIG_STARTER_${suite})
		message(FATAL_ERROR "Unknown test suite: ${suite}. The available suites are: main, usage, vcpkg")
	endif()
endforeach()

set(selected_variants)
set(used_images)
set(windows_variant_selected OFF)
foreach(variant IN LISTS FCONFIG_VARIANTS)
	if(NOT FCONFIG_VARIANT_SUITE_${variant} IN_LIST FCONFIG_TEST_SUITES)
		continue()
	endif()
	if(FCONFIG_TEST_VARIANTS AND NOT variant MATCHES "${FCONFIG_TEST_VARIANTS}")
		continue()
	endif()
	list(APPEND selected_variants ${variant})
	if(FCONFIG_VARIANT_PLATFORM_${variant} STREQUAL "windows")
		set(windows_variant_selected ON)
	else()
		list(APPEND used_images ${FCONFIG_VARIANT_PLATFORM_${variant}})
	endif()
endforeach()
list(REMOVE_DUPLICATES used_images)

if(NOT selected_variants)
	message(FATAL_ERROR "No variant selected. The available variants are: ${FCONFIG_VARIANTS}")
endif()

if(FCONFIG_TEST_LIST_ONLY)
	foreach(variant IN LISTS selected_variants)
		message("${variant} (${FCONFIG_VARIANT_PLATFORM_${variant}})")
	endforeach()
	return()
endif()


# REQUIREMENTS
if(used_images)
	find_program(FCONFIG_DOCKER_EXECUTABLE docker)
	if(NOT FCONFIG_DOCKER_EXECUTABLE)
		message(FATAL_ERROR "docker was not found. It is required for the Linux variants.")
	endif()
	execute_process(
		COMMAND "${FCONFIG_DOCKER_EXECUTABLE}" info
		RESULT_VARIABLE docker_result
		OUTPUT_QUIET
		ERROR_VARIABLE docker_error
	)
	if(NOT docker_result EQUAL 0)
		message(FATAL_ERROR "docker is not running. It is required for the Linux variants.\n${docker_error}")
	endif()
endif()

if(windows_variant_selected AND CMAKE_HOST_WIN32 AND NOT DEFINED ENV{VCPKG_ROOT})
	message(FATAL_ERROR
		"The VCPKG_ROOT environment variable is not set. Set it to the root directory of the vcpkg installation."
	)
endif()


# EXECUTION
set(log_dir "${FCONFIG_TEST_BUILD_ROOT}/logs")
file(MAKE_DIRECTORY "${log_dir}")

# Runs a command of a variant, with the output both printed and saved to the log of the variant.
function(run_logged variant result_variable)
	execute_process(
		COMMAND ${ARGN}
		RESULT_VARIABLE result
		OUTPUT_VARIABLE output
		ERROR_VARIABLE output
		ECHO_OUTPUT_VARIABLE
		ECHO_ERROR_VARIABLE
	)
	file(APPEND "${log_dir}/${variant}.log" "${output}")
	set(${result_variable} ${result} PARENT_SCOPE)
endfunction()

# container images
foreach(image IN LISTS used_images)
	message("\n==== Building container image ${image} ====")
	set(build_args)
	foreach(build_arg IN LISTS FCONFIG_IMAGE_ARGS_${image})
		list(APPEND build_args --build-arg ${build_arg})
	endforeach()
	execute_process(
		COMMAND
			"${FCONFIG_DOCKER_EXECUTABLE}" build
			--tag fconfig-test-${image}
			${build_args}
			"${CMAKE_CURRENT_LIST_DIR}/docker"
		RESULT_VARIABLE FCONFIG_IMAGE_RESULT_${image}
	)
endforeach()

# Sources for the containers: they are copied to the containers, so that the tests cannot modify the repository. The
# layout of the repository is preserved, as the vcpkg port refers to the sources by a relative path.
if(used_images)
	set(container_source_dir "${FCONFIG_TEST_BUILD_ROOT}/container-src")
	file(REMOVE_RECURSE "${container_source_dir}")
	file(
		COPY "${FCONFIG_REPOSITORY_DIR}/LICENSE.txt" "${FCONFIG_REPOSITORY_DIR}/test-data"
		DESTINATION "${container_source_dir}"
	)
	file(
		COPY
			"${FCONFIG_CPP_DIR}/CMakeLists.txt"
			"${FCONFIG_CPP_DIR}/CTestConfig.cmake"
			"${FCONFIG_CPP_DIR}/data"
			"${FCONFIG_CPP_DIR}/include"
			"${FCONFIG_CPP_DIR}/install"
			"${FCONFIG_CPP_DIR}/port"
			"${FCONFIG_CPP_DIR}/src"
			"${FCONFIG_CPP_DIR}/test"
		DESTINATION "${container_source_dir}/cpp"
		PATTERN "ctest-build*" EXCLUDE
	)
endif()

string(RANDOM LENGTH 8 run_id)
set(failed_variants)
foreach(variant IN LISTS selected_variants)
	set(platform ${FCONFIG_VARIANT_PLATFORM_${variant}})
	set(starter ${FCONFIG_STARTER_${FCONFIG_VARIANT_SUITE_${variant}}})
	set(ctest_arguments -C ${FCONFIG_VARIANT_CONFIGURATION_${variant}} ${FCONFIG_VARIANT_ARGUMENTS_${variant}})
	file(REMOVE "${log_dir}/${variant}.log")

	message("\n==== ${variant} ====")
	if(platform STREQUAL "windows")
		if(NOT CMAKE_HOST_WIN32)
			message("Skipped: Windows variants can only be run on Windows")
			set(FCONFIG_STATUS_${variant} "skipped (needs Windows)")
			continue()
		endif()
		run_logged(${variant} result
			"${CMAKE_CTEST_COMMAND}" -S "${FCONFIG_CPP_DIR}/${starter}"
			${ctest_arguments}
			-D "FCONFIG_TEST_BUILD_ROOT=${FCONFIG_TEST_BUILD_ROOT}"
		)
	elseif(NOT FCONFIG_IMAGE_RESULT_${platform} EQUAL 0)
		message("Failed: the container image ${platform} was not built")
		set(result 1)
	else()
		set(container fconfig-test-${variant}-${run_id})
		run_logged(${variant} result
			"${FCONFIG_DOCKER_EXECUTABLE}" create --name ${container} fconfig-test-${platform}
			ctest -S /work/cpp/${starter} ${ctest_arguments}
		)
		if(result EQUAL 0)
			run_logged(${variant} result
				"${FCONFIG_DOCKER_EXECUTABLE}" cp "${container_source_dir}/." ${container}:/work
			)
		endif()
		if(result EQUAL 0)
			run_logged(${variant} result "${FCONFIG_DOCKER_EXECUTABLE}" start --attach ${container})
		endif()
		execute_process(COMMAND "${FCONFIG_DOCKER_EXECUTABLE}" rm --force ${container} OUTPUT_QUIET ERROR_QUIET)
	endif()

	if(result EQUAL 0)
		set(FCONFIG_STATUS_${variant} "passed")
	else()
		set(FCONFIG_STATUS_${variant} "FAILED")
		list(APPEND failed_variants ${variant})
	endif()
endforeach()


# SUMMARY
message("\n==== Summary ====")
foreach(variant IN LISTS selected_variants)
	string(LENGTH "${variant}" variant_length)
	math(EXPR padding_length "36 - ${variant_length}")
	string(REPEAT " " ${padding_length} padding)
	message("${variant}${padding}${FCONFIG_STATUS_${variant}}")
endforeach()
message("Logs: ${log_dir}")

if(failed_variants)
	list(LENGTH failed_variants failed_count)
	message(FATAL_ERROR "${failed_count} variant(s) failed: ${failed_variants}")
endif()
