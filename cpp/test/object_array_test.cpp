#include "gtest/gtest.h"

#include <cstddef>
#include <filesystem>
#include <fstream>
#include <memory>
#include <stdexcept>
#include <string>
#include <vector>

#include "Merger.h"
#include "future-config/Config_object.h"
#include "future-config/common.h"
#include "future-config/loading.h"
#include "./common.h"

namespace fc {

namespace {

namespace fs = std::filesystem;

const Config_object& get_item(const Config_object& config, const std::string& key, std::size_t index) {
	return config.get_object_array(key).at(index);
}

// message of the exception thrown by the function, or an empty string if nothing is thrown
template<typename F>
std::string get_error(F function) {
	try {
		function();
	} catch(const std::runtime_error& e) {
		return e.what();
	}
	return "";
}

void expect_contains(const std::string& message, const std::string& part) {
	EXPECT_NE(message.find(part), std::string::npos) << "'" << part << "' not found in: " << message;
}

} // namespace


// parsing and access

TEST(Object_array, parse) {
	const auto config = parse_yaml(
		"animals:\n"
		"  - animal: bear\n"
		"    legs: 4\n"
		"  - animal: chicken\n"
		"    legs: 2\n"
	);

	const auto& animals = config.get_object_array("animals");
	ASSERT_EQ(animals.size(), 2);
	EXPECT_EQ(animals[0].get<std::string>("animal"), "bear");
	EXPECT_EQ(animals[0].get<int>("legs"), 4);
	EXPECT_EQ(animals[1].get<std::string>("animal"), "chicken");
	EXPECT_EQ(animals[1].get<int>("legs"), 2);
}

TEST(Object_array, parse_nested) {
	const auto config = parse_yaml(
		"{zoo: {animals: [{legs: 4, cage: {size: 2.5}, tags: [a, b], keepers: [{name: Jane}, {name: Joe}]}]}}"
	);

	const auto& animal = get_item(config.get<Config_object&>("zoo"), "animals", 0);
	EXPECT_EQ(animal.get<Config_object&>("cage").get<double>("size"), 2.5);
	EXPECT_EQ(animal.get_array<std::string>("tags"), (std::vector<std::string>{"a", "b"}));
	EXPECT_EQ(get_item(animal, "keepers", 1).get<std::string>("name"), "Joe");
}

TEST(Object_array, parse_error_contains_item_path) {
	expect_contains(get_error([] { parse_yaml("{items: [{a: 1}, {a: ~}]}"); }), "items[1].a");
	expect_contains(get_error([] { parse_yaml("{items: [{a: 1}, 2]}"); }), "items[1]");
}

TEST(Object_array, access_with_wrong_kind_throws) {
	const auto config = parse_yaml("{items: [{a: 1}], numbers: [1, 2], scalar: 1, object: {a: 1}}");

	EXPECT_THROW(static_cast<void>(config.get_object_array("numbers")), std::runtime_error);
	EXPECT_THROW(static_cast<void>(config.get_object_array("scalar")), std::runtime_error);
	EXPECT_THROW(static_cast<void>(config.get_object_array("object")), std::runtime_error);
	EXPECT_THROW(static_cast<void>(config.get_array<int>("items")), std::runtime_error);
	EXPECT_THROW(static_cast<void>(config.get<int>("items")), std::runtime_error);
	EXPECT_THROW(static_cast<void>(config.get<Config_object&>("items")), std::runtime_error);
}

TEST(Object_array, copy_is_independent) {
	const auto config = parse_yaml("{items: [{a: 1}]}");
	auto copy = config;
	std::get<std::vector<Config_object>>(copy["items"])[0].emplace("a", Config_scalar(std::string("changed")));

	EXPECT_EQ(get_item(config, "items", 0).get<int>("a"), 1);
	EXPECT_EQ(get_item(copy, "items", 0).get<std::string>("a"), "changed");
}


// master config: all items have the same keys and types

TEST(Object_array, master_items_with_same_structure) {
	const auto config = parse_yaml(
		"{name: x, items: ["
		"{a: 1, b: text, o: {p: ./x}, s: [1, 2], n: [{q: 1}]}, "
		"{a: 2, b: \"${name}\", o: {p: /y}, s: [3], n: [{q: 2}, {q: 3}]}"
		"]}"
	);
	EXPECT_NO_THROW(check_master_types(config, "test"));
}

TEST(Object_array, master_items_with_different_structure_throw) {
	const std::vector<std::string> wrong_configs{
		// missing and additional keys
		"{items: [{a: 1, b: 2}, {a: 1}]}",
		"{items: [{a: 1}, {a: 1, b: 2}]}",
		// different types
		"{items: [{a: 1}, {a: text}]}",
		"{items: [{a: 1}, {a: 1.5}]}",
		"{items: [{a: 1}, {a: [1]}]}",
		"{items: [{a: 1}, {a: {b: 1}}]}",
		"{items: [{a: [1]}, {a: [text]}]}",
		// nested objects and arrays of objects
		"{items: [{o: {p: 1}}, {o: {p: text}}]}",
		"{items: [{o: {p: 1}}, {o: {r: 1}}]}",
		"{items: [{n: [{q: 1}]}, {n: [{q: text}]}]}",
		"{items: [{n: [{q: 1}, {q: text}]}]}",
		// array of objects in an object
		"{object: {items: [{a: 1}, {a: text}]}}"
	};
	for(const auto& yaml: wrong_configs) {
		const auto config = parse_yaml(yaml);
		EXPECT_THROW(check_master_types(config, "test"), std::runtime_error) << yaml;
	}
}

TEST(Object_array, master_error_contains_item_path) {
	const auto config = parse_yaml("{items: [{o: {p: 1}}, {o: {p: 1}}, {o: {p: text}}]}");
	const auto message = get_error([&config] { check_master_types(config, "test source"); });

	expect_contains(message, "items[2].o.p");
	expect_contains(message, "test source");
}

TEST(Object_array, master_items_are_checked_after_variable_substitution) {
	// the type of a value with a variable is known only after the variable is resolved
	Config_object config = parse_yaml("{name: x, port: 1, items: [{a: \"${port}\"}, {a: \"${name}\"}]}");
	EXPECT_NO_THROW(check_master_types(config, "test"));
	EXPECT_THROW(process_variables(config, nullptr), std::runtime_error);

	Config_object correct_config = parse_yaml("{port: 1, items: [{a: \"${port}\"}, {a: 2}]}");
	process_variables(correct_config, nullptr);
	EXPECT_EQ(get_item(correct_config, "items", 0).get<int>("a"), 1);
}


// other sources: the items are converted to the types of the first item in the master config

TEST(Object_array, convert_items) {
	const auto type_reference = parse_yaml(
		"{items: [{name: a, ratio: 1.5, dir: /opt, o: {p: text}, n: [{q: 1.5}]}]}"
	);
	auto config = parse_yaml(
		"{items: ["
		"{name: 1, ratio: 2, dir: data, o: {p: true}, n: [{q: 1}, {q: 2}]}, "
		"{name: b, ratio: 0.5, dir: /x, o: {p: y}, n: [{q: 3}], extra: 5}"
		"]}"
	);
	convert_types(config, type_reference, "test");

	const auto& first = get_item(config, "items", 0);
	EXPECT_EQ(first.get<std::string>("name"), "1");
	EXPECT_EQ(get_type_name(std::get<Config_scalar>(first["ratio"])), "float");
	EXPECT_EQ(first.get<fs::path>("dir"), fs::path("data"));
	EXPECT_EQ(first.get<Config_object&>("o").get<std::string>("p"), "true");
	EXPECT_EQ(get_type_name(std::get<Config_scalar>(get_item(first, "n", 1)["q"])), "float");

	// the keys that are not in the master config keep their types
	EXPECT_EQ(get_item(config, "items", 1).get<int>("extra"), 5);
}

TEST(Object_array, convert_item_with_missing_key_throws) {
	const auto type_reference = parse_yaml("{items: [{name: a, o: {p: 1, r: 2}, n: [{q: 1, s: 2}]}]}");

	auto missing_key = parse_yaml("{items: [{name: a, o: {p: 1, r: 2}, n: [{q: 1, s: 2}]}, {o: {p: 1, r: 2}, n: [{q: 1, s: 2}]}]}");
	auto message = get_error([&] { convert_types(missing_key, type_reference, "test source"); });
	expect_contains(message, "'items[1]'");
	expect_contains(message, "'name'");
	expect_contains(message, "test source");

	// keys of the nested objects
	auto missing_nested_key = parse_yaml("{items: [{name: a, o: {p: 1}, n: [{q: 1, s: 2}]}]}");
	message = get_error([&] { convert_types(missing_nested_key, type_reference, "test"); });
	expect_contains(message, "'items[0].o'");
	expect_contains(message, "'r'");

	// keys of the items of the nested arrays of objects
	auto missing_nested_item_key = parse_yaml("{items: [{name: a, o: {p: 1, r: 2}, n: [{q: 1, s: 2}, {q: 1}]}]}");
	message = get_error([&] { convert_types(missing_nested_item_key, type_reference, "test"); });
	expect_contains(message, "'items[0].n[1]'");
	expect_contains(message, "'s'");
}

TEST(Object_array, convert_wrong_kind_throws) {
	const auto type_reference = parse_yaml("{items: [{a: 1}], numbers: [1], object: {a: 1}, scalar: 1}");

	for(const std::string yaml: {
		"{items: 1}", "{items: [1, 2]}", "{items: {a: 1}}", "{items: [{a: text}]}",
		"{numbers: [{a: 1}]}", "{object: [{a: 1}]}", "{scalar: [{a: 1}]}"
	}) {
		auto config = parse_yaml(yaml);
		EXPECT_THROW(convert_types(config, type_reference, "test"), std::runtime_error) << yaml;
	}
}


// merging

TEST(Object_array, later_array_replaces_the_whole_array) {
	auto base = parse_yaml("{items: [{a: 1}, {a: 2}, {a: 3}], other: 1}");
	auto overriding = parse_yaml("{items: [{a: 9}]}");

	const auto merged = Merger().merge(base, overriding);

	compare_config_objects(parse_yaml("{items: [{a: 9}], other: 1}"), merged);
}


// whole loading

class Object_array_loading: public ::testing::Test {
protected:
	fs::path directory;

