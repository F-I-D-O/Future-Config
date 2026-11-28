# Main tests: configuration, build, and unit tests of the library for one variant.
# See cmake/PlatformTestCommon.cmake for the common input variables. Additional input variables:
#   FCONFIG_TEST_BUILD_SHARED: if ON, the shared library is built
#   FCONFIG_TEST_CONFIGURE_ARGS: additional arguments for the CMake configuration (e.g., the generator platform)

include("${CMAKE_CURRENT_LIST_DIR}/cmake/PlatformTestCommon.cmake")
fconfig_set_test_build_directory(main)

set(CTEST_SOURCE_DIRECTORY ${FCONFIG_CPP_DIR})
set(CTEST_CONFIGURE_COMMAND
	"\"${CMAKE_COMMAND}\""
	"\"${CTEST_SOURCE_DIRECTORY}\""
	-B "\"${CTEST_BINARY_DIRECTORY}\""
	--toolchain "\"${FCONFIG_TOOLCHAIN}\""
	-D CMAKE_BUILD_TYPE=${FCONFIG_CTEST_CONFIGURATION}
	-D VCPKG_TARGET_TRIPLET=${FCONFIG_VCPKG_TRIPLET}
	-D "\"VCPKG_INSTALLED_DIR=${FCONFIG_VCPKG_INSTALLED_DIR}\""
	# the static analysis is a part of the development builds, the platform tests only check the platforms
	-D FCONFIG_ENABLE_CLANG_TIDY=OFF
	${FCONFIG_TEST_CONFIGURE_ARGS}
)
if(FCONFIG_TEST_BUILD_SHARED)
	list(APPEND CTEST_CONFIGURE_COMMAND -D FCONFIG_BUILD_SHARED_LIBS=ON)
endif()
list(JOIN CTEST_CONFIGURE_COMMAND " " CTEST_CONFIGURE_COMMAND)

set(CTEST_BUILD_COMMAND "\"${CMAKE_COMMAND}\" --build \"${CTEST_BINARY_DIRECTORY}\" --config ${FCONFIG_CTEST_CONFIGURATION}")
set(CTEST_BUILD_NAME ${FCONFIG_TEST_PLATFORM_NAME})
set(CTEST_SITE "Future-Config local test")

message("Deleting previous test build directory")
file(REMOVE_RECURSE "${CTEST_BINARY_DIRECTORY}")

message("Starting CDash test configuration")
ctest_start(Experimental)

set(problems)
fconfig_install_dependencies(dependencies_result)
if(NOT dependencies_result EQUAL 0)
	list(APPEND problems "installation of the dependencies failed")
else()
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
