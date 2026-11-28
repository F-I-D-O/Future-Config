# Common setup of the platform tests (main, usage, and vcpkg tests). Included by the ctest starter scripts, which are
# run by run_tests.cmake.
#
# Input variables:
#   FCONFIG_TEST_PLATFORM_NAME: name of the tested variant (required)
#   FCONFIG_VCPKG_TRIPLET: vcpkg triplet used for the dependencies (required)
#   FCONFIG_TEST_BUILD_ROOT: directory for the build directories of all variants (default: cpp/ctest-build)
#   FCONFIG_CTEST_CONFIGURATION: build configuration (default: Release)
#   FCONFIG_TEST_SUBMIT: if OFF, the results are not submitted to CDash (default: ON)
#
# Output variables:
#   FCONFIG_CPP_DIR: the cpp directory of the repository
#   FCONFIG_PORT_DIR: directory with the vcpkg port of future-config
#   FCONFIG_VCPKG_EXECUTABLE, FCONFIG_TOOLCHAIN: vcpkg executable and CMake toolchain file from VCPKG_ROOT
#   FCONFIG_VCPKG_INSTALLED_DIR: vcpkg install root used by the tested variant (in its build directory)
#   FCONFIG_VCPKG_ARGS: vcpkg arguments selecting the triplet and the install root

cmake_path(GET CMAKE_CURRENT_LIST_DIR PARENT_PATH FCONFIG_TEST_DIR)
cmake_path(GET FCONFIG_TEST_DIR PARENT_PATH FCONFIG_CPP_DIR)
set(FCONFIG_PORT_DIR "${FCONFIG_CPP_DIR}/port")

foreach(required_variable FCONFIG_TEST_PLATFORM_NAME FCONFIG_VCPKG_TRIPLET)
	if(NOT ${required_variable})
		message(FATAL_ERROR "${required_variable} must be set")
	endif()
endforeach()

if(NOT FCONFIG_CTEST_CONFIGURATION)
	set(FCONFIG_CTEST_CONFIGURATION Release)
endif()

if(NOT DEFINED FCONFIG_TEST_SUBMIT)
	set(FCONFIG_TEST_SUBMIT ON)
endif()

if(NOT FCONFIG_TEST_BUILD_ROOT)
	set(FCONFIG_TEST_BUILD_ROOT "${FCONFIG_CPP_DIR}/ctest-build")
endif()

# vcpkg
if(NOT DEFINED ENV{VCPKG_ROOT})
	message(FATAL_ERROR
		"The VCPKG_ROOT environment variable is not set. Set it to the root directory of the vcpkg installation."
	)
endif()
file(TO_CMAKE_PATH "$ENV{VCPKG_ROOT}" FCONFIG_VCPKG_ROOT)
set(FCONFIG_TOOLCHAIN "${FCONFIG_VCPKG_ROOT}/scripts/buildsystems/vcpkg.cmake")
find_program(FCONFIG_VCPKG_EXECUTABLE vcpkg PATHS "${FCONFIG_VCPKG_ROOT}" NO_DEFAULT_PATH REQUIRED)

# Sets the build directory of the variant and the vcpkg install root in it. The vcpkg packages are installed to the
# build directory, so that the vcpkg installation itself is not modified by the tests.
macro(fconfig_set_test_build_directory suite_name)
	set(CTEST_BINARY_DIRECTORY "${FCONFIG_TEST_BUILD_ROOT}/${suite_name}-${FCONFIG_TEST_PLATFORM_NAME}")
	set(FCONFIG_VCPKG_INSTALLED_DIR "${CTEST_BINARY_DIRECTORY}/vcpkg_installed")
	set(FCONFIG_VCPKG_ARGS
		--triplet=${FCONFIG_VCPKG_TRIPLET}
		--x-install-root=${FCONFIG_VCPKG_INSTALLED_DIR}
	)
endmacro()

# Installs the dependencies of future-config to the vcpkg install root of the variant.
function(fconfig_install_dependencies result_variable)
	set(command "${FCONFIG_VCPKG_EXECUTABLE}" install fkyaml inja spdlog tclap fmt ${FCONFIG_VCPKG_ARGS})
	list(JOIN command " " command_string)
	message("Installing dependencies using: ${command_string}")
	execute_process(COMMAND ${command} RESULT_VARIABLE result)
	set(${result_variable} ${result} PARENT_SCOPE)
endfunction()

# Prints the end of the last log of a failed step (Configure, Build, or Test). The logs are otherwise only available in
# the build directory, which does not exist anymore when a container variant finishes.
function(fconfig_print_step_log step)
	file(GLOB logs "${CTEST_BINARY_DIRECTORY}/Testing/Temporary/Last${step}_*.log")
	foreach(log IN LISTS logs)
		file(STRINGS "${log}" lines)
		list(LENGTH lines line_count)
		if(line_count GREATER 200)
			math(EXPR first_line "${line_count} - 200")
			list(SUBLIST lines ${first_line} 200 lines)
		endif()
		list(JOIN lines "\n" text)
		message("---- end of ${log} ----\n${text}\n----")
	endforeach()
endfunction()

# Submits the results to CDash (if enabled), and fails if the variant failed. To be called at the end of the starter
# script with a list of problems (empty if the variant passed).
function(fconfig_finish_test)
	if(FCONFIG_TEST_SUBMIT)
		message("Submitting results")
		ctest_submit(RETURN_VALUE submit_result CAPTURE_CMAKE_ERROR submit_error)
		if(NOT submit_result EQUAL 0 OR NOT submit_error EQUAL 0)
			message(WARNING "The results were not submitted to CDash")
		endif()
	endif()

	if(ARGN)
		list(JOIN ARGN ", " problems)
		message(FATAL_ERROR "Variant ${FCONFIG_TEST_PLATFORM_NAME} failed: ${problems}")
	endif()
	message("Variant ${FCONFIG_TEST_PLATFORM_NAME} passed")
endfunction()
