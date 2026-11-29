#include <cstddef>
#include <cstdint>
#include <filesystem>
#include <memory>
#include <stdexcept>
#include <string>
#include <variant>
#include <vector>

#include "future-config/Config_object.h"
#include "future-config/common.h"
#include "future-config/format.h"
#include "future-config/loading.h"
#include "Parser.h"
#include "Resolver.h"

namespace fc {

namespace {

std::string get_path_string(const std::string& parent_path, const std::string& key) {
	return parent_path.empty() ? key : parent_path + "." + key;
}

bool is_scalar(const config_property_value& property) {
	return std::holds_alternative<Config_scalar>(property);
}

bool is_array(const config_property_value& property) {
	return std::holds_alternative<std::vector<Config_scalar>>(property);
}

bool is_object(const config_property_value& property) {
	return std::holds_alternative<config_object_property_value>(property);
}

bool is_object_array(const config_property_value& property) {
	return std::holds_alternative<std::vector<Config_object>>(property);
}

std::string get_item_path(const std::string& array_path, std::size_t index) {
	return format::format("{}[{}]", array_path, index);
}

// Checks if the value is a string with a variable. The type of such value is not known until the variable is resolved.
bool has_variable(const Config_scalar& scalar) {
	return std::holds_alternative<std::string>(scalar) && Resolver::contains_variable(std::get<std::string>(scalar));
}

std::string get_kind_name(const config_property_value& property) {
	if(is_object(property)) {
		return "object";
	}
	if(is_object_array(property)) {
		return "array of objects";
	}
	if(is_array(property)) {
		return format::format("array of {}", get_type_name(std::get<std::vector<Config_scalar>>(property).front()));
	}
	return get_type_name(std::get<Config_scalar>(property));
}

[[noreturn]] void throw_type_error(
	const std::string& path,
	const std::string& source_description,
	const std::string& value_description,
	const std::string& expected_type
) {
	throw std::runtime_error(format::format(
		"Property '{}' from {} has a wrong type: the value is {}, but the type of the property is {}.",
		path,
		source_description,
		value_description,
		expected_type
	));
}

/**
 * Converts the scalar value to the type of the reference value.
 * @return the converted value
 */
Config_scalar convert_scalar(
	const Config_scalar& value,
	const Config_scalar& reference,
	const std::string& path,
	const std::string& source_description
) {
	// same type
	if(value.index() == reference.index()) {
		return value;
	}

	// any scalar is accepted as a string, using its text representation
	if(std::holds_alternative<std::string>(reference)) {
		return to_string(value);
	}

	// strings are accepted as paths
	if(std::holds_alternative<std::filesystem::path>(reference) && std::holds_alternative<std::string>(value)) {
		return std::filesystem::path(std::get<std::string>(value));
	}

	// integers are accepted as floating point numbers
	if(std::holds_alternative<double>(reference) && std::holds_alternative<std::int64_t>(value)) {
		return static_cast<double>(std::get<std::int64_t>(value));
	}

	throw_type_error(
		path,
		source_description,
		format::format("'{}' ({})", to_string(value), get_type_name(value)),
		get_type_name(reference)
	);
}

/**
 * Checks that the object has all keys of the reference object, including the keys of the nested objects. It is used
 * for the items of the arrays of objects: unlike other objects, they are not merged with the master config, so nothing
 * provides the values of the missing keys.
 */
void check_all_keys_present(
	const Config_object& item,
	const Config_object& reference_item,
	const std::string& item_path,
	const std::string& source_description
) {
	for(const auto& [key, reference_property]: reference_item) {
		if(!item.contains(key)) {
			throw std::runtime_error(format::format(
				"The item '{}' from {} has no '{}' key. The items of an array of objects have to contain all keys "
				"of the items in the master config.",
				item_path,
				source_description,
				key
			));
		}

		// the nested arrays of objects are checked when their items are converted
		const auto& property = item[key];
		if(is_object(reference_property) && is_object(property)) {
			check_all_keys_present(
				*std::get<config_object_property_value>(property),
				*std::get<config_object_property_value>(reference_property),
				get_path_string(item_path, key),
				source_description
			);
		}
	}
}

void convert_types(
	Config_object& config,
	const Config_object& type_reference,
	const std::string& source_description,
	const std::string& parent_path
) {
	for(auto& [key, property]: config) {
		// properties that are not in the reference keep their types
		if(!type_reference.contains(key)) {
			continue;
		}
		const auto& reference_property = type_reference[key];
		const auto path = get_path_string(parent_path, key);

		if(is_object(reference_property)) {
			if(!is_object(property)) {
				throw_type_error(path, source_description, get_kind_name(property), "object");
			}
			convert_types(
				*std::get<config_object_property_value>(property),
				*std::get<config_object_property_value>(reference_property),
				source_description,
				path
			);
		}
		else if(is_object_array(reference_property)) {
			if(!is_object_array(property)) {
				throw_type_error(path, source_description, get_kind_name(property), get_kind_name(reference_property));
			}

			// the first item of the array in the master config determines the keys and the types of all items
			const auto& reference_item = std::get<std::vector<Config_object>>(reference_property).front();
			auto& items = std::get<std::vector<Config_object>>(property);
			for(std::size_t i = 0; i < items.size(); ++i) {
				const auto item_path = get_item_path(path, i);
				check_all_keys_present(items[i], reference_item, item_path, source_description);
				convert_types(items[i], reference_item, source_description, item_path);
			}
		}
		else if(is_array(reference_property)) {
			if(!is_array(property)) {
				throw_type_error(path, source_description, get_kind_name(property), get_kind_name(reference_property));
			}
			const auto& reference_item = std::get<std::vector<Config_scalar>>(reference_property).front();
			for(auto& item: std::get<std::vector<Config_scalar>>(property)) {
				// the items with variables are converted after the variables are resolved
				if(has_variable(item)) {
					continue;
				}
				item = convert_scalar(item, reference_item, path, source_description);
			}
		}
		else {
			if(!is_scalar(property)) {
				throw_type_error(path, source_description, get_kind_name(property), get_kind_name(reference_property));
			}
			auto& scalar = std::get<Config_scalar>(property);

			// the values with variables are converted after the variables are resolved
			if(has_variable(scalar)) {
				continue;
			}
			scalar = convert_scalar(scalar, std::get<Config_scalar>(reference_property), path, source_description);
		}
	}
}

[[noreturn]] void throw_different_item_types(
	const std::string& path,
	const std::string& source_description,
	const Config_scalar& first_item,
	const Config_scalar& other_item
) {
	throw std::runtime_error(format::format(
		"Property '{}' from {} is an array with items of different types ({} and {}). All items of an "
		"array must have the same type.",
		path,
		source_description,
		get_type_name(first_item),
		get_type_name(other_item)
	));
}

// Type of the items of an array of scalars: the first item without a variable, or nullptr if all items have variables
const Config_scalar* get_typed_item(const std::vector<Config_scalar>& items) {
	for(const auto& item: items) {
		if(!has_variable(item)) {
			return &item;
		}
	}
	return nullptr;
}

/**
 * Checks that the item of an array of objects has the same keys and types as the first item of the array. The values
 * with variables are skipped, their types are not known until the variables are resolved.
 */
void check_same_structure(
	const Config_object& first_item,
	const Config_object& item,
	const std::string& item_path,
	const std::string& source_description
) {
	for(const auto& [key, property]: item) {
		if(!first_item.contains(key)) {
			throw std::runtime_error(format::format(
				"The item '{}' from {} has a '{}' key that is not present in the first item of the array. All items "
				"of an array of objects must have the same keys.",
				item_path,
				source_description,
				key
			));
		}
	}
	for(const auto& [key, first_property]: first_item) {
		const auto path = get_path_string(item_path, key);
		if(!item.contains(key)) {
			throw std::runtime_error(format::format(
				"The item '{}' from {} has no '{}' key, which is present in the first item of the array. All items "
				"of an array of objects must have the same keys.",
				item_path,
				source_description,
				key
			));
		}
		const auto& property = item[key];
		if(property.index() != first_property.index()) {
			throw_type_error(path, source_description, get_kind_name(property), get_kind_name(first_property));
		}

		if(is_object(property)) {
			check_same_structure(
				*std::get<config_object_property_value>(first_property),
				*std::get<config_object_property_value>(property),
				path,
				source_description
			);
		}
		else if(is_object_array(property)) {
			// the items of each of the nested arrays are compared with their first item separately
			check_same_structure(
				std::get<std::vector<Config_object>>(first_property).front(),
				std::get<std::vector<Config_object>>(property).front(),
				get_item_path(path, 0),
				source_description
			);
		}
		else if(is_array(property)) {
			const auto* first_typed_item = get_typed_item(std::get<std::vector<Config_scalar>>(first_property));
			const auto* typed_item = get_typed_item(std::get<std::vector<Config_scalar>>(property));
			if(first_typed_item != nullptr && typed_item != nullptr && first_typed_item->index() != typed_item->index()) {
				throw_type_error(path, source_description, get_kind_name(property), get_kind_name(first_property));
			}
		}
		else {
			const auto& first_scalar = std::get<Config_scalar>(first_property);
			const auto& scalar = std::get<Config_scalar>(property);
			if(!has_variable(first_scalar) && !has_variable(scalar) && first_scalar.index() != scalar.index()) {
				throw_type_error(path, source_description, get_kind_name(property), get_kind_name(first_property));
			}
		}
	}
}

void check_same_structure_of_items(
	const std::vector<Config_object>& items,
	const std::string& path,
	const std::string& source_description
) {
	for(std::size_t i = 1; i < items.size(); ++i) {
		check_same_structure(items.front(), items[i], get_item_path(path, i), source_description);
	}
}

void check_master_types(const Config_object& config, const std::string& source_description, const std::string& parent_path) {
	for(const auto& [key, property]: config) {
		const auto path = get_path_string(parent_path, key);
		if(is_object(property)) {
			check_master_types(*std::get<config_object_property_value>(property), source_description, path);
		}
		else if(is_object_array(property)) {
			const auto& items = std::get<std::vector<Config_object>>(property);
			for(std::size_t i = 0; i < items.size(); ++i) {
				check_master_types(items[i], source_description, get_item_path(path, i));
			}
			check_same_structure_of_items(items, path, source_description);
		}
		else if(is_array(property)) {
			// the types of the items with variables are not known yet, they are checked when the variables are resolved
			const Config_scalar* first_item = nullptr;
			for(const auto& item: std::get<std::vector<Config_scalar>>(property)) {
				if(has_variable(item)) {
					continue;
				}
				if(first_item == nullptr) {
					first_item = &item;
				}
				else if(item.index() != first_item->index()) {
					throw_different_item_types(path, source_description, *first_item, item);
				}
			}
		}
	}
}

const std::string variable_start = "${";

bool is_text_with_variable(const Config_scalar& scalar) {
	const bool is_text = std::holds_alternative<std::string>(scalar)
		|| std::holds_alternative<std::filesystem::path>(scalar);
	return is_text && Resolver::contains_variable(to_string(scalar));
}

// String or path value with a variable. The pointers point to the processed config and to the type reference, the
// structure of which is not changed by the variable processing.
struct Value_with_variable {
	Config_scalar* scalar;

