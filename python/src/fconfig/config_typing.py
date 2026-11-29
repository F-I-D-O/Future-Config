"""Types of the config values: the master config determines the types, the values from the other sources are
converted to them."""

import copy
import os
from dataclasses import dataclass, field
from pathlib import Path

from fconfig.config_object import (
    ConfigObject,
    ConfigScalar,
    ConfigValue,
    PathValue,
    get_type_name,
    is_array,
    is_object,
    is_object_array,
    is_scalar,
    to_string,
)
from fconfig.errors import ConfigError
from fconfig.parser import is_absolute_path, is_home_path, parse_scalar
from fconfig.resolver import Resolver, contains_variable, is_text

_VARIABLE_START = "${"
_VARIABLE_SUBSTITUTION = "the variable substitution"


def _get_path_string(parent_path: str, key: str) -> str:
    return f"{parent_path}.{key}" if parent_path else key


def _get_item_path(array_path: str, index: int) -> str:
    return f"{array_path}[{index}]"


def _has_variable(scalar: ConfigScalar) -> bool:
    """
    Checks if the value is a string with a variable. The type of such value is not known until the variable is
    resolved.
    """
    return isinstance(scalar, str) and contains_variable(scalar)


def _is_text_with_variable(scalar: ConfigScalar) -> bool:
    return is_text(scalar) and contains_variable(to_string(scalar))


def _have_same_type(first: ConfigScalar, second: ConfigScalar) -> bool:
    # the values are not compared using isinstance, as bool is a subclass of int
    return type(first) is type(second)


def _have_same_kind(first: ConfigValue, second: ConfigValue) -> bool:
    return (
        is_object(first) == is_object(second)
        and is_object_array(first) == is_object_array(second)
        and is_array(first) == is_array(second)
    )


def _get_kind_name(value: ConfigValue) -> str:
    if is_object(value):
        return "object"
    if is_object_array(value):
        return "array of objects"
    if is_array(value):
        return f"array of {get_type_name(value[0])}"
    return get_type_name(value)


def _create_type_error(path: str, source_description: str, value_description: str, expected_type: str) -> ConfigError:
    return ConfigError(
        f"Property '{path}' from {source_description} has a wrong type: the value is {value_description}, but the "
        f"type of the property is {expected_type}."
    )


def _convert_scalar(
    value: ConfigScalar, reference: ConfigScalar, path: str, source_description: str
) -> ConfigScalar:
    """Converts the scalar value to the type of the reference value."""
    if _have_same_type(value, reference):
        return value

    # any scalar is accepted as a string, using its text representation
    if isinstance(reference, str):
        return to_string(value)

    # strings are accepted as paths
    if isinstance(reference, PathValue) and isinstance(value, str):
        return PathValue(value)

    # integers are accepted as floating point numbers
    if type(reference) is float and type(value) is int:
        return float(value)

    raise _create_type_error(
        path, source_description, f"'{to_string(value)}' ({get_type_name(value)})", get_type_name(reference)
    )


def _check_all_keys_present(
    item: ConfigObject, reference_item: ConfigObject, item_path: str, source_description: str
) -> None:
    """
    Checks that the object has all keys of the reference object, including the keys of the nested objects. It is used
    for the items of the arrays of objects: unlike other objects, they are not merged with the master config, so
    nothing provides the values of the missing keys.
    """
    for key, reference_value in reference_item.items():
        if key not in item:
            raise ConfigError(
                f"The item '{item_path}' from {source_description} has no '{key}' key. The items of an array of "
                "objects have to contain all keys of the items in the master config."
            )

        # the nested arrays of objects are checked when their items are converted
        value = item[key]
        if is_object(reference_value) and is_object(value):
            _check_all_keys_present(value, reference_value, _get_path_string(item_path, key), source_description)


