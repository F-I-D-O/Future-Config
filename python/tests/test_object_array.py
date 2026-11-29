"""Counterpart of `cpp/test/object_array_test.cpp`."""

import copy

import pytest

from common import get_error, parse_yaml
from fconfig.config_object import ConfigObject
from fconfig.errors import ConfigError


def get_item(config: ConfigObject, key: str, index: int) -> ConfigObject:
    return config.get_object_array(key)[index]


# parsing and access


def test_parse():
    config = parse_yaml("animals:\n  - animal: bear\n    legs: 4\n  - animal: chicken\n    legs: 2\n")

    animals = config.get_object_array("animals")
    assert len(animals) == 2
    assert animals[0].get("animal", str) == "bear"
    assert animals[0].get("legs", int) == 4
    assert animals[1].get("animal", str) == "chicken"
    assert animals[1].get("legs", int) == 2


def test_parse_nested():
    config = parse_yaml(
        "{zoo: {animals: [{legs: 4, cage: {size: 2.5}, tags: [a, b], keepers: [{name: Jane}, {name: Joe}]}]}}"
    )

    animal = get_item(config.get_object("zoo"), "animals", 0)
    assert animal.get_object("cage").get("size", float) == 2.5
    assert animal.get_array("tags", str) == ["a", "b"]
    assert get_item(animal, "keepers", 1).get("name", str) == "Joe"


def test_parse_error_contains_item_path():
    assert "items[1].a" in get_error(parse_yaml, "{items: [{a: 1}, {a: ~}]}")
    assert "items[1]" in get_error(parse_yaml, "{items: [{a: 1}, 2]}")


def test_access_with_wrong_kind_throws():
    config = parse_yaml("{items: [{a: 1}], numbers: [1, 2], scalar: 1, object: {a: 1}}")

    for key in ["numbers", "scalar", "object"]:
        with pytest.raises(ConfigError):
            config.get_object_array(key)
    with pytest.raises(ConfigError):
        config.get_array("items", int)
    with pytest.raises(ConfigError):
        config.get("items", int)
    with pytest.raises(ConfigError):
        config.get_object("items")


def test_copy_is_independent():
    config = parse_yaml("{items: [{a: 1}]}")
    config_copy = copy.deepcopy(config)
    config_copy.get_object_array("items")[0]["a"] = "changed"

    assert get_item(config, "items", 0).get("a", int) == 1
    assert get_item(config_copy, "items", 0).get("a", str) == "changed"
