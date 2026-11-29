import argparse
import sys
from collections.abc import Sequence
from pathlib import Path

from fconfig.builder import Builder, generate_dependency_config_map
from fconfig.common import DEFAULT_CONFIG_FOLDER, ConfigDefinition, ConfigType, parse_dependency_config_definitions
from fconfig.errors import ConfigError
from fconfig.loading import load_config_for_builder


def _get_path_in_package(config_path: Path, source_dir: Path) -> str:
    """Returns the path to the main config file relative to the project package, with forward slashes."""
    try:
        return config_path.resolve().relative_to(source_dir.resolve()).as_posix()
    except ValueError as error:
        raise ConfigError(
            f"The main config file {config_path} is not in the source directory {source_dir}. The main config files "
            "have to be a part of the project package, so that they are available when the package is installed."
        ) from error


def generate_config(main_config_name: str, source_dir: Path, config_definitions: Sequence[ConfigDefinition]) -> Path:
    """
    Generates the config classes for a project.

    :param main_config_name: name of the project. The generated module is `<name>_config`, and its root class is named
        accordingly.
    :param source_dir: directory of the project package, where the config package is generated
    :param config_definitions: definitions of the dependency and main configs, in the load order
    :return: path to the generated module
    """
    config_object = load_config_for_builder(config_definitions)
    main_config_paths = [
        _get_path_in_package(config_definition.yaml_file_path, source_dir)
        for config_definition in config_definitions
        if config_definition.type is ConfigType.MAIN
    ]
    return Builder(
        config_object,
        source_dir / DEFAULT_CONFIG_FOLDER,
        f"{main_config_name}_config",
        generate_dependency_config_map(config_definitions),
        main_config_paths,
    ).build_config()


def main(arguments: Sequence[str] | None = None) -> int:
    """
    Generates the config classes for a project. This is the entry point of the `fconfig_builder` command.

    :param arguments: command line arguments without the program name, `sys.argv` is used by default
    :return: exit code
    """
    argument_parser = argparse.ArgumentParser(
        prog="fconfig_builder", description="Future Config configuration system: builder of the config classes"
    )
    argument_parser.add_argument(
        "-n",
        "--name",
        required=True,
        help="Name of the main configuration file. It should represent the name of the project it configures.",
    )
    argument_parser.add_argument(
        "-s",
        "--source_dir",
        required=True,
        type=Path,
        help="Path to the directory of the project package, where the config package is generated",
    )
    argument_parser.add_argument(
        "-m",
        "--main",
        required=True,
        action="append",
        type=Path,
        help="Path to main configuration file in the project package (can be specified multiple times)",
    )
    argument_parser.add_argument(
        "dependency_config_definitions",
        nargs="*",
        help="Dependency config definitions specified as tuples: <config path>,<key in main config>,<module path>. "
        "The dependency config is placed into the object determined by the key in main config. For nested objects, "
        "separate the keys by dots. The module path is the module with the generated config classes of the "
        "dependency, as used in the import statement. The name of the dependency config class is determined from "
        "the name of this module.",
    )
    parsed_arguments = argument_parser.parse_args(arguments)

    try:
        config_definitions: list[ConfigDefinition] = [
            *parse_dependency_config_definitions(parsed_arguments.dependency_config_definitions),
            # main config definitions (one for each file)
            *(ConfigDefinition(main_config_path) for main_config_path in parsed_arguments.main),
        ]
        generate_config(parsed_arguments.name, parsed_arguments.source_dir, config_definitions)
    except ConfigError as error:
        print(error, file=sys.stderr)
        return 1
    return 0
