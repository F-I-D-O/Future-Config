"""Helpers shared by the tests, the counterpart of `cpp/test/common.h`."""

from pathlib import Path

import pytest

from fconfig.config_object import ConfigObject, get_type_name, is_array, is_object, is_object_array, to_string
from fconfig.errors import ConfigError
from fconfig.parser import parse, parse_scalar

# config files shared with the C++ tests
TEST_DATA_DIR = Path(__file__).parents[2] / "test-data"


def parse_yaml(yaml_content: str) -> ConfigObject:
    """Creates a config object from a YAML string."""
    return parse(yaml_content)


def get_typed_value(yaml_value: str) -> str:
    """Type name and text representation of the value of the `key` property in a YAML document with one property."""
    return get_typed_property(parse_yaml(f"key: {yaml_value}\n"), "key")


def get_typed_property(config: ConfigObject, key: str) -> str:
    """Type name and text representation of the scalar property."""
    scalar = config[key]
    return f"{get_type_name(scalar)} {to_string(scalar)}"


def get_typed_scalar(text: str) -> str:
    scalar = parse_scalar(text)
    return f"{get_type_name(scalar)} {to_string(scalar)}"


def get_typed_items(config: ConfigObject, key: str) -> list[str]:
    """Type names and text representations of the items of the array property."""
    return [f"{get_type_name(item)} {to_string(item)}" for item in config[key]]


def compare_config_objects(expected: ConfigObject, actual: ConfigObject) -> None:
    """Checks that the config objects are the same, including the types of the values."""
    assert len(expected) == len(actual)

    for key, value in expected.items():
        assert key in actual
        actual_value = actual[key]

        if is_object(value):
            assert is_object(actual_value), key
            compare_config_objects(value, actual_value)
        elif is_object_array(value):
            assert is_object_array(actual_value), key
            assert len(value) == len(actual_value), key
            for expected_item, actual_item in zip(value, actual_value):
                compare_config_objects(expected_item, actual_item)
        elif is_array(value):
            assert is_array(actual_value), key
            assert get_typed_items(expected, key) == get_typed_items(actual, key), key
        else:
            assert get_typed_property(expected, key) == get_typed_property(actual, key), key


def get_error(function, *arguments) -> str:
    """Message of the `ConfigError` raised by the function."""
    with pytest.raises(ConfigError) as error:
        function(*arguments)
    return str(error.value)
