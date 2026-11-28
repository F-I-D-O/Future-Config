# Checks that everything declared in the public headers and defined in the sources is exported from the shared library
# (see missing_exports.query for the rules). Input variables:
#   CLANG_QUERY_EXECUTABLE: path to clang-query
#   QUERY_FILE: path to missing_exports.query
#   SOURCE_FILE: source file that includes all the public headers
#   COMPILER_ARGS: list of the compiler arguments (include directories, definitions, language standard)
#   STAMP_FILE: file created if the check passes

execute_process(
	COMMAND "${CLANG_QUERY_EXECUTABLE}" -f "${QUERY_FILE}" "${SOURCE_FILE}" -- ${COMPILER_ARGS}
	RESULT_VARIABLE result
	OUTPUT_VARIABLE output
	ERROR_VARIABLE errors
)

if(NOT result EQUAL 0 OR errors MATCHES "error:")
	message(FATAL_ERROR "The check of the exported symbols failed, the public headers could not be analysed:\n${errors}\n${output}")
endif()

if(output MATCHES "Match #")
	message(FATAL_ERROR
		"The following declarations in the public headers are not exported from the shared library. Add the "
		"FUTURE_CONFIG_EXPORT macro to them (or to their class), define them in the header, or move them to an "
		"internal header:\n${output}"
	)
endif()

file(TOUCH "${STAMP_FILE}")
