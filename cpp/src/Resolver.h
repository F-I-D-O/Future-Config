//
// Created by Fido on 2024-05-05.
//

#pragma once

#include <string>
#include <queue>
#include <regex>
#include <optional>

#include "future-config/Config_object.h"
    
    
namespace fc {    

    


enum class Resolve_status {
	FAILED,
	PARTIAL,
	COMPLETE
};


class Resolver {
	// value with a variable that has not been resolved yet
	struct Unresolved_value {
		// The value in the config object. The structure of the config object is not changed by the resolver, so the
		// pointers stay valid.
		Config_scalar* scalar;

		// path to the value from the root object, for the error messages
		std::string path;
	};

	const std::regex variable_regex = std::regex(R"regex(\$\{([^\}]+)\})regex");

	Config_object& config_object;

	std::queue<Unresolved_value> unresolved_variables;

	void add_all_variables_to_queue(Config_object& config_object, const std::string& parent_path);

	void add_variable_to_queue(Config_scalar& scalar, const std::string& path);

public:
	explicit Resolver(Config_object& config):
		config_object(config)
	{}

	/**
	 * @return true if the text contains a variable (`${variable}`)
	 */
	static bool contains_variable(const std::string& text);

	/**
	 * Adds a prefix to all variables in the text, e.g. `${key}` with the prefix `object` becomes `${object.key}`.
	 * @return the text with the prefixed variables
	 */
	static std::string add_prefix_to_variables(const std::string& text, const std::string& prefix);

	void resolve();

	void add_all_variables_to_queue(Config_object& config_object);

	void process_queue();

	[[nodiscard]] std::tuple<Resolve_status, std::string> resolve_value(const Config_scalar& scalar) const;

	[[nodiscard]] std::string get_value(const std::string& var_name) const;
};

        
}
    