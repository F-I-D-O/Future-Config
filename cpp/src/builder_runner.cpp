//
// Created by david on 2024-06-11.
//
#include <tclap/CmdLine.h>
#include <filesystem>

#include "builder_runner.h"
#include "future-config/common.h"
#include "Builder.h"
#include "common_internal.h"
#include "future-config/format.h"
#include "future-config/loading.h"
    

    

namespace fs = std::filesystem;


void generate_config(
	std::string& main_config_name,
	fs::path& source_dir,
	std::vector<std::unique_ptr<fc::Config_definition>>& config_definitions
) {
	// config loading
	auto config_object = load_config_for_builder(config_definitions);

	fs::path output_dir = source_dir / fc::default_config_folder;

	std::string root_config_object_name = format::format("{}_config", main_config_name);


	fc::Builder(config_object, output_dir, root_config_object_name, config_definitions).build_config();
}

/**
 * This executable is used to generate the configuration files for the project. It is installed, either with vcpkg
 * or in system-wide directories.
 * 
 * As the builder tool is typically used from some unknown installation directory, no relative paths should be used 
 * in this executable. Absoulte paths are welcome, as the config generation is a one-time operation executed during
 * the build configuration phase, so no portability is required.
 * 
 * The command line arguments are:
 * -n, --name: Name of the main configuration source file and class name. It should represent the name of the
 *     project it configures.
 * -s, --source_dir: Path to main project source directory, where the config folder should be generated.
 * -m, --main: Full path to main configuration file. It can be specified multiple times, this can be used in plugins.
 * -d, --dependency_config_definitions: Specification of configuration files from dependencies. (experimental, untested)
 **/ 
int main(int argc, char* argv[]) {
	try {
		TCLAP::CmdLine cmd("Future Config configuration system", ' ', "0.1");

		TCLAP::ValueArg<std::string> name_arg(
			"n",
			"name",
			"Name of the main configuration file. It should represent the name of the project it configures.",
			true,
			"",
			"string"
		);
		cmd.add(name_arg);

		TCLAP::ValueArg<std::string> source_dir_path_arg(
			"s",
			"source_dir",
			"Path to main project source directory",
			true,
			"",
			"string"
		);
		cmd.add(source_dir_path_arg);

		TCLAP::MultiArg<std::string> main_config_path_arg(
			"m",
			"main",
			"Path to main configuration file (can be specified multiple times)",
			true,
			"string"
		);
		cmd.add(main_config_path_arg);

		TCLAP::UnlabeledMultiArg<std::string> dependency_config_definitions_arg(
			"dependency_config_definitions",
			"Dependency config definitions specified as tuples: <config path>,<key in main config>,<include path>. "
			"The dependency config is placed into the object determined by the key in main config. For nested objects, "
			"separate the keys by dots. The include path is the path to the generated config header of the dependency, "
			"as used in the include directive. The name of the dependency config class is determined from the name of "
			"this header.",
			false,
			"string"
		);
		cmd.add(dependency_config_definitions_arg);

		cmd.parse(argc, argv);

		std::string main_config_name = name_arg.getValue();

		fs::path source_dir = source_dir_path_arg.getValue();

		std::vector<std::unique_ptr<fc::Config_definition>> config_definitions = fc::parse_dependency_config_definitions(
			dependency_config_definitions_arg.getValue()
		);

		// add main config definitions (one for each file)
		std::vector<std::string> main_config_paths = main_config_path_arg.getValue();
		for(const auto& main_config_path: main_config_paths) {
			config_definitions.emplace_back(std::make_unique<fc::Config_definition>(main_config_path));
		}

		generate_config(main_config_name, source_dir, config_definitions);

		return 0;
	} catch(const std::exception& e) {
		std::cerr << e.what() << std::endl;
		return 1;
	}
}


    