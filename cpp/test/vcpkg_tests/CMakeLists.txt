cmake_minimum_required(VERSION 3.22)

project(future-config-vcpgk-tests NONE)

enable_testing()

# ensure the triplet and the vcpkg executable are set
foreach(required_variable FCONFIG_VCPKG_TEST_TRIPLET FCONFIG_VCPKG_EXECUTABLE)
	if(NOT ${required_variable})
		message(FATAL_ERROR "${required_variable} must be set")
	endif()
endforeach()

# The packages are installed to the build directory, so that the vcpkg installation itself is not modified. The binary
# cache is disabled, as vcpkg cannot detect the changes in the future-config sources.
set(FCONFIG_PORT_DIR "${CMAKE_CURRENT_LIST_DIR}/../../port")
add_test(
	NAME vcpkg_install_test
	COMMAND
		"${FCONFIG_VCPKG_EXECUTABLE}"
		install
		future-config
		--overlay-ports=${FCONFIG_PORT_DIR}
		--binarysource=clear
		--triplet=${FCONFIG_VCPKG_TEST_TRIPLET}
		--x-install-root=${CMAKE_BINARY_DIR}/vcpkg_installed
)
set_tests_properties(vcpkg_install_test PROPERTIES TIMEOUT 3600)
