//
// Internal functions: these are not a part of the public API, and they are not exported from the shared library.
//

#pragma once

#include <memory>
#include <string>
#include <unordered_map>
#include <vector>

#include "future-config/common.h"

namespace fc {

// type of a scalar property in the generated configuration classes
struct Scalar_type {
	enum Value {
		STRING, INT, FLOAT, BOOL, PATH
	};

	Scalar_type(Value value) : value(value) {}

	[[nodiscard]] Value operator()() const {
		return value;
	}

	[[nodiscard]] const std::string& cpp_source_string() const {
		return cpp_source_type_string_map.at(value);
	}

private:
	static const std::unordered_map<Value, std::string> cpp_source_type_string_map;

	Value value;
};

std::string join(const std::vector<std::string>& v, const std::string& delimiter);

std::vector<std::unique_ptr<Config_definition>> parse_dependency_config_definitions(
	const std::vector<std::string>& dependency_config_strings
);

} // namespace fc
