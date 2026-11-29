import re
from dataclasses import dataclass
from pathlib import Path

import yaml12

from fconfig.common import check_path
from fconfig.config_object import ConfigObject, ConfigScalar, PathValue, float_to_string
from fconfig.errors import ConfigError

PATH_TAG = "!path"

_ABSOLUTE_PATH_PATTERN = re.compile(r"(/|[A-Za-z]:[/\\]|\\\\)[^\n\r]*")
_RELATIVE_PATH_PATTERN = re.compile(r"\.{1,2}([/\\][^\n\r]*)?")
_HOME_PATH_PATTERN = re.compile(r"~([/\\][^\n\r]*)?")


@dataclass(frozen=True, slots=True)
class _PathTagged:
    """Value with the `!path` tag."""

    value: object


_TAG_HANDLERS = {PATH_TAG: _PathTagged}


def is_absolute_path(text: str) -> bool:
    """
    Checks if the path has an absolute form (the first group in the `is_path` function). The check is independent
    of the operating system.
    """
    return _ABSOLUTE_PATH_PATTERN.fullmatch(text) is not None


def is_home_path(text: str) -> bool:
    """Checks if the path is relative to the home directory (the last group in the `is_path` function)."""
    return _HOME_PATH_PATTERN.fullmatch(text) is not None


def is_path(text: str) -> bool:
    r"""
    Checks if the text has a form of a file system path. Only the unambiguous forms are recognized:

    - absolute paths: `/dir/file`, `C:\dir\file`, `C:/dir/file`, `\\server\share`
    - paths relative to the current or parent directory: `.`, `..`, `./file`, `../file`
    - paths relative to the home directory: `~`, `~/file`
    """
    return is_absolute_path(text) or is_home_path(text) or _RELATIVE_PATH_PATTERN.fullmatch(text) is not None


def _create_text_scalar(text: str) -> ConfigScalar:
    """Creates a string or path value from a text."""
    return PathValue(text) if is_path(text) else text


def _get_type_name(node: object) -> str:
    match node:
        case list():
            return "Sequence"
        case dict():
            return "Map"
        case None:
            return "Null"
        case _:
            return "Scalar"


def _remove_tag(node: object) -> object:
    """Returns the value of a node with a tag that has no meaning for the config, or the node itself."""
    while isinstance(node, (yaml12.Yaml, _PathTagged)):
        node = node.value
    return node


def _get_key_string(key: object) -> str:
    """Returns the text representation of a mapping key."""
    key = _remove_tag(key)
    match key:
        case bool():
            return "true" if key else "false"
        case str():
            return key
        case int():
            return str(key)
        case float():
            return float_to_string(key)
        case _:
            raise ConfigError(f"Unsupported type of a key: {_get_type_name(key)}")


def _create_scalar(node: object, key_path: str) -> ConfigScalar:
    """Creates a scalar value of the type determined by the YAML library."""
    # the tag has a priority over the path detection
    if isinstance(node, _PathTagged) and isinstance(node.value, str):
        return PathValue(node.value)

    node = _remove_tag(node)
    match node:
        case str():
            return _create_text_scalar(node)
        case bool() | int() | float():
            return node
        case None:
            raise ConfigError(f"The property {key_path} has no value (null). Null values are not supported.")
        case _:
            raise ConfigError(
                f"The property {key_path} contains an unsupported value: {_get_type_name(node)}. An array can contain "
                "either scalar values, or objects. Arrays of arrays and arrays mixing scalar values with objects are "
                "not supported."
            )


def _create_config_object(yaml_config: dict, parent_path: str) -> ConfigObject:
    config_object = ConfigObject()
    for yaml_key, yaml_value in yaml_config.items():
        key = _get_key_string(yaml_key)
        key_path = f"{parent_path}.{key}" if parent_path else key
        value = _remove_tag(yaml_value)

        if isinstance(value, dict):
            config_object[key] = _create_config_object(value, key_path)
        elif isinstance(value, list):
            if not value:
                raise ConfigError(
                    f"The property {key_path} is an empty array. Empty arrays are not supported, because the type of "
                    "the array items cannot be determined."
                )
            if isinstance(_remove_tag(value[0]), dict):
                # array of objects
                items: list[ConfigObject] = []
                for yaml_item in value:
                    item = _remove_tag(yaml_item)
                    item_path = f"{key_path}[{len(items)}]"
                    if not isinstance(item, dict):
                        raise ConfigError(
                            f"The item {item_path} is not an object ({_get_type_name(item)}), while the previous "
                            "items of the array are objects. An array can contain either scalar values, or objects."
                        )
                    items.append(_create_config_object(item, item_path))
                config_object[key] = items
            else:
                config_object[key] = [_create_scalar(item, key_path) for item in value]
        else:
            config_object[key] = _create_scalar(yaml_value, key_path)
    return config_object


def parse(yaml_content: str) -> ConfigObject:
    """
    Creates a config object from the content of a YAML file.

    :raises ConfigError: if the content is not a valid YAML document, or if it contains unsupported values
    """
    try:
        document = yaml12.parse_yaml(yaml_content, handlers=_TAG_HANDLERS)
    except ValueError as error:
        raise ConfigError(str(error)) from error
    document = _remove_tag(document)

    # an empty file or a file with comments only
    if document is None:
        raise ConfigError("The configuration file is empty.")

    # check that the root object is of the correct type
    if not isinstance(document, dict):
        raise ConfigError(
            f"The root node of configuration file must be a map. Root node: {_get_type_name(document)}"
        )
    return _create_config_object(document, "")


def parse_file(yaml_file_path: Path) -> ConfigObject:
    """
    Creates a config object from a YAML file.

    :raises ConfigError: if the file does not exist, if it is not a valid YAML document, or if it contains unsupported
        values
    """
    return parse(check_path(yaml_file_path).read_text(encoding="utf-8"))


def parse_scalar(text: str) -> ConfigScalar:
    """
    Determines the type of a scalar value given as a text (not as a part of a YAML document), using the same rules
    as for the values in the YAML files. Texts that are not integers, floating point numbers, or booleans are strings.
    """
    # Integers, floating point numbers, and booleans never contain a white space. Other texts are not passed to the
    # YAML library, as they could be interpreted as something else than a scalar (e.g., a comment).
    if not text or any(character in text for character in " \t\r\n"):
        return _create_text_scalar(text)

    try:
        node = yaml12.parse_yaml(text)
    except ValueError:
        # not a valid YAML document, so it is not a number or a boolean
        return _create_text_scalar(text)

    if isinstance(node, (bool, int, float)):
        return node
    return _create_text_scalar(text)
