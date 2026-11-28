# Vcpkg tests: future-config is installed using its vcpkg port.
# See ../cmake/PlatformTestCommon.cmake for the input variables.

cmake_path(GET CMAKE_CURRENT_LIST_DIR PARENT_PATH FCONFIG_TEST_DIR)
include("${FCONFIG_TEST_DIR}/cmake/PlatformTestCommon.cmake")
fconfig_set_test_build_directory(vcpkg)

set(CTEST_SOURCE_DIRECTORY ${CMAKE_CURRENT_LIST_DIR})
set(CTEST_CONFIGURE_COMMAND
	"\"${CMAKE_COMMAND}\""
	"\"${CTEST_SOURCE_DIRECTORY}\""
	-B "\"${CTEST_BINARY_DIRECTORY}\""
	-D FCONFIG_VCPKG_TEST_TRIPLET=${FCONFIG_VCPKG_TRIPLET}
	-D "\"FCONFIG_VCPKG_EXECUTABLE=${FCONFIG_VCPKG_EXECUTABLE}\""
)
list(JOIN CTEST_CONFIGURE_COMMAND " " CTEST_CONFIGURE_COMMAND)
set(CTEST_SITE "Future-Config vcpkg test")
set(CTEST_BUILD_NAME ${FCONFIG_TEST_PLATFORM_NAME})


message("Deleting previous test build directory")
file(REMOVE_RECURSE "${CTEST_BINARY_DIRECTORY}")

message("Starting CDash test configuration")
ctest_start(Experimental)

set(problems)
message("Configuring test build")
ctest_configure(RETURN_VALUE configure_result)
if(NOT configure_result EQUAL 0)
	list(APPEND problems "configuration failed")
	fconfig_print_step_log(Configure)
else()
	message("Running tests")
	ctest_test(RETURN_VALUE test_result)
	if(NOT test_result EQUAL 0)
		list(APPEND problems "tests failed")
		fconfig_print_step_log(Test)
	endif()
endif()

fconfig_finish_test(${problems})
