# Usage tests: future-config is installed (using CMake or vcpkg) and used by a client project.
# See ../cmake/PlatformTestCommon.cmake for the common input variables. Additional input variables:
#   FCONFIG_VCPKG_INSTALL: if ON, future-config is installed using vcpkg; otherwise, it is installed using CMake
#   FCONFIG_TEST_BUILD_SHARED: if ON, the shared library is used
#   FCONFIG_TEST_CONFIGURE_ARGS: additional arguments for the CMake configuration (e.g., the generator platform)

cmake_path(GET CMAKE_CURRENT_LIST_DIR PARENT_PATH FCONFIG_TEST_DIR)
include("${FCONFIG_TEST_DIR}/cmake/PlatformTestCommon.cmake")
fconfig_set_test_build_directory(usage)

# future-config is installed to the build directory, so that no administrator rights are needed
set(FCONFIG_INSTALL_PREFIX "${CTEST_BINARY_DIRECTORY}/install")

set(CTEST_SOURCE_DIRECTORY ${CMAKE_CURRENT_LIST_DIR})
set(CTEST_CONFIGURE_COMMAND
	"\"${CMAKE_COMMAND}\""
	"\"${CTEST_SOURCE_DIRECTORY}\""
	-B "\"${CTEST_BINARY_DIRECTORY}\""
	--toolchain "\"${FCONFIG_TOOLCHAIN}\""
	-D CMAKE_BUILD_TYPE=${FCONFIG_CTEST_CONFIGURATION}
	-D VCPKG_TARGET_TRIPLET=${FCONFIG_VCPKG_TRIPLET}
	-D "\"VCPKG_INSTALLED_DIR=${FCONFIG_VCPKG_INSTALLED_DIR}\""
	-D FCONFIG_TEST_BUILD_SHARED=${FCONFIG_TEST_BUILD_SHARED}
	${FCONFIG_TEST_CONFIGURE_ARGS}
)
if(NOT FCONFIG_VCPKG_INSTALL)
	list(APPEND CTEST_CONFIGURE_COMMAND -D "\"CMAKE_PREFIX_PATH=${FCONFIG_INSTALL_PREFIX}\"")
endif()
list(JOIN CTEST_CONFIGURE_COMMAND " " CTEST_CONFIGURE_COMMAND)

set(CTEST_BUILD_COMMAND "\"${CMAKE_COMMAND}\" --build \"${CTEST_BINARY_DIRECTORY}\" --config ${FCONFIG_CTEST_CONFIGURATION}")
set(CTEST_BUILD_NAME ${FCONFIG_TEST_PLATFORM_NAME})
set(CTEST_SITE "Future-Config usage test")

message("Deleting previous test build directory")
file(REMOVE_RECURSE "${CTEST_BINARY_DIRECTORY}")

message("Starting CDash test configuration")
ctest_start(Experimental)

# Runs a command of the future-config installation, and sets the install result
macro(run_install_command description)
	if(FCONFIG_INSTALL_RESULT EQUAL 0)
		list(JOIN FCONFIG_INSTALL_COMMAND " " FCONFIG_INSTALL_COMMAND_STR)
		message("${description} using: ${FCONFIG_INSTALL_COMMAND_STR}")
		execute_process(COMMAND ${FCONFIG_INSTALL_COMMAND} RESULT_VARIABLE FCONFIG_INSTALL_RESULT)
	endif()
endmacro()

fconfig_install_dependencies(FCONFIG_INSTALL_RESULT)

if(FCONFIG_VCPKG_INSTALL)
	# The dependencies are already installed, so only future-config is built here. The binary cache is disabled, as
	# vcpkg cannot detect the changes in the future-config sources.
	set(FCONFIG_INSTALL_COMMAND
		"${FCONFIG_VCPKG_EXECUTABLE}"
		install
		future-config
		${FCONFIG_VCPKG_ARGS}
		--overlay-ports=${FCONFIG_PORT_DIR}
		--binarysource=clear
	)
	run_install_command("Installing future-config")
else()
	set(FCONFIG_BUILD_DIR_FOR_INSTALL "${CTEST_BINARY_DIRECTORY}/future-config-install")

	set(FCONFIG_INSTALL_COMMAND
		"${CMAKE_COMMAND}"
		"${FCONFIG_CPP_DIR}"
		-B "${FCONFIG_BUILD_DIR_FOR_INSTALL}"
		--toolchain "${FCONFIG_TOOLCHAIN}"
		-D CMAKE_BUILD_TYPE=${FCONFIG_CTEST_CONFIGURATION}
		-D VCPKG_TARGET_TRIPLET=${FCONFIG_VCPKG_TRIPLET}
		-D "VCPKG_INSTALLED_DIR=${FCONFIG_VCPKG_INSTALLED_DIR}"
		-D "CMAKE_INSTALL_PREFIX=${FCONFIG_INSTALL_PREFIX}"
		-D FCONFIG_BUILD_SHARED_LIBS=${FCONFIG_TEST_BUILD_SHARED}
		-D FCONFIG_ENABLE_TESTS=OFF
		${FCONFIG_TEST_CONFIGURE_ARGS}
	)
	run_install_command("Configuring future-config")

	set(FCONFIG_INSTALL_COMMAND
		"${CMAKE_COMMAND}"
		--build "${FCONFIG_BUILD_DIR_FOR_INSTALL}"
		--config ${FCONFIG_CTEST_CONFIGURATION}
		--target install
	)
	run_install_command("Installing future-config")
endif()

set(problems)
if(NOT FCONFIG_INSTALL_RESULT EQUAL 0)
	list(APPEND problems "installation of future-config failed")
else()
	message("Deleting the generated configuration files from previous tests")
	file(REMOVE_RECURSE "${CTEST_SOURCE_DIRECTORY}/src/config")

	message("Configuring test build")
	ctest_configure(RETURN_VALUE configure_result)
	if(NOT configure_result EQUAL 0)
		list(APPEND problems "configuration failed")
		fconfig_print_step_log(Configure)
	else()
		message("Building")
		ctest_build(RETURN_VALUE build_result NUMBER_ERRORS build_errors)
		if(NOT build_result EQUAL 0 OR NOT build_errors EQUAL 0)
			list(APPEND problems "build failed")
			fconfig_print_step_log(Build)
		else()
			message("Running tests")
			ctest_test(RETURN_VALUE test_result)
			if(NOT test_result EQUAL 0)
				list(APPEND problems "tests failed")
				fconfig_print_step_log(Test)
			endif()
		endif()
	endif()
endif()

fconfig_finish_test(${problems})
