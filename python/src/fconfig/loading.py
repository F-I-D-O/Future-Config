import copy
from collections.abc import Iterable

from fconfig.binding import bind_config, get_bound_object, rebase_variables
from fconfig.command_line_parser import parse_command_line
from fconfig.common import (
    CommandLineConfigDefinition,
    ConfigDefinition,
    ConfigDefinitionBase,
    ConfigLogLevel,
    ConfigType,
    get_base_directory,
    get_source_description,
)
from fconfig.config_logging import ConfigLoadLog, get_command_line_log_level
from fconfig.config_object import ConfigObject
from fconfig.config_typing import (
    check_master_types,
    convert_types,
    get_type_reference,
    make_paths_absolute,
    process_variables,
)
from fconfig.errors import ConfigError
from fconfig.merger import merge
from fconfig.parser import parse_file


def check_master_config_not_empty(config: ConfigObject) -> None:
    if len(config) == 0:
        raise ConfigError(
            "The master config is empty. A master config has to define at least one property, because it determines "
            "the keys and types of the whole configuration."
        )


def _parse_config(config_definition: ConfigDefinition, counter: int, *, is_master: bool) -> ConfigObject:
    try:
        config = parse_file(config_definition.yaml_file_path)
        if is_master:
            check_master_config_not_empty(config)
    except ConfigError as error:
        raise ConfigError(
            f"Failed to parse the {counter}. configuration ({config_definition.yaml_file_path}): {error}"
        ) from error
    return config


def load_config(
    config_definitions: Iterable[ConfigDefinitionBase], log_level: ConfigLogLevel = ConfigLogLevel.NONE
) -> ConfigObject:
    """
    Loads the configuration from the config definitions, in the order of the definitions.

    :param config_definitions: config definitions
    :param log_level: config log level. If the config log level is set in the command line arguments
        (`--fconfig_log <level>`), the level from the command line is used instead.
    :return: the resulting configuration
    """
    config_definitions = list(config_definitions)

    # the log level from the command line has a priority
    for config_definition in config_definitions:
        if isinstance(config_definition, CommandLineConfigDefinition):
            command_line_log_level = get_command_line_log_level(config_definition)
            if command_line_log_level is not None:
                log_level = command_line_log_level

    # the sources are logged before the loading, so that they are available even if the loading fails
    load_log = ConfigLoadLog(log_level)
    for config_definition in config_definitions:
        load_log.add_source(config_definition)
    load_log.log_sources()

    result_config: ConfigObject | None = None

    # The master config (main and dependency configs) determines the types of the properties. The type reference is
    # the master config with resolved variables, it is created when it is needed for the first time.
    master_config: ConfigObject | None = None
    type_reference: ConfigObject | None = None

    def get_current_type_reference() -> ConfigObject | None:
        nonlocal type_reference
        if master_config is None:
            return None
        if type_reference is None:
            type_reference = get_type_reference(master_config)
        return type_reference

    for counter, config_definition in enumerate(config_definitions, start=1):
        source_description = get_source_description(config_definition)

        if isinstance(config_definition, CommandLineConfigDefinition):
            # first check if master config has been loaded
            if result_config is None:
                raise ConfigError(f"Trying to load command line config before master config ({counter}).")

            # the command line arguments are only searched in the object the command line is bound to
            bound_object = get_bound_object(result_config, config_definition.bind_path, source_description)
            config = bind_config(
                parse_command_line(config_definition.arguments, bound_object, config_definition.allowed_arguments),
                config_definition.bind_path,
            )
        else:
            config = _parse_config(
                config_definition, counter, is_master=config_definition.type is not ConfigType.LOCAL
            )

            # local configs can only be bound to objects that already exist in the configuration
            if config_definition.type is ConfigType.LOCAL and config_definition.bind_path:
                if result_config is None:
                    raise ConfigError(
                        f"Trying to bind {source_description} to '{config_definition.bind_path}' before the master "
                        "config is loaded."
                    )
                get_bound_object(result_config, config_definition.bind_path, source_description)

            # the variables in the dependency configs are specified from the root of the dependency config
            if config_definition.type is ConfigType.DEPENDENCY:
                rebase_variables(config, config_definition.bind_path)
            config = bind_config(config, config_definition.bind_path)

        # the values are converted to the types determined by the master config loaded so far
        current_type_reference = get_current_type_reference()
        if current_type_reference is not None:
            convert_types(config, current_type_reference, source_description)

        # the relative paths are relative to the location of the config source
        make_paths_absolute(config, get_base_directory(config_definition))

        if config_definition.type in (ConfigType.MAIN, ConfigType.DEPENDENCY):
            check_master_types(config, source_description)
            master_config = copy.deepcopy(config) if master_config is None else merge(master_config, config)
            type_reference = None

        load_log.add_values(counter, config)

        result_config = config if result_config is None else merge(result_config, config)

    if result_config is None:
        raise ConfigError("No config definitions were given, there is nothing to load.")

    process_variables(result_config, get_current_type_reference())
    load_log.log_values(result_config)
    return result_config


def load_config_for_builder(config_definitions: Iterable[ConfigDefinition]) -> ConfigObject:
    """
    Loads the configuration for the builder of the config classes. All the configs are master configs here.

    :param config_definitions: definitions of the main and dependency configs
    :return: the resulting configuration, with the types of the values that determine the types of the generated
        class members
    """
    result_config: ConfigObject | None = None
    for counter, config_definition in enumerate(config_definitions, start=1):
        config = _parse_config(config_definition, counter, is_master=True)

        # Dependency configs are placed into the object they are bound to. Their variables are specified from the
        # root of the dependency config.
        if config_definition.type is ConfigType.DEPENDENCY:
            rebase_variables(config, config_definition.bind_path)
        config = bind_config(config, config_definition.bind_path)

        # all the configs are master configs here: the types are determined by the configs loaded so far
        source_description = get_source_description(config_definition)
        check_master_types(config, source_description)
        if result_config is not None:
            convert_types(config, get_type_reference(result_config), source_description)

        make_paths_absolute(config, get_base_directory(config_definition))

        result_config = config if result_config is None else merge(result_config, config)

    if result_config is None:
        raise ConfigError("No config definitions were given, there is nothing to load.")

    # the types of the values with variables are determined from the resolved values
    process_variables(result_config)
    return result_config