def convert_types(
    config: ConfigObject, type_reference: ConfigObject, source_description: str, parent_path: str = ""
) -> None:
    """
    Converts the values in the config to the types of the corresponding values in the type reference. The properties
    that are not in the type reference keep their types. The values with variables are skipped, they are converted
    after the variables are resolved.

    :param source_description: description of the source of the config, for the error messages
    :raises ConfigError: if a value cannot be converted
    """
    for key, value in config.items():
        # properties that are not in the reference keep their types
        if key not in type_reference:
            continue
        reference_value = type_reference[key]
        path = _get_path_string(parent_path, key)

        if is_object(reference_value):
            if not is_object(value):
                raise _create_type_error(path, source_description, _get_kind_name(value), "object")
            convert_types(value, reference_value, source_description, path)
        elif is_object_array(reference_value):
            if not is_object_array(value):
                raise _create_type_error(
                    path, source_description, _get_kind_name(value), _get_kind_name(reference_value)
                )
            # the first item of the array in the master config determines the keys and the types of all items
            reference_item = reference_value[0]
            for index, item in enumerate(value):
                item_path = _get_item_path(path, index)
                _check_all_keys_present(item, reference_item, item_path, source_description)
                convert_types(item, reference_item, source_description, item_path)
        elif is_array(reference_value):
            if not is_array(value):
                raise _create_type_error(
                    path, source_description, _get_kind_name(value), _get_kind_name(reference_value)
                )
            # the items with variables are converted after the variables are resolved
            config[key] = [
                item if _has_variable(item) else _convert_scalar(item, reference_value[0], path, source_description)
                for item in value
            ]
        else:
            if not is_scalar(value):
                raise _create_type_error(
                    path, source_description, _get_kind_name(value), _get_kind_name(reference_value)
                )
            # the values with variables are converted after the variables are resolved
            if not _has_variable(value):
                config[key] = _convert_scalar(value, reference_value, path, source_description)


def _create_different_item_types_error(
    path: str, source_description: str, first_item: ConfigScalar, other_item: ConfigScalar
) -> ConfigError:
    return ConfigError(
        f"Property '{path}' from {source_description} is an array with items of different types "
        f"({get_type_name(first_item)} and {get_type_name(other_item)}). All items of an array must have the same "
        "type."
    )


def _get_typed_item(items: list[ConfigScalar]) -> ConfigScalar | None:
    """
    Returns the item that determines the type of the items of an array of scalars: the first item without a variable,
    or None if all items have variables.
    """
    return next((item for item in items if not _has_variable(item)), None)


def _check_same_structure(
    first_item: ConfigObject, item: ConfigObject, item_path: str, source_description: str
) -> None:
    """
    Checks that the item of an array of objects has the same keys and types as the first item of the array. The
    values with variables are skipped, their types are not known until the variables are resolved.
    """
    for key in item:
        if key not in first_item:
            raise ConfigError(
                f"The item '{item_path}' from {source_description} has a '{key}' key that is not present in the "
                "first item of the array. All items of an array of objects must have the same keys."
            )

    for key, first_value in first_item.items():
        path = _get_path_string(item_path, key)
        if key not in item:
            raise ConfigError(
                f"The item '{item_path}' from {source_description} has no '{key}' key, which is present in the "
                "first item of the array. All items of an array of objects must have the same keys."
            )
        value = item[key]
        type_error = _create_type_error(
            path, source_description, _get_kind_name(value), _get_kind_name(first_value)
        )
        if not _have_same_kind(value, first_value):
            raise type_error

        if is_object(value):
            _check_same_structure(first_value, value, path, source_description)
        elif is_object_array(value):
            # the items of each of the nested arrays are compared with their first item separately
            _check_same_structure(first_value[0], value[0], _get_item_path(path, 0), source_description)
        elif is_array(value):
            first_typed_item = _get_typed_item(first_value)
            typed_item = _get_typed_item(value)
            if (
                first_typed_item is not None
                and typed_item is not None
                and not _have_same_type(first_typed_item, typed_item)
            ):
                raise type_error
        elif not _has_variable(first_value) and not _has_variable(value) and not _have_same_type(first_value, value):
            raise type_error


