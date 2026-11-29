# GOOGLE TEST
include(GoogleTest) # cmake module
include(CTest) # for functional tests

# set the policy CMP0135 to use correct timestamp for archives downloaded by FetchContent
#cmake_policy(SET CMP0135 NEW)

# do not install gtest
set(BUILD_GMOCK OFF)

set(INSTALL_GTEST OFF)
set(gtest_force_shared_crt ON CACHE BOOL "" FORCE)

include(FetchContent)
FetchContent_Declare(
	googletest
	DOWNLOAD_EXTRACT_TIMESTAMP ON
	URL https://github.com/google/googletest/archive/6910c9d9165801d8827d628cb72eb7ea9dd538c5.zip
	#	EXCLUDE_FROM_ALL
)
# For Windows: Prevent overriding the parent project's compiler/linker settings

FetchContent_MakeAvailable(googletest)
# disable building google test targets by default
#set_target_properties(gtest PROPERTIES EXCLUDE_FROM_ALL TRUE)
#set_target_properties(gtest_main PROPERTIES EXCLUDE_FROM_ALL TRUE)


# MY TEST TARGET
set(FCONFIG_SRC_DIR "${PROJECT_SOURCE_DIR}/src")
#set(CMAKE_RUNTIME_OUTPUT_DIRECTORY "${CMAKE_BINARY_DIR}/../")
message(STATUS "CMAKE_CURRENT_BINARY_DIR : ${CMAKE_CURRENT_BINARY_DIR}")

add_executable(test_run
	#	EXCLUDE_FROM_ALL
	${FCONFIG_SRC_DIR}/binding.cpp
	${FCONFIG_SRC_DIR}/Builder.cpp
	${FCONFIG_SRC_DIR}/command_line_loading.cpp
	${FCONFIG_SRC_DIR}/Command_line_parser.cpp
	${FCONFIG_SRC_DIR}/common.cpp
	${FCONFIG_SRC_DIR}/config_logging.cpp
	${FCONFIG_SRC_DIR}/Config_object.cpp
	${FCONFIG_SRC_DIR}/loading.cpp
	${FCONFIG_SRC_DIR}/Merger.cpp
	${FCONFIG_SRC_DIR}/Parser.cpp
	${FCONFIG_SRC_DIR}/Resolver.cpp
	${FCONFIG_SRC_DIR}/resources.cpp
	${FCONFIG_SRC_DIR}/typing.cpp
	${FCONFIG_SRC_DIR}/variable_processing.cpp
	binding_test.cpp
	bulider_tests.cpp
	command_line_parser_test.cpp
	common.cpp
	config_logging_test.cpp
	merger_test.cpp
	object_array_test.cpp
	resolver_tests.cpp
	typing_test.cpp
	config_object_test.cpp
	compile_time_tests.cpp
	compile_time_tests.h
	load_options_copy_test.cpp
	configuration_tests.cpp
)

# disable module scanning for the test target to avoid translation unit name conflict with MSBuild.
set_property(TARGET test_run PROPERTY CXX_SCAN_FOR_MODULES OFF)

