//
// Created by david on 2024-04-28.
//
#include <algorithm>
#include <cctype>

#include <filesystem>
#include <fstream>
#include <gtest/gtest.h>
#include <iterator>
#include <sstream>
#include <string>
#include <tuple>
#include <unordered_map>

#include "Builder.h"
#include "common_internal.h"
#include "./common.h"
#include "future-config/Config_object.h"
#include "future-config/format.h"
#include "future-config/loading.h"
#include "future-config/resources.h"

namespace fc {

const auto TEST_DATA_DIR = get_resource_path("test/builder");

std::string remove_empty_lines(const std::string& str) {
	std::string result;
	std::istringstream iss(str);
	std::string line;
	while(std::getline(iss, line)) {
		if(!line.empty() && !std::all_of(line.begin(), line.end(), isspace)) {
			result += line + "\n";
		}
	}
	return result;
}

std::string unify_line_endings(const std::string& str) {
	std::string result = str;

	// replace all "\r\n" with just "\n"
	std::string::size_type pos = 0;
	while((pos = result.find("\r\n", pos)) != std::string::npos) {
		result.replace(pos, 2, "\n");
	}

	return result;
}

std::string cleanup_newlines(const std::string& str) {
	std::string empty_lines_removed = remove_empty_lines(str);
	std::string unified_line_endings = unify_line_endings(empty_lines_removed);
	return unified_line_endings;
}

void compare_generated_config_content(const std::string& expected, const std::string& actual) {
	ASSERT_EQ(cleanup_newlines(expected), cleanup_newlines(actual));
}

void check_generated_config(
	const Config_object& config,
	const fs::path& expected_file,
	std::unordered_map<std::string, std::tuple<std::string, std::string>>& dependency_config_map
) {
	fs::path output_dir = fs::temp_directory_path() / "test_output";
	std::string root_object_name = format::format("{}_config", expected_file.stem().string());
	Builder builder(config, output_dir, root_object_name, dependency_config_map);
	builder.build_config();

	fs::path actual_file = output_dir / format	::format("{}.h", root_object_name);
	ASSERT_TRUE(fs::exists(actual_file));

	std::ifstream expected_file_stream(expected_file);
	std::ifstream actual_file_stream(actual_file);

	std::string expected_content(std::istreambuf_iterator<char>{expected_file_stream}, {});
	std::string actual_content(std::istreambuf_iterator<char>{actual_file_stream}, {});

	compare_generated_config_content(expected_content, actual_content);
}

void check_generated_config(const Config_object& config, const fs::path& expected_file) {
	std::unordered_map<std::string, std::tuple<std::string, std::string>> dependency_config_map;
	check_generated_config(config, expected_file, dependency_config_map);
}

TEST(Builder, test_one_var) {
	Config_object config = parse_yaml("{var: test_var}");
	check_generated_config(config, TEST_DATA_DIR / "one_var.h");
}

TEST(Builder, test_array) {
	Config_object config = parse_yaml("{array: [1, 2, 3]}");
	check_generated_config(config, TEST_DATA_DIR / "array.h");
}

TEST(Builder, test_string_array_in_object) {
	Config_object config = parse_yaml(
		R"({comparison:
					{
						experiment_names: ['IH-constraint4min-capacity1', 'IH-constraint4min', 'vga-constraint4min']
					}
				}
		)"
	);
	check_generated_config(config, TEST_DATA_DIR / "string_array_in_object.h");
}

TEST(Builder, test_path) {
	Config_object config = parse_yaml("{out_dir: ./results}");
	check_generated_config(config, TEST_DATA_DIR / "path.h");
}

TEST(Builder, test_path_array) {
	Config_object config = parse_yaml("{files: [./a.txt, ../b.txt]}");
	check_generated_config(config, TEST_DATA_DIR / "path_array.h");
}

TEST(Builder, test_scalar_and_array_in_one_object) {
	Config_object config = parse_yaml("{name: app, tags: [a, b]}");

	fs::path output_dir = fs::temp_directory_path() / "test_output";
	std::string root_object_name = "mixed_config";
	std::unordered_map<std::string, std::tuple<std::string, std::string>> dependency_config_map;
	Builder builder(config, output_dir, root_object_name, dependency_config_map);
	builder.build_config();

	std::ifstream actual_file_stream(output_dir / "mixed_config.h");
	std::string content(std::istreambuf_iterator<char>{actual_file_stream}, {});

	// The order of the members is not defined, so only the parts of the generated class are checked. The scalar is
	// the only property in the member initializer list, the array is filled in the constructor body.
	const auto contains = [&content](const std::string& part) {
		return content.find(part) != std::string::npos;
	};
	EXPECT_TRUE(contains("\tstd::string name;\n")) << content;
	EXPECT_TRUE(contains("\tstd::vector<std::string> tags;\n")) << content;
	EXPECT_TRUE(contains(
		"explicit Mixed_config(const fc::Config_object& config_object):\n"
		"\t\tname(config_object.get<std::string>(\"name\"))\n"
		"{\n"
		"\t\tfor (const auto& item: config_object.get_array<std::string>(\"tags\")) {\n"
		"\t\t\ttags.emplace_back(item);\n"
		"\t\t}\n"
		"\t};"
	)) << content;
}

TEST(Builder, test_hyphen_in_key) {
	Config_object config = parse_yaml("{test-var: 123}");
	check_generated_config(config, TEST_DATA_DIR / "hyphen_in_key.h");
}

TEST(Builder, test_array_of_objects) {
	Config_object config = parse_yaml(
		R"({array_of_objects:
					[
						{property: "object's 1 property"},
						{property: "object's 2 property"}
					]
				}
		)"
	);
	check_generated_config(config, TEST_DATA_DIR / "array_of_objects.h");
}