def _check_same_structure_of_items(items: list[ConfigObject], path: str, source_description: str) -> None:
    for index, item in enumerate(items[1:], start=1):
        _check_same_structure(items[0], item, _get_item_path(path, index), source_description)


def check_master_types(config: ConfigObject, source_description: str, parent_path: str = "") -> None:
    """
    Checks the rules for the master config: all items of an array have the same type, and all items of an array of
    objects have the same keys and types.

    :raises ConfigError: if the rules are violated
    """
    for key, value in config.items():
        path = _get_path_string(parent_path, key)
        if is_object(value):
            check_master_types(value, source_description, path)
        elif is_object_array(value):
            for index, item in enumerate(value):
                check_master_types(item, source_description, _get_item_path(path, index))
            _check_same_structure_of_items(value, path, source_description)
        elif is_array(value):
            # the types of the items with variables are not known yet, they are checked when the variables are resolved
            first_item = _get_typed_item(value)
            for item in value:
                if not _has_variable(item) and not _have_same_type(item, first_item):
                    raise _create_different_item_types_error(path, source_description, first_item, item)


@dataclass(frozen=True, slots=True)
class _ValueWithVariable:
    """String or path value with a variable."""

    # The object or the array that contains the value, and the key or index of the value in it. The structure of the
    # config is not changed by the variable processing.
    container: ConfigObject | list[ConfigScalar]
    key: str | int
    # value that determines the type of the value, or None if the type is determined from the resolved value
    reference: ConfigScalar | None
    # path to the value from the root object, for the error messages
    path: str
    # true if the value starts with a variable
    starts_with_variable: bool


@dataclass(slots=True)
class _ValuesWithVariables:
    values: list[_ValueWithVariable] = field(default_factory=list)
    # arrays with the types of all items determined from the resolved values, with their paths
    arrays: list[tuple[list[ConfigScalar], str]] = field(default_factory=list)
    # arrays of objects with the keys and types of the items not determined by a type reference, with their paths
    object_arrays: list[tuple[list[ConfigObject], str]] = field(default_factory=list)


def _add_value_with_variable(
    container: ConfigObject | list[ConfigScalar],
    key: str | int,
    reference: ConfigScalar | None,
    path: str,
    values: _ValuesWithVariables,
) -> None:
    scalar = container[key]
    if _is_text_with_variable(scalar):
        values.values.append(
            _ValueWithVariable(container, key, reference, path, to_string(scalar).startswith(_VARIABLE_START))
        )


def _find_values_with_variables(
    config: ConfigObject, type_reference: ConfigObject | None, parent_path: str, values: _ValuesWithVariables
) -> None:
    """
    Finds all string and path values with variables.

    :param config: searched config
    :param type_reference: object of the type reference that corresponds to the searched config, or None
    """
    for key, value in config.items():
        path = _get_path_string(parent_path, key)
        reference_value = type_reference[key] if type_reference is not None and key in type_reference else None

        if is_object(value):
            reference_object = reference_value if reference_value is not None and is_object(reference_value) else None
            _find_values_with_variables(value, reference_object, path, values)
        elif is_object_array(value):
            # the types of the values in the items are determined by the first item of the array in the type reference
            reference_item = None
            if reference_value is not None and is_object_array(reference_value):
                reference_item = reference_value[0]
            else:
                values.object_arrays.append((value, path))
            for index, item in enumerate(value):
                _find_values_with_variables(item, reference_item, _get_item_path(path, index), values)
        elif is_array(value):
            # The type of the items is determined by the type reference. For an unknown property, it is determined
            # by the items without variables.
            if reference_value is not None and is_array(reference_value):
                reference_item = reference_value[0]
            else:
                reference_item = next((item for item in value if not _is_text_with_variable(item)), None)
            if reference_item is None:
                values.arrays.append((value, path))
            for index in range(len(value)):
                _add_value_with_variable(value, index, reference_item, _get_item_path(path, index), values)
        else:
            reference_scalar = reference_value if reference_value is not None and is_scalar(reference_value) else None
            _add_value_with_variable(config, key, reference_scalar, path, values)


