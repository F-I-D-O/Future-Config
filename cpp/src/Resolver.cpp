//
// Created by Fido on 2024-05-05.
//

#include <algorithm>
#include <cstddef>
#include <filesystem>
#include <iterator>
#include <ranges>
#include <regex>
#include <stdexcept>
#include <string>
#include "future-config/Config_object.h"
#include <tuple>
#include <variant>
#include <vector>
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

std::string Resolver::add_prefix_to_variables(const std::string& text, const std::string& prefix) {
	static const std::regex regex(R"regex(\$\{([^\}]+)\})regex");
	std::string result;
	auto unprocessed_begin = text.cbegin();
	for(std::sregex_iterator match_it(text.cbegin(), text.cend(), regex), end; match_it != end; ++match_it) {
		// the prefix is inserted before the name of the variable
		const auto variable_name_begin = (*match_it)[1].first;
		result.append(unprocessed_begin, variable_name_begin);
		result += prefix + ".";
		unprocessed_begin = variable_name_begin;
	}
	result.append(unprocessed_begin, text.cend());
	return result;
}

void Resolver::resolve() {
	add_all_variables_to_queue(config_object);
	process_queue();
}

void Resolver::add_all_variables_to_queue(Config_object& config_object) {
	add_all_variables_to_queue(config_object, "");
}

void Resolver::add_variable_to_queue(Config_scalar& scalar, const std::string& path) {
	// only strings and paths can contain variables
	if(is_text(scalar) && contains_variable(to_string(scalar))) {
		unresolved_variables.push({&scalar, path});
	}
}

void Resolver::add_all_variables_to_queue(Config_object& config_object, const std::string& parent_path) {
	for(auto&[key, value]: config_object) {
		const auto path = parent_path.empty() ? key : parent_path + "." + key;
		if(std::holds_alternative<config_object_property_value>(value)) {
			add_all_variables_to_queue(*std::get<config_object_property_value>(value), path);
		}
		else if(std::holds_alternative<std::vector<Config_object>>(value)) {
			auto& items = std::get<std::vector<Config_object>>(value);
			for(std::size_t i = 0; i < items.size(); ++i) {
				add_all_variables_to_queue(items[i], format::format("{}[{}]", path, i));
			}
		}
		else if(std::holds_alternative<std::vector<Config_scalar>>(value)) {
			auto& items = std::get<std::vector<Config_scalar>>(value);
			for(std::size_t i = 0; i < items.size(); ++i) {
				add_variable_to_queue(items[i], format::format("{}[{}]", path, i));
			}
		}
		else {
			add_variable_to_queue(std::get<Config_scalar>(value), path);
		}
	}
}

void Resolver::process_queue() {
	auto last_queue_length = unresolved_variables.size();

	// at least one variable has to be resolved before trying the same variables again
	auto check_counter = last_queue_length;

	while(!unresolved_variables.empty()) {
		const auto unresolved_value = unresolved_variables.front();
		unresolved_variables.pop();

		auto& scalar = *unresolved_value.scalar;
		auto [status, variable_value] = resolve_value(scalar);
		if(status != Resolve_status::FAILED) {
			// the value with the resolved variable stays a string or a path
			if(std::holds_alternative<std::filesystem::path>(scalar)) {
				scalar = std::filesystem::path(variable_value);
			}
			else {
				scalar = variable_value;
			}
		}
		if(status != Resolve_status::COMPLETE) {
			unresolved_variables.push(unresolved_value);
		}

		// check for unresolvable references
		if(check_counter == 0){
			if(last_queue_length == unresolved_variables.size()) {
				std::string unresolved_variables_str;
				while(!unresolved_variables.empty()) {
					const auto& remaining_value = unresolved_variables.front();
					unresolved_variables_str
						+= format::format("{}: {}\n", remaining_value.path, to_string(*remaining_value.scalar));
					unresolved_variables.pop();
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

std::tuple<Resolve_status,std::string> Resolver::resolve_value(const Config_scalar& scalar) const {
	auto string_value = to_string(scalar);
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
			const auto& property = (*current_object)[key];
			if(i < part_count - 1) {
				if(!std::holds_alternative<config_object_property_value>(property)) {
					throw std::runtime_error(format::format(
						"Variable '{}' cannot be resolved: '{}' is not an object. Variables cannot refer to the values "
						"inside arrays.",
						var_name,
						key
					));
				}
				current_object = std::get<config_object_property_value>(property).get();
			}
			else {
				if(!std::holds_alternative<Config_scalar>(property)) {
					throw std::runtime_error(format::format(
						"Variable '{}' cannot be resolved: it does not refer to a scalar value. Variables cannot "
						"refer to objects and arrays.",
						var_name
					));
				}

				// the variables are replaced by the text representation of the value
				return to_string(std::get<Config_scalar>(property));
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
    