TEST(Builder, test_nested_array_of_objects) {
	// the item class is named by the whole path, and the items can contain objects and arrays of objects
	Config_object config = parse_yaml(
		R"({zoo:
					{
						animals:
						[
							{legs: 4, cage: {size: 2.5}, keepers: [{name: Jane}]}
						]
					}
				}
		)"
	);

	fs::path output_dir = fs::temp_directory_path() / "test_output";
	std::string root_object_name = "nested_array_of_objects_config";
	std::unordered_map<std::string, std::tuple<std::string, std::string>> dependency_config_map;
	Builder builder(config, output_dir, root_object_name, dependency_config_map);
	builder.build_config();

	std::ifstream actual_file_stream(output_dir / "nested_array_of_objects_config.h");
	std::string content(std::istreambuf_iterator<char>{actual_file_stream}, {});

	// the order of the members is not defined, so only the parts of the generated classes are checked
	const auto find = [&content](const std::string& part) {
		const auto position = content.find(part);
		EXPECT_NE(position, std::string::npos) << part << "\n" << content;
		return position;
	};
	const auto keepers_item_position = find("struct Zoo_animals_keepers_item {");
	const auto cage_position = find("struct Cage {");
	const auto animals_item_position = find("struct Zoo_animals_item {");
	const auto zoo_position = find("struct Zoo {");
	find("std::vector<Zoo_animals_keepers_item> keepers;");
	find("for (const auto& item: config_object.get_object_array(\"keepers\")) {");
	find("Cage cage;");
	find("std::vector<Zoo_animals_item> animals;");
	find("for (const auto& item: config_object.get_object_array(\"animals\")) {");

	// a class is defined before the classes that use it
	EXPECT_LT(keepers_item_position, animals_item_position);
	EXPECT_LT(cage_position, animals_item_position);
	EXPECT_LT(animals_item_position, zoo_position);
}

TEST(Builder, test_parent_config) {
	Config_object config = parse_yaml(
		R"({parent_config:
					{
						var: test_var
					}
				}
		)"
	);

	std::unordered_map<std::string, std::tuple<std::string, std::string>>
		dependency_config_map{{"parent_config", {"dependency.h", "Parent_config"}}};

	check_generated_config(config, TEST_DATA_DIR / "dependency_test.h", dependency_config_map);
}

TEST(Builder, test_nested_parent_config) {
	Config_object config = parse_yaml(
		R"({libraries:
					{
						parent_config: {var: test_var}
					}
				}
		)"
	);

	// the dependency is bound to the nested object
	std::unordered_map<std::string, std::tuple<std::string, std::string>>
		dependency_config_map{{"libraries.parent_config", {"dependency.h", "Parent_config"}}};

	check_generated_config(config, TEST_DATA_DIR / "dependency_nested_test.h", dependency_config_map);
}

TEST(Builder, test_parent_config_key_outside_bind_path) {
	Config_object config = parse_yaml(
		R"({parent_config:
					{
						var: test_var
					}
				}
		)"
	);

	// the dependency is bound to a different object than the root parent_config, which is therefore a regular object
	std::unordered_map<std::string, std::tuple<std::string, std::string>>
		dependency_config_map{{"libraries.parent_config", {"dependency.h", "Parent_config"}}};

	check_generated_config(config, TEST_DATA_DIR / "dependency_outside_bind_path_test.h", dependency_config_map);
}

TEST(Builder, test_parent_config_from_definitions) {
	// dependency config definition in the format used by the builder tool
	auto config_definitions = parse_dependency_config_definitions({format::format(
		"{},libraries.parent_config,parent-lib/config/parent-lib_config.h",
		get_resource_path("test/binding/dependency.yaml").string()
	)});
	const auto config = load_config_for_builder(config_definitions);

	fs::path output_dir = fs::temp_directory_path() / "test_output";
	std::string root_object_name = "dependency_from_definitions_test_config";
	Builder builder(config, output_dir, root_object_name, config_definitions);
	builder.build_config();

	fs::path actual_file = output_dir / format::format("{}.h", root_object_name);
	ASSERT_TRUE(fs::exists(actual_file));

	// the dependency class name is determined from the name of the dependency config header
	std::ifstream expected_file_stream(TEST_DATA_DIR / "dependency_from_definitions_test.h");
	std::ifstream actual_file_stream(actual_file);

	std::string expected_content(std::istreambuf_iterator<char>{expected_file_stream}, {});
	std::string actual_content(std::istreambuf_iterator<char>{actual_file_stream}, {});

	compare_generated_config_content(expected_content, actual_content);
}

TEST(Builder, test_root_object_name_sanitize) {
	Config_object config = parse_yaml(
		R"({var: test_var})"
	);

	fs::path output_dir = fs::temp_directory_path() / "test_output";
	std::string root_object_name = "test-project-name_config";
	std::unordered_map<std::string, std::tuple<std::string, std::string>> dependency_config_map;
	Builder builder(config, output_dir, root_object_name, dependency_config_map);
	builder.build_config();

	fs::path actual_file = output_dir / format::format("{}.h", root_object_name);
	ASSERT_TRUE(fs::exists(actual_file));

	std::ifstream expected_file_stream(TEST_DATA_DIR / "root_object_name_sanitization.h");
	std::ifstream actual_file_stream(actual_file);

	std::string expected_content(std::istreambuf_iterator<char>{expected_file_stream}, {});
	std::string actual_content(std::istreambuf_iterator<char>{actual_file_stream}, {});

	compare_generated_config_content(expected_content, actual_content);
}

} // namespace fc