# Static analysis (see ../.clang-tidy): the test target contains all the library sources and all the tests, so all of
# them are checked when it is compiled.
if(FCONFIG_ENABLE_CLANG_TIDY)
	set(FCONFIG_CLANG_TIDY_OFF_HINT "Set FCONFIG_ENABLE_CLANG_TIDY to OFF to build the tests without the static analysis.")
	if(NOT CMAKE_GENERATOR MATCHES "Makefiles|Ninja")
		message(FATAL_ERROR "The ${CMAKE_GENERATOR} generator cannot run clang-tidy. ${FCONFIG_CLANG_TIDY_OFF_HINT}")
	endif()
	find_program(FCONFIG_CLANG_TIDY_EXECUTABLE clang-tidy)
	if(NOT FCONFIG_CLANG_TIDY_EXECUTABLE)
		message(FATAL_ERROR "clang-tidy not found. ${FCONFIG_CLANG_TIDY_OFF_HINT}")
	endif()
	execute_process(
		COMMAND "${FCONFIG_CLANG_TIDY_EXECUTABLE}" --version
		OUTPUT_VARIABLE FCONFIG_CLANG_TIDY_VERSION_OUTPUT
		COMMAND_ERROR_IS_FATAL ANY
	)
	string(REGEX MATCH "version ([0-9]+)" FCONFIG_CLANG_TIDY_VERSION_MATCH "${FCONFIG_CLANG_TIDY_VERSION_OUTPUT}")
	if(CMAKE_MATCH_1 LESS 17)
		message(FATAL_ERROR
			"clang-tidy 17 or newer is required, found ${FCONFIG_CLANG_TIDY_EXECUTABLE}: "
			"${FCONFIG_CLANG_TIDY_VERSION_OUTPUT}. ${FCONFIG_CLANG_TIDY_OFF_HINT}"
		)
	endif()
	set(FCONFIG_CLANG_TIDY_COMMAND "${FCONFIG_CLANG_TIDY_EXECUTABLE}")
	if(CMAKE_CXX_COMPILER_ID STREQUAL "MSVC")
		# clang-tidy ignores the MSVC options that start with a slash, so it would analyse the code with the exceptions
		# disabled (/EHsc is in the default CMake flags), and report every throw and try as an error
		list(APPEND FCONFIG_CLANG_TIDY_COMMAND --extra-arg=-EHsc)
	endif()
	set_property(TARGET test_run PROPERTY CXX_CLANG_TIDY "${FCONFIG_CLANG_TIDY_COMMAND}")

	# Check of the exported symbols (see cmake/missing_exports.query): clang-query parses a source file that includes
	# all the public headers, as a client of the shared library would see them. clang-query is taken from the same LLVM
	# installation as clang-tidy.
	file(REAL_PATH "${FCONFIG_CLANG_TIDY_EXECUTABLE}" FCONFIG_CLANG_TIDY_REAL_PATH)
	cmake_path(GET FCONFIG_CLANG_TIDY_REAL_PATH PARENT_PATH FCONFIG_LLVM_BIN_DIR)
	find_program(FCONFIG_CLANG_QUERY_EXECUTABLE clang-query HINTS "${FCONFIG_LLVM_BIN_DIR}")
	if(NOT FCONFIG_CLANG_QUERY_EXECUTABLE)
		message(FATAL_ERROR "clang-query not found. ${FCONFIG_CLANG_TIDY_OFF_HINT}")
	endif()

	file(GLOB FCONFIG_PUBLIC_HEADERS "${PROJECT_SOURCE_DIR}/include/future-config/*.h")
	set(FCONFIG_EXPORT_CHECK_SOURCE "${CMAKE_CURRENT_BINARY_DIR}/export_check.cpp")
	set(FCONFIG_EXPORT_CHECK_STAMP "${CMAKE_CURRENT_BINARY_DIR}/export_check.stamp")
	list(TRANSFORM FCONFIG_PUBLIC_HEADERS REPLACE "(.+)" "#include \"\\1\"" OUTPUT_VARIABLE FCONFIG_EXPORT_CHECK_INCLUDES)
	list(JOIN FCONFIG_EXPORT_CHECK_INCLUDES "\n" FCONFIG_EXPORT_CHECK_INCLUDES)
	file(CONFIGURE OUTPUT "${FCONFIG_EXPORT_CHECK_SOURCE}" CONTENT "${FCONFIG_EXPORT_CHECK_INCLUDES}\n" @ONLY)

	# The include directories and definitions of the shared library are used, without the definitions that change
	# the export macro. The test directory provides config/config_paths.h included by configuration.h.
	set(FCONFIG_EXPORT_CHECK_ARGS
		-std=c++20
		-fexceptions
		"-I${CMAKE_CURRENT_SOURCE_DIR}"
		"$<LIST:TRANSFORM,$<TARGET_PROPERTY:future-config,INCLUDE_DIRECTORIES>,PREPEND,-I>"
		"$<LIST:TRANSFORM,$<TARGET_PROPERTY:future-config,COMPILE_DEFINITIONS>,PREPEND,-D>"
	)
	add_custom_command(
		OUTPUT "${FCONFIG_EXPORT_CHECK_STAMP}"
		COMMAND
			${CMAKE_COMMAND}
			-D "CLANG_QUERY_EXECUTABLE=${FCONFIG_CLANG_QUERY_EXECUTABLE}"
			-D "QUERY_FILE=${CMAKE_CURRENT_SOURCE_DIR}/cmake/missing_exports.query"
			-D "SOURCE_FILE=${FCONFIG_EXPORT_CHECK_SOURCE}"
			-D "COMPILER_ARGS=$<JOIN:${FCONFIG_EXPORT_CHECK_ARGS},$<SEMICOLON>>"
			-D "STAMP_FILE=${FCONFIG_EXPORT_CHECK_STAMP}"
			-P "${CMAKE_CURRENT_SOURCE_DIR}/cmake/CheckExports.cmake"
		DEPENDS
			${FCONFIG_PUBLIC_HEADERS}
			"${CMAKE_CURRENT_SOURCE_DIR}/cmake/missing_exports.query"
			"${CMAKE_CURRENT_SOURCE_DIR}/cmake/CheckExports.cmake"
		COMMENT "Checking that the declarations in the public headers are exported"
		VERBATIM
	)
	add_custom_target(export_check DEPENDS "${FCONFIG_EXPORT_CHECK_STAMP}")
	add_dependencies(test_run export_check)