	void SetUp() override {
		directory = fs::temp_directory_path() / "fconfig_object_array_test";
		fs::remove_all(directory);
		fs::create_directories(directory);
	}

	void TearDown() override {
		fs::remove_all(directory);
	}

	[[nodiscard]] fs::path write_config(const std::string& file_name, const std::string& content) const {
		const auto path = directory / file_name;
		fs::create_directories(path.parent_path());
		std::ofstream(path) << content;
		return path;
	}

	// loads the master config, the local config (if not empty), and the command line arguments (if not empty)
	[[nodiscard]] Config_object load(
		const std::string& master_yaml,
		const std::string& local_yaml,
		const std::vector<const char*>& arguments = {}
	) const {
		Config_definitions config_definitions;
		config_definitions.add(std::make_unique<Config_definition>(write_config("master.yaml", master_yaml)));
		if(!local_yaml.empty()) {
			config_definitions.add(std::make_unique<Config_definition>(
				Config_type::LOCAL,
				write_config("local/local.yaml", local_yaml)
			));
		}
		std::vector<const char*> argv{"program_name"};
		argv.insert(argv.end(), arguments.begin(), arguments.end());
		if(!arguments.empty()) {
			config_definitions.add(std::make_unique<Command_line_config_definition>(
				static_cast<int>(argv.size()),
				argv.data()
			));
		}
		return load_config(config_definitions.config_definitions);
	}
};

const std::string zoo_master_yaml =
	"name: zoo\n"
	"base_legs: 4\n"
	"animals:\n"
	"  - animal: bear\n"
	"    legs: \"${base_legs}\"\n"
	"    label: ${name}-bear\n"
	"    photo: ./bear.png\n"
	"  - animal: chicken\n"
	"    legs: 2\n"
	"    label: ${name}-chicken\n"
	"    photo: ./chicken.png\n";

TEST_F(Object_array_loading, master_only) {
	const auto config = load(zoo_master_yaml, "");

	const auto& animals = config.get_object_array("animals");
	ASSERT_EQ(animals.size(), 2);

	// the variables in the items are resolved, and the type is determined from the resolved value
	EXPECT_EQ(animals[0].get<int>("legs"), 4);
	EXPECT_EQ(animals[0].get<std::string>("label"), "zoo-bear");
	EXPECT_EQ(animals[1].get<std::string>("label"), "zoo-chicken");

	// the relative paths in the items are made absolute
	EXPECT_EQ(animals[0].get<fs::path>("photo"), fs::canonical(directory) / "bear.png");
}

TEST_F(Object_array_loading, local_array_replaces_master_array) {
	const auto config = load(
		zoo_master_yaml,
		"name: local_zoo\n"
		"animals:\n"
		"  - animal: 8\n"
		"    legs: \"${base_legs}\"\n"
		"    label: ${name}-spider\n"
		"    photo: spider.png\n"
	);

	const auto& animals = config.get_object_array("animals");
	ASSERT_EQ(animals.size(), 1);

	// the values are converted to the types of the first item in the master config
	EXPECT_EQ(animals[0].get<std::string>("animal"), "8");
	EXPECT_EQ(animals[0].get<int>("legs"), 4);
	EXPECT_EQ(animals[0].get<std::string>("label"), "local_zoo-spider");
	EXPECT_EQ(animals[0].get<fs::path>("photo"), fs::canonical(directory) / "local" / "spider.png");
}

TEST_F(Object_array_loading, local_item_with_missing_key_throws) {
	const auto message = get_error([this] {
		static_cast<void>(load(zoo_master_yaml, "animals:\n  - animal: spider\n    legs: 8\n    label: x\n"));
	});

	expect_contains(message, "'animals[0]'");
	expect_contains(message, "'photo'");
	expect_contains(message, "local.yaml");
}

TEST_F(Object_array_loading, local_item_with_wrong_type_throws) {
	const std::string item_end = "    label: x\n    photo: ./x.png\n";

	auto message = get_error([&] {
		static_cast<void>(load(zoo_master_yaml, "animals:\n  - animal: spider\n    legs: many\n" + item_end));
	});
	expect_contains(message, "'animals[0].legs'");

	// the value with a variable is converted after the variable is resolved
	message = get_error([&] {
		static_cast<void>(load(zoo_master_yaml, "animals:\n  - animal: spider\n    legs: \"${name}\"\n" + item_end));
	});
	expect_contains(message, "'animals[0].legs'");

	EXPECT_NE(get_error([&] { static_cast<void>(load(zoo_master_yaml, "animals: [1, 2]\n")); }), "");
	EXPECT_NE(get_error([&] { static_cast<void>(load(zoo_master_yaml, "animals: text\n")); }), "");
}

TEST_F(Object_array_loading, keys_in_items_are_not_command_line_arguments) {
	const std::string master_yaml = "legs: 1\nanimals:\n  - animal: bear\n    legs: 4\n";

	// the key in the items does not make the key in the root object ambiguous
	const auto config = load(master_yaml, "", {"--legs", "5"});
	EXPECT_EQ(config.get<int>("legs"), 5);
	EXPECT_EQ(get_item(config, "animals", 0).get<int>("legs"), 4);

	// the keys that are only in the items are unknown arguments
	EXPECT_THROW(static_cast<void>(load(master_yaml, "", {"--animal", "wolf"})), std::runtime_error);

	// an array of objects cannot be set from the command line
	EXPECT_THROW(static_cast<void>(load(master_yaml, "", {"--animals", "wolf"})), std::runtime_error);
}

TEST_F(Object_array_loading, dependency_variables_in_items_follow_bind_path) {
	Config_definitions config_definitions;
	config_definitions.add(std::make_unique<Config_definition>(
		Config_type::DEPENDENCY,
		write_config("dependency.yaml", "name: lib\nitems:\n  - label: ${name}-1\n    tags: [\"${name}\", fixed]\n"),
		"libraries.dep"
	));
	config_definitions.add(std::make_unique<Config_definition>(
		write_config("master.yaml", "name: app\nlibraries:\n  dep:\n    name: client\n")
	));

	const auto config = load_config(config_definitions.config_definitions);

	const auto& dependency = config.get<Config_object&>("libraries").get<Config_object&>("dep");
	const auto& item = get_item(dependency, "items", 0);
	EXPECT_EQ(item.get<std::string>("label"), "client-1");
	EXPECT_EQ(item.get_array<std::string>("tags"), (std::vector<std::string>{"client", "fixed"}));
}

TEST_F(Object_array_loading, builder_config) {
	std::vector<std::unique_ptr<Config_definition>> config_definitions;
	config_definitions.emplace_back(std::make_unique<Config_definition>(write_config("master.yaml", zoo_master_yaml)));

	const auto config = load_config_for_builder(config_definitions);

	const auto& animals = config.get_object_array("animals");
	ASSERT_EQ(animals.size(), 2);
	EXPECT_EQ(animals[0].get<int>("legs"), 4);
	EXPECT_EQ(animals[0].get<std::string>("label"), "zoo-bear");
}

TEST_F(Object_array_loading, master_items_with_different_structure_throw) {
	EXPECT_THROW(
		static_cast<void>(load("animals:\n  - animal: bear\n    legs: 4\n  - animal: snake\n", "")),
		std::runtime_error
	);
	EXPECT_THROW(
		static_cast<void>(load("n: x\np: 1\nitems:\n  - a: \"${p}\"\n  - a: \"${n}\"\n", "")),
		std::runtime_error
	);
}

} // namespace fc
