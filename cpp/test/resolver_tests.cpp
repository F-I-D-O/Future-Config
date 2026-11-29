//
// Created by Fido on 2024-05-05.
//

#include <gtest/gtest.h>
#include <stdexcept>
#include <string>
#include <vector>

#include "Resolver.h"
#include "./common.h"
#include "future-config/Config_object.h"

namespace fc {

TEST(Resolver, test_single_variable) {
	Config_object config = parse_yaml(
		R"({
			var: value,
			var_2: "${var}_2"
		})"
	);
	Resolver resolver(config);
	resolver.resolve();
	EXPECT_EQ(config.get<std::string>("var_2"), "value_2");
}

TEST(Resolver, test_multiple_variables) {
	Config_object config = parse_yaml(
		R"({
			string: String,
			string2: "${string} composed",
			string4: "${string}${string3}",
			string3: "composed ${string}",
			string5: "${string} ${string}",
			string6: "another ${string} composed"
		})"
	);
	Resolver resolver(config);
	resolver.resolve();

	ASSERT_EQ("String", config.get<std::string>("string"));
	ASSERT_EQ("String composed", config.get<std::string>("string2"));
	ASSERT_EQ("composed String", config.get<std::string>("string3"));
	ASSERT_EQ("Stringcomposed String", config.get<std::string>("string4"));
	ASSERT_EQ("String String", config.get<std::string>("string5"));
	ASSERT_EQ("another String composed", config.get<std::string>("string6"));
}

TEST(Resolver, test_variables_in_array_items) {
	Config_object config = parse_yaml(
		R"({
			var: value,
			array: [a, "${var}", "${var}_${object.inner_var}"],
			object: {inner_var: inner, inner_array: ["${var_2}", b]},
			var_2: "${var}_2"
		})"
	);
	Resolver resolver(config);
	resolver.resolve();
	EXPECT_EQ(config.get<std::string>("var_2"), "value_2");
	EXPECT_EQ(config.get_array<std::string>("array"), (std::vector<std::string>{"a", "value", "value_inner"}));
	EXPECT_EQ(
		config.get<Config_object&>("object").get_array<std::string>("inner_array"),
		(std::vector<std::string>{"value_2", "b"})
	);
}

TEST(Resolver, test_unresolvable_variable_in_array_item) {
	Config_object config = parse_yaml(R"({first: "${array_user}", array: [a, "${first}"], array_user: "${first}"})");
	Resolver resolver(config);
	EXPECT_THROW(resolver.resolve(), std::runtime_error);
}

TEST(Resolver, test_variable_referring_to_object_or_array_throws) {
	for(const std::string variable: {"object", "array", "items", "items.a", "array.a", "var.a"}) {
		Config_object config = parse_yaml(
			"{var: value, object: {a: 1}, array: [1, 2], items: [{a: 1}], user: \"${" + variable + "}\"}"
		);
		Resolver resolver(config);
		EXPECT_THROW(resolver.resolve(), std::runtime_error) << variable;
	}
}

} // namespace fc