endif()

add_dependencies(test_run fconfig_builder)

target_compile_definitions(test_run PRIVATE FUTURE_CONFIG_STATIC_DEFINE) # static flag for the export header

# the test directory itself has to be in the include directories, so that the config/config_paths.h included from
# configuration.h is found by all compilers (only MSVC searches the directories of the including files).
target_include_directories(test_run PRIVATE ${FCONFIG_SRC_DIR} ${PROJECT_SOURCE_DIR}/include ${CMAKE_CURRENT_SOURCE_DIR})

target_link_libraries(test_run PRIVATE fkYAML::fkYAML)
target_link_libraries(test_run PRIVATE pantor::inja)
target_link_libraries(test_run PRIVATE GTest::gtest_main)
target_link_libraries(test_run PRIVATE spdlog::spdlog)

# test data: the config files shared by all implementations (test-data in the repository root), and the C++ specific
# data (expected outputs of the builder)
add_custom_command(
	TARGET test_run
	POST_BUILD
	COMMAND ${CMAKE_COMMAND} -E copy_directory ${CMAKE_SOURCE_DIR}/../test-data $<TARGET_FILE_DIR:test_run>/data/test
	COMMAND ${CMAKE_COMMAND} -E copy_directory ${CMAKE_SOURCE_DIR}/data/test $<TARGET_FILE_DIR:test_run>/data/test
)

# config template for the builder tool
add_custom_command(
	TARGET test_run
	POST_BUILD
	COMMAND ${CMAKE_COMMAND} -E copy ${CMAKE_SOURCE_DIR}/data/config.jinja $<TARGET_FILE_DIR:test_run>/data/config.jinja
)

# enable automatic discovery of tests
gtest_discover_tests(test_run)

# fconfig_builder tests
set(FCONFIG_EXPECTED_OUTPUT [===[]===])
add_test(
	NAME fconfig_builder_missing_config_file
	COMMAND
		${CMAKE_COMMAND}
		-D TEST_EXECUTABLE=$<TARGET_FILE:fconfig_builder>
		-D TEST_ARGS=--name\;test\;--source_dir\;src
		-D "EXPECTED_OUTPUT=PARSE ERROR:[ \t\r\n]*Required argument missing: main.*"
		-P ${CMAKE_CURRENT_SOURCE_DIR}/cmake/RunFailingTest.cmake
)

# Test run_fconfig_builder from setupFunctions.cmake using the usage_test project
add_test(
	NAME run_fconfig_builder_success
	COMMAND
		${CMAKE_COMMAND}
		-D USAGE_TEST_SOURCE_DIR=${CMAKE_CURRENT_SOURCE_DIR}/usage_test
		-D SETUP_FUNCTIONS_PATH=${PROJECT_SOURCE_DIR}/install/setupFunctions.cmake
		-D FCONFIG_BUILDER_EXECUTABLE=$<TARGET_FILE:fconfig_builder>
		-D EXPECTED_CONFIG_PATH=${CMAKE_CURRENT_SOURCE_DIR}/cmake/expected_usage_test_config.h
		-P ${CMAKE_CURRENT_SOURCE_DIR}/cmake/RunFconfigBuilderTest.cmake
)
set_tests_properties(run_fconfig_builder_success PROPERTIES REQUIRED_FILES $<TARGET_FILE:fconfig_builder>)

# Test generate_master_config_headers from setupFunctions.cmake (plain CMake, no project)
# Test 1: one main config file
add_test(
	NAME generate_master_config_headers_one_config
	COMMAND
		${CMAKE_COMMAND}
		-D SETUP_FUNCTIONS_PATH=${PROJECT_SOURCE_DIR}/install/setupFunctions.cmake
		-D TEST_OUTPUT_DIR=${CMAKE_CURRENT_BINARY_DIR}/GenerateMasterConfigHeadersTest_one
		-D EXPECTED_CONFIG_PATHS_PATH=${CMAKE_CURRENT_SOURCE_DIR}/cmake/expected_config_paths.h
		-D MASTER_CONFIG_PATHS=config.yaml
		-P ${CMAKE_CURRENT_SOURCE_DIR}/cmake/RunGenerateMasterConfigHeadersTest.cmake
)