	// value that determines the type of the value, or nullptr if the type is determined from the resolved value
	const Config_scalar* reference;

	// path to the value from the root object, for the error messages
	std::string path;

	// true if the value starts with a variable
	bool starts_with_variable;
};

// Array with the types of all items determined from the resolved values
struct Array_with_variables {
	const std::vector<Config_scalar>* items;
	std::string path;
};

// Array of objects with the keys and types of the items not determined by a type reference
struct Object_array {
	const std::vector<Config_object>* items;
	std::string path;
};

struct Values_with_variables {
	std::vector<Value_with_variable> values;
	std::vector<Array_with_variables> arrays;
	std::vector<Object_array> object_arrays;
};

void add_value_with_variable(
	Config_scalar& scalar,
	const Config_scalar* reference,
	const std::string& path,
	Values_with_variables& values
) {
	if(is_text_with_variable(scalar)) {
		values.values.push_back({&scalar, reference, path, to_string(scalar).starts_with(variable_start)});
	}
}

/**
 * Finds all string and path values with variables.
 * @param config searched config
 * @param type_reference object of the type reference that corresponds to the searched config, or nullptr
 */
void find_values_with_variables(
	Config_object& config,
	const Config_object* type_reference,
	const std::string& parent_path,
	Values_with_variables& values
) {
	for(auto& [key, property]: config) {
		const auto path = get_path_string(parent_path, key);
		const config_property_value* reference_property
			= type_reference != nullptr && type_reference->contains(key) ? &(*type_reference)[key] : nullptr;

		if(is_object(property)) {
			const Config_object* reference_object = reference_property != nullptr && is_object(*reference_property)
				? std::get<config_object_property_value>(*reference_property).get()
				: nullptr;
			find_values_with_variables(*std::get<config_object_property_value>(property), reference_object, path, values);
		}
		else if(is_object_array(property)) {
			auto& items = std::get<std::vector<Config_object>>(property);

			// the types of the values in the items are determined by the first item of the array in the type reference
			const Config_object* reference_item = nullptr;
			if(reference_property != nullptr && is_object_array(*reference_property)) {
				reference_item = &std::get<std::vector<Config_object>>(*reference_property).front();
			}
			else {
				values.object_arrays.push_back({&items, path});
			}
			for(std::size_t i = 0; i < items.size(); ++i) {
				find_values_with_variables(items[i], reference_item, get_item_path(path, i), values);
			}
		}
		else if(is_array(property)) {
			auto& items = std::get<std::vector<Config_scalar>>(property);

			// The type of the items is determined by the type reference. For an unknown property, it is determined
			// by the items without variables.
			const Config_scalar* reference_item = nullptr;
			if(reference_property != nullptr && is_array(*reference_property)) {
				reference_item = &std::get<std::vector<Config_scalar>>(*reference_property).front();
			}
			else {
				for(const auto& item: items) {
					if(!is_text_with_variable(item)) {
						reference_item = &item;
						break;
					}
				}
			}
			if(reference_item == nullptr) {
				values.arrays.push_back({&items, path});
			}

			for(std::size_t i = 0; i < items.size(); ++i) {
				add_value_with_variable(items[i], reference_item, get_item_path(path, i), values);
			}
		}
		else {
			const Config_scalar* reference_scalar = reference_property != nullptr && is_scalar(*reference_property)
				? &std::get<Config_scalar>(*reference_property)
				: nullptr;
			add_value_with_variable(std::get<Config_scalar>(property), reference_scalar, path, values);
		}
	}
}

// Checks if the path should be made absolute: it is not absolute, it is not relative to the home directory, and
// it does not start with a variable (then, the variable determines if the path is absolute)
bool is_relative_path(const std::filesystem::path& path) {
	const auto text = path.string();
	return !Parser::is_absolute_path(text) && !Parser::is_home_path(text) && !text.starts_with(variable_start);
}

void make_path_absolute(Config_scalar& scalar, const std::filesystem::path& base_directory) {
	if(!std::holds_alternative<std::filesystem::path>(scalar)) {
		return;
	}
	auto& path = std::get<std::filesystem::path>(scalar);
	if(is_relative_path(path)) {
		path = (base_directory / path).lexically_normal();
	}
}

} // namespace


std::string get_source_description(const Config_definition_base& config_definition) {
	if(config_definition.type == Config_type::COMMAND_LINE) {
		return "command line arguments";
	}
	return format::format(
		"config file {}",
		dynamic_cast<const Config_definition&>(config_definition).yaml_file_path.string()
	);
}

void check_master_types(const Config_object& config, const std::string& source_description) {
	check_master_types(config, source_description, "");
}

Config_object get_type_reference(const Config_object& master_config) {
	Config_object type_reference = master_config;
	process_variables(type_reference, nullptr);
	return type_reference;
}

void convert_types(Config_object& config, const Config_object& type_reference, const std::string& source_description) {
	convert_types(config, type_reference, source_description, "");
}

void make_paths_absolute(Config_object& config, const std::filesystem::path& base_directory) {
	for(auto& [key, property]: config) {
		if(is_object(property)) {
			make_paths_absolute(*std::get<config_object_property_value>(property), base_directory);
		}
		else if(is_object_array(property)) {
			for(auto& item: std::get<std::vector<Config_object>>(property)) {
				make_paths_absolute(item, base_directory);
			}
		}
		else if(is_array(property)) {
			for(auto& item: std::get<std::vector<Config_scalar>>(property)) {
				make_path_absolute(item, base_directory);
			}
		}
		else {
			make_path_absolute(std::get<Config_scalar>(property), base_directory);
		}
	}
}

std::filesystem::path get_base_directory(const Config_definition_base& config_definition) {
	if(config_definition.type == Config_type::COMMAND_LINE) {
		return std::filesystem::current_path();
	}
	const auto& file_path = dynamic_cast<const Config_definition&>(config_definition).yaml_file_path;
	return std::filesystem::canonical(file_path).parent_path();
}

void process_variables(Config_object& config, const Config_object* type_reference) {
	Values_with_variables values;
	find_values_with_variables(config, type_reference, "", values);

	Resolver(config).resolve();

	const std::string source_description = "the variable substitution";

	for(const auto& value: values.values) {
		auto& scalar = *value.scalar;

		// the strings with resolved variables can be values of other types, their types have to be determined
		if(std::holds_alternative<std::string>(scalar)) {
			const auto text = std::get<std::string>(scalar);
			if(value.reference == nullptr) {
				// unknown property: the type is determined from the resolved value
				scalar = Parser().parse_scalar(text);
			}
			else if(!std::holds_alternative<std::string>(*value.reference)) {
				scalar = convert_scalar(Parser().parse_scalar(text), *value.reference, value.path, source_description);
			}
		}

		// A path that started with a variable was not made absolute when its source was loaded. If the variable did not
		// provide an absolute path, it is too late now, as the directory of the source is not known anymore.
		if(
			value.starts_with_variable
			&& std::holds_alternative<std::filesystem::path>(scalar)
			&& is_relative_path(std::get<std::filesystem::path>(scalar))
		) {
			throw std::runtime_error(format::format(
				"Property '{}' is a relative path after the variable substitution: '{}'. A path that starts with "
				"a variable has to be absolute after the substitution. Use a variable with an absolute path, or start "
				"the path with './'.",
				value.path,
				to_string(scalar)
			));
		}
	}

	// the arrays with the types of all items determined from the resolved values
	for(const auto& array: values.arrays) {
		for(const auto& item: *array.items) {
			if(item.index() != array.items->front().index()) {
				throw_different_item_types(array.path, source_description, array.items->front(), item);
			}
		}
	}

	// the items of the arrays of objects that are not checked against a type reference have to match each other
	for(const auto& object_array: values.object_arrays) {
		check_same_structure_of_items(*object_array.items, object_array.path, source_description);
	}
}

} // namespace fc