def _is_relative_path(path: PathValue) -> bool:
    """
    Checks if the path should be made absolute: it is not absolute, it is not relative to the home directory, and
    it does not start with a variable (then, the variable determines if the path is absolute).
    """
    text = path.text
    return not is_absolute_path(text) and not is_home_path(text) and not text.startswith(_VARIABLE_START)


def _normalize_path(path: str) -> str:
    """
    Normalizes the path without accessing the file system. Unlike `os.path.normpath`, the directory separator at the
    end of the path is kept, and it is added if the path ends with the current or parent directory (`.`, `..`).
    """
    normalized_path = os.path.normpath(path)
    separators = os.sep if os.altsep is None else os.sep + os.altsep
    last_component = path[max(path.rfind(separator) for separator in separators) + 1 :]
    if last_component in ("", ".", "..") and not normalized_path.endswith(os.sep):
        normalized_path += os.sep
    return normalized_path


def _make_path_absolute(scalar: ConfigScalar, base_directory: Path) -> ConfigScalar:
    if isinstance(scalar, PathValue) and _is_relative_path(scalar):
        return PathValue(_normalize_path(os.path.join(base_directory, scalar.text)))
    return scalar


def make_paths_absolute(config: ConfigObject, base_directory: Path) -> None:
    """
    Makes the relative paths in the config absolute.

    :param base_directory: the directory the paths are relative to
    """
    for key, value in config.items():
        if is_object(value):
            make_paths_absolute(value, base_directory)
        elif is_object_array(value):
            for item in value:
                make_paths_absolute(item, base_directory)
        elif is_array(value):
            config[key] = [_make_path_absolute(item, base_directory) for item in value]
        else:
            config[key] = _make_path_absolute(value, base_directory)


def get_type_reference(master_config: ConfigObject) -> ConfigObject:
    """
    Creates the config that determines the types of the properties: the master config with resolved variables.
    """
    type_reference = copy.deepcopy(master_config)
    process_variables(type_reference)
    return type_reference


def process_variables(config: ConfigObject, type_reference: ConfigObject | None = None) -> None:
    """
    Resolves the variables in the config, and determines the types of the values that contained them.

    :param type_reference: config that determines the types of the values. The types of the values that are not in it
        are determined from the resolved values.
    :raises ConfigError: if a variable cannot be resolved, or if a resolved value has a wrong type
    """
    values = _ValuesWithVariables()
    _find_values_with_variables(config, type_reference, "", values)

    Resolver(config).resolve()

    for value in values.values:
        scalar = value.container[value.key]

        # the strings with resolved variables can be values of other types, their types have to be determined
        if isinstance(scalar, str):
            if value.reference is None:
                # unknown property: the type is determined from the resolved value
                scalar = parse_scalar(scalar)
            elif not isinstance(value.reference, str):
                scalar = _convert_scalar(parse_scalar(scalar), value.reference, value.path, _VARIABLE_SUBSTITUTION)
            value.container[value.key] = scalar

        # A path that started with a variable was not made absolute when its source was loaded. If the variable did not
        # provide an absolute path, it is too late now, as the directory of the source is not known anymore.
        if value.starts_with_variable and isinstance(scalar, PathValue) and _is_relative_path(scalar):
            raise ConfigError(
                f"Property '{value.path}' is a relative path after the variable substitution: '{to_string(scalar)}'. "
                "A path that starts with a variable has to be absolute after the substitution. Use a variable with an "
                "absolute path, or start the path with './'."
            )

    # the arrays with the types of all items determined from the resolved values
    for items, path in values.arrays:
        for item in items:
            if not _have_same_type(item, items[0]):
                raise _create_different_item_types_error(path, _VARIABLE_SUBSTITUTION, items[0], item)

    # the items of the arrays of objects that are not checked against a type reference have to match each other
    for items, path in values.object_arrays:
        _check_same_structure_of_items(items, path, _VARIABLE_SUBSTITUTION)