# Test 2: two main config files
add_test(
	NAME generate_master_config_headers_two_configs
	COMMAND
		${CMAKE_COMMAND}
		-D SETUP_FUNCTIONS_PATH=${PROJECT_SOURCE_DIR}/install/setupFunctions.cmake
		-D TEST_OUTPUT_DIR=${CMAKE_CURRENT_BINARY_DIR}/GenerateMasterConfigHeadersTest_two
		-D EXPECTED_CONFIG_PATHS_PATH=${CMAKE_CURRENT_SOURCE_DIR}/cmake/expected_config_paths_two.h
		-D "MASTER_CONFIG_PATHS=config.yaml;other.yaml"
		-P ${CMAKE_CURRENT_SOURCE_DIR}/cmake/RunGenerateMasterConfigHeadersTest.cmake
)

# Test that copy_master_config from setupFunctions.cmake fails if CONFIG_PATHS is empty (plain CMake, no project)
add_test(
	NAME copy_master_config_empty_config_paths
	COMMAND
		${CMAKE_COMMAND}
		-D TEST_EXECUTABLE=${CMAKE_COMMAND}
		-D TEST_ARGS=-D\;SETUP_FUNCTIONS_PATH=${PROJECT_SOURCE_DIR}/install/setupFunctions.cmake\;-P\;${CMAKE_CURRENT_SOURCE_DIR}/cmake/CopyMasterConfigEmptyConfigPaths.cmake
		-D "EXPECTED_OUTPUT=.*CONFIG_PATHS is empty: no master config file would be copied.*"
		-P ${CMAKE_CURRENT_SOURCE_DIR}/cmake/RunFailingTest.cmake
)

# Test setup_fconfig from setupFunctions.cmake using a small CMake project
add_test(
	NAME setup_fconfig_success
	COMMAND
		${CMAKE_COMMAND}
		-D SETUP_FCONFIG_TEST_SOURCE_DIR=${CMAKE_CURRENT_SOURCE_DIR}/cmake/setup_fconfig_project
		-D SETUP_FCONFIG_TEST_BUILD_DIR=${CMAKE_CURRENT_BINARY_DIR}/SetupFconfigTest
		-D SETUP_FUNCTIONS_PATH=${PROJECT_SOURCE_DIR}/install/setupFunctions.cmake
		-D FCONFIG_BUILDER_EXECUTABLE=$<TARGET_FILE:fconfig_builder>
		-D EXPECTED_CONFIG_PATH=${CMAKE_CURRENT_SOURCE_DIR}/cmake/expected_usage_test_config.h
		-D EXPECTED_CONFIG_PATHS_ONE_PATH=${CMAKE_CURRENT_SOURCE_DIR}/cmake/expected_config_paths.h
		-D EXPECTED_CONFIG_PATHS_TWO_PATH=${CMAKE_CURRENT_SOURCE_DIR}/cmake/expected_config_paths_two.h
		-D "TEST_GENERATOR=${CMAKE_GENERATOR}"
		-D "TEST_GENERATOR_PLATFORM=${CMAKE_GENERATOR_PLATFORM}"
		-D "TEST_GENERATOR_TOOLSET=${CMAKE_GENERATOR_TOOLSET}"
		-D "TEST_CXX_COMPILER=${CMAKE_CXX_COMPILER}"
		-D TEST_CONFIGURATION=$<CONFIG>
		-P ${CMAKE_CURRENT_SOURCE_DIR}/cmake/RunSetupFconfigTest.cmake
)
set_tests_properties(setup_fconfig_success PROPERTIES REQUIRED_FILES $<TARGET_FILE:fconfig_builder>)

#add_test(
#	NAME fconfig_builder_missing_config_file
#	COMMAND $<TARGET_FILE:fconfig_builder> --name "test" --source_dir "src"
#)
#set_property(TEST fconfig_builder_missing_config_file PROPERTY WILL_FAIL TRUE)
#set_property(TEST fconfig_builder_missing_config_file PROPERTY PASS_REGULAR_EXPRESSION "MISSED_CONFIG_FILE")
