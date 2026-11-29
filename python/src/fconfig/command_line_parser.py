from collections.abc import Sequence

from fconfig.config_object import ConfigObject, ConfigScalar, ConfigValue, PathValue, is_object
from fconfig.errors import ConfigError
from fconfig.parser import parse_scalar
from fconfig.resolver import contains_variable

CONFIG_LOG_ARGUMENT_NAME = "fconfig_log"
"""Name of the command line argument that sets the config log level: `--fconfig_log <none|sources|values|chain>`."""

# Arguments that are always allowed, even if they are not present in the master config.
# The fconfig_log argument (config log level) is processed by the config loading.
_DEFAULT_ALLOWED_ARGUMENTS = ("help", "version", CONFIG_LOG_ARGUMENT_NAME)


def _find_key(config: ConfigObject, target_key: str, parent_path: tuple[str, ...]) -> list[tuple[str, ...]]:
    """Finds all paths to the key in the config. The arrays of objects are not searched."""
    found_paths = []
    for key, value in config.items():
        path = (*parent_path, key)
        if key == target_key:
            found_paths.append(path)
        if is_object(value):
            found_paths += _find_key(value, target_key, path)
    return found_paths


def _find_path_to_key(master_config: ConfigObject, target_key: str) -> tuple[str, ...] | None:
    """
    Finds the path to the key in the master config.

    :return: the path, or None if the key is not found
    :raises ConfigError: if the key is present more than once
    """
    found_paths = _find_key(master_config, target_key, ())
    if not found_paths:
        return None
    if len(found_paths) > 1:
        paths_string = ", ".join(".".join(path) for path in found_paths)
        raise ConfigError(
            f"Command line argument --{target_key} is ambiguous, the key is present multiple times in the "
            f"configuration: {paths_string}. Only unique keys can be set from the command line."
        )
    return found_paths[0]


def is_key_argument(argument: str) -> bool:
    """Checks if the argument is a key like `--mykey`."""
    return argument.startswith("--") and len(argument) > 2


def _get_value_at_path(config: ConfigObject, path: tuple[str, ...]) -> ConfigValue:
    current_object = config
    for key in path[:-1]:
        current_object = current_object[key]
    return current_object[path[-1]]


def _is_text_property(value: ConfigValue) -> bool:
    """
    Checks if the values of the property should be taken from the command line as they are, without determining
    their type: strings (unless they contain a variable, then the type of the property is not known) and paths.
    """
    if isinstance(value, str):
        return not contains_variable(value)
    return isinstance(value, PathValue)


def parse_command_line(
    arguments: Sequence[str], master_config: ConfigObject, allowed_arguments: Sequence[str] = ()
) -> ConfigObject:
    """
    Parses the command line arguments of form `--key value` or `--key` (switch for boolean properties) into a config
    object. Other arguments (e.g., positional arguments) are ignored.

    :param arguments: command line arguments, including the program name (`sys.argv`)
    :param master_config: config object in which the keys are looked up
    :param allowed_arguments: names (without the leading `--`) of the arguments that do not have to be present in the
        master config. These arguments are skipped by the parser. The default allowed arguments (`help`, `version`,
        and `fconfig_log`) are always skipped.
    :raises ConfigError: if some `--key` argument is neither in the master config nor allowed, if the key is present
        in the master config more than once, or if a switch is used for a non-boolean property
    """
    result_config = ConfigObject()

    # the first argument is the program name
    index = 1
    while index < len(arguments):
        argument = arguments[index]
        index += 1
        if not is_key_argument(argument):
            continue
        key_name = argument[2:]

        path_in_master = _find_path_to_key(master_config, key_name)

        # a key that is not followed by a value (it is the last argument, or another key follows) is a switch
        is_switch = index >= len(arguments) or is_key_argument(arguments[index])

        if path_in_master is None:
            # the allowed arguments are skipped, together with their values
            if key_name not in _DEFAULT_ALLOWED_ARGUMENTS and key_name not in allowed_arguments:
                raise ConfigError(
                    f"Unknown command line argument --{key_name}: there is no such key in the configuration."
                )
            if not is_switch:
                index += 1
            continue

        master_value = _get_value_at_path(master_config, path_in_master)
        value: ConfigScalar
        if is_switch:
            # switches are only supported for boolean properties: passing the switch sets the property to true
            if not isinstance(master_value, bool):
                raise ConfigError(
                    f"Command line argument --{key_name} was passed without a value, but it is not a boolean "
                    "property."
                )
            value = True
        else:
            # The value is kept as a text for the string and path properties. Otherwise, its type is determined
            # in the same way as for the values in the config files.
            value_text = arguments[index]
            index += 1
            value = value_text if _is_text_property(master_value) else parse_scalar(value_text)

        # the hierarchy of the master config is created in the result config
        target_object = result_config
        for key in path_in_master[:-1]:
            if key not in target_object:
                target_object[key] = ConfigObject()
            target_object = target_object[key]
        target_object[path_in_master[-1]] = value

    return result_config
