from collections.abc import Sequence
from enum import Enum, auto
from pathlib import Path

from fconfig.errors import ConfigError

DEFAULT_CONFIG_FOLDER = "config"
"""Name of the directory (package) with the generated config classes."""


class ConfigType(Enum):
    MAIN = auto()
    DEPENDENCY = auto()
    LOCAL = auto()
    COMMAND_LINE = auto()


class ConfigLogLevel(Enum):
    """Level of the config logging. The values are the names used for the `--fconfig_log` command line argument."""

    NONE = "none"
    """nothing is logged"""

    SOURCES = "sources"
    """the config sources are logged"""

    VALUES = "values"
    """the config sources and the config values with their origin (source) are logged"""

    CHAIN = "chain"
    """
    the config sources and the config values are logged. For each value that was set by multiple sources, all these
    sources are listed (overwrite chain).
    """


def check_path(path: Path) -> Path:
    """
    Checks that the file exists.

    :return: the canonical path to the file
    :raises ConfigError: if the file does not exist
    """
    absolute_path = path.absolute()
    if not absolute_path.exists():
        message = f"File does not exists: {path} "
        if absolute_path != path:
            message += f" absolute path: {absolute_path}"
        raise ConfigError(message)
    return path.resolve(strict=True)


class ConfigDefinitionBase:
    """Definition of a config source."""

    def __init__(self, type: ConfigType, bind_path: str = "") -> None:
        """
        :param type: type of the config
        :param bind_path: path to the object in the configuration hierarchy this config source is bound to, with keys
            separated by dots, e.g., `server.network`. The content of the source is placed into that object. An empty
            path (default) binds the source to the root object.
        """
        self.type = type
        self.bind_path = bind_path


class ConfigDefinition(ConfigDefinitionBase):
    """Definition of a config file."""

    def __init__(self, yaml_file_path: Path, type: ConfigType = ConfigType.MAIN, bind_path: str = "") -> None:
        """
        :param yaml_file_path: path to the config file
        :param type: type of the config
        :param bind_path: path to the object in the configuration hierarchy the config file is bound to (root by
            default). Main config files can only be bound to the root.
        :raises ConfigError: if the file does not exist, or if a main config has a bind path
        """
        super().__init__(type, bind_path)
        self.yaml_file_path = yaml_file_path

        if type is ConfigType.MAIN and bind_path:
            raise ConfigError(
                "Main config files can only be bound to the root object. "
                f"Config file: {yaml_file_path}, bind path: {bind_path}"
            )
        try:
            check_path(yaml_file_path)
        except ConfigError as error:
            raise ConfigError(f"Configuration file does not exist: {yaml_file_path}") from error


class DependencyConfigDefinition(ConfigDefinition):
    """
    Definition of a config of a dependency project. The dependency config is bound to the object in the main config
    determined by the `key_in_main_config` (available as `bind_path`).
    """

    def __init__(self, yaml_file_path: Path, key_in_main_config: str, module_path: str) -> None:
        """
        :param yaml_file_path: path to the config file of the dependency
        :param key_in_main_config: path to the object in the main config the dependency config is bound to
        :param module_path: the module with the generated config classes of the dependency, as used in the import
            statement, e.g. `dependency.config.dependency_config`. The name of the dependency root config class is
            determined from the name of this module.
        """
        super().__init__(yaml_file_path, ConfigType.DEPENDENCY, key_in_main_config)
        self.module_path = module_path


class CommandLineConfigDefinition(ConfigDefinitionBase):
    """Definition of the config given by the command line arguments."""

    def __init__(self, arguments: Sequence[str], allowed_arguments: Sequence[str] = (), bind_path: str = "") -> None:
        """
        :param arguments: command line arguments, including the program name (`sys.argv`)
        :param allowed_arguments: names (without the leading `--`) of the command line arguments that are not
            configuration keys, typically the arguments processed by the application itself. Unlike other unknown
            arguments, these do not raise an exception. The `help` and `version` arguments are always allowed.
        :param bind_path: path to the object in the configuration hierarchy the command line arguments are bound to
            (root by default). The keys passed as command line arguments are only searched in that object.
        """
        super().__init__(ConfigType.COMMAND_LINE, bind_path)
        self.arguments = arguments
        self.allowed_arguments = allowed_arguments


def get_source_description(config_definition: ConfigDefinitionBase) -> str:
    """Returns the description of the config source for the error messages."""
    if isinstance(config_definition, ConfigDefinition):
        return f"config file {config_definition.yaml_file_path}"
    return "command line arguments"


def get_base_directory(config_definition: ConfigDefinitionBase) -> Path:
    """
    Returns the directory the relative paths from the config source are relative to: the directory of the config
    file, or the current working directory for the command line.
    """
    if isinstance(config_definition, ConfigDefinition):
        return config_definition.yaml_file_path.resolve(strict=True).parent
    return Path.cwd()


def parse_dependency_config_definitions(dependency_config_strings: Sequence[str]) -> list[DependencyConfigDefinition]:
    """
    Creates the dependency config definitions from their text form used by the builder:
    `<config path>,<key in main config>,<module path>`.
    """
    dependency_config_definitions = []
    for dependency_config_string in dependency_config_strings:
        parts = dependency_config_string.split(",")
        if len(parts) != 3:
            raise ConfigError(
                f"Invalid dependency config definition: '{dependency_config_string}'. The expected format is "
                "<config path>,<key in main config>,<module path>"
            )
        dependency_config_definitions.append(DependencyConfigDefinition(Path(parts[0]), parts[1], parts[2]))
    return dependency_config_definitions
