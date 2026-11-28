//
// Created by Fido on 2024-05-05.
//

#include <algorithm>
#include <filesystem>
#include <iterator>
#include <ranges>
#include <regex>
#include <stdexcept>
#include <string>
#include "future-config/Config_object.h"
#include <tuple>
#include <variant>
#include "spdlog/spdlog.h"

#include "future-config/format.h"
#include "Resolver.h"

    
    
namespace fc {    

    

namespace {

bool is_text(const Config_scalar& scalar) {
	return std::holds_alternative<std::string>(scalar) || std::holds_alternative<std::filesystem::path>(scalar);
}

} // namespace

bool Resolver::contains_variable(const std::string& text) {
	static const std::regex regex(R"regex(\$\{([^\}]+)\})regex");
	return std::regex_search(text, regex);
}

void Resolver::resolve() {
	add_all_variables_to_queue(config_object);
	process_queue();
}

void Resolver::add_all_variables_to_queue(Config_object& config_object) {
	for(auto&[key, value]: config_object) {
		if(std::holds_alternative<config_object_property_value>(value)) {
			add_all_variables_to_queue(*std::get<config_object_property_value>(value));
		}
//		else if(std::holds_alternative<std::vector<Config_object>>(value)) {
//			for(auto& object: std::get<std::vector<Config_object>>(value)) {
//				add_all_variables_to_queue(object);
//			}
//		}
		else if(std::holds_alternative<Config_scalar>(value) && is_text(std::get<Config_scalar>(value))) {
			// only strings and paths can contain variables
			auto scalar = to_string(std::get<Config_scalar>(value));
			std::smatch matches;
			const auto found = std::regex_search(scalar, matches, variable_regex);
			if(found) {
				unresolved_variables.emplace(config_object, key);
			}
		}
		// variables in scalar arrays are not supported
	}
}

void Resolver::process_queue() {
	auto last_queue_length = unresolved_variables.size();

	// at least one variable has to be resolved before trying the same variables again
	auto check_counter = last_queue_length;

	while(!unresolved_variables.empty()) {
		auto[parent, key] = unresolved_variables.front();
		unresolved_variables.pop();

		const auto& config_property = parent[key];
		auto [status, variable_value] = resolve_value(config_property);
		if(status != Resolve_status::FAILED) {
			// the value with the resolved variable stays a string or a path
			if(std::holds_alternative<std::filesystem::path>(std::get<Config_scalar>(config_property))) {
				parent[key] = Config_scalar(std::filesystem::path(variable_value));
			}
			else {
				parent[key] = Config_scalar(variable_value);
			}
		}
		if(status != Resolve_status::COMPLETE) {
			unresolved_variables.emplace(parent, key);
		}

		// check for unresolvable references
		if(check_counter == 0){
			if(last_queue_length == unresolved_variables.size()) {
				std::string unresolved_variables_str;
				while(!unresolved_variables.empty()) {
					auto [unresolved_parent, unresolved_key] = unresolved_variables.front();
					unresolved_variables.pop();
					auto value = to_string(std::get<Config_scalar>(unresolved_parent[unresolved_key]));
					unresolved_variables_str += format::format("{}: {}\n", unresolved_key, value);
				}
				spdlog::error(
					"None of the remaining variables can be resolved. Remaining variables: {}",
					unresolved_variables_str
				);
				throw std::runtime_error("Unresolvable variables in config");
			}

			last_queue_length = unresolved_variables.size();
			check_counter = last_queue_length;
		}

		check_counter -= 1;
	}
}

std::tuple<Resolve_status,std::string> Resolver::resolve_value(const config_property_value& config_property_val) const {
	auto string_value = to_string(std::get<Config_scalar>(config_property_val));
	std::smatch matches;
	unsigned short variable_counter = 1;
	while(std::regex_search(string_value, matches, variable_regex)){
		auto match = matches[1];
		auto variable = match.str();
		auto variable_value = get_value(variable);
		std::smatch variable_value_matches;
		bool contains_variable = std::regex_search(variable_value, variable_value_matches, variable_regex);
		if(contains_variable) {
			if(variable_counter == 1) {
				return {Resolve_status::FAILED, string_value};
			}
			else {
				return {Resolve_status::PARTIAL, string_value};
			}
		}
		else {
			string_value = string_value.replace(match.first - 2, match.second + 1, variable_value);
		}
		++variable_counter;
	}
	return {Resolve_status::COMPLETE, string_value};
}

std::string Resolver::get_value(const std::string& var_name) const {
	const auto* current_object = &config_object;
	auto split_view = std::views::split(var_name, '.');
	auto part_count = std::ranges::distance(split_view);
	unsigned short i = 0;

	// code below can be used when we drop GCC 11 compatibility
	// for(auto key: split_view
	// 	| std::views::transform([](auto&& r) { return std::string(std::begin(r), std::end(r)); })
	// ){

	for(const auto& range: split_view) {
		auto a = std::ranges::begin(range);
		std::string key;
		std::ranges::copy(range, std::back_inserter(key));
		if(current_object->contains(key)) {
			if(i < part_count - 1) {
				current_object = std::get<config_object_property_value>(current_object->operator[](key)).get();
			}
			else {
				// the variables are replaced by the text representation of the value
				return to_string(std::get<Config_scalar>(current_object->operator[](key)));
			}
		}
		else{
			throw std::runtime_error("Variable not found in config: " + var_name);
		}
		++i;
	}

	throw std::runtime_error("Variable not found in config: " + var_name + " (should not reach this point)");
}

        
}
    