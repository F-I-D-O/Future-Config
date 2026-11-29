"""Counterpart of `cpp/test/object_array_test.cpp`."""

import copy
from pathlib import Path

import pytest

from common import compare_config_objects, get_error, get_typed_property, parse_yaml
from fconfig.common import CommandLineConfigDefinition, ConfigDefinition, ConfigDefinitionBase, ConfigType
from fconfig.config_object import ConfigObject
from fconfig.config_typing import check_master_types, convert_types, process_variables
from fconfig.errors import ConfigError
from fconfig.loading import load_config, load_config_for_builder
from fconfig.merger import merge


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


# master config: all items have the same keys and types


def test_master_items_with_same_structure():
    config = parse_yaml(
        "{name: x, items: ["
        "{a: 1, b: text, o: {p: ./x}, s: [1, 2], n: [{q: 1}]}, "
        '{a: 2, b: "${name}", o: {p: /y}, s: [3], n: [{q: 2}, {q: 3}]}'
        "]}"
    )

    check_master_types(config, "test")


@pytest.mark.parametrize(
    "yaml",
    [
        # missing and additional keys
        "{items: [{a: 1, b: 2}, {a: 1}]}",
        "{items: [{a: 1}, {a: 1, b: 2}]}",
        # different types
        "{items: [{a: 1}, {a: text}]}",
        "{items: [{a: 1}, {a: 1.5}]}",
        "{items: [{a: 1}, {a: true}]}",
        "{items: [{a: 1}, {a: [1]}]}",
        "{items: [{a: 1}, {a: {b: 1}}]}",
        "{items: [{a: [1]}, {a: [text]}]}",
        # nested objects and arrays of objects
        "{items: [{o: {p: 1}}, {o: {p: text}}]}",
        "{items: [{o: {p: 1}}, {o: {r: 1}}]}",
        "{items: [{n: [{q: 1}]}, {n: [{q: text}]}]}",
        "{items: [{n: [{q: 1}, {q: text}]}]}",
        # array of objects in an object
        "{object: {items: [{a: 1}, {a: text}]}}",
    ],
)
def test_master_items_with_different_structure_throw(yaml: str):
    with pytest.raises(ConfigError):
        check_master_types(parse_yaml(yaml), "test")


def test_master_error_contains_item_path():
    config = parse_yaml("{items: [{o: {p: 1}}, {o: {p: 1}}, {o: {p: text}}]}")

    message = get_error(check_master_types, config, "test source")

    assert "items[2].o.p" in message
    assert "test source" in message


def test_master_items_are_checked_after_variable_substitution():
    # the type of a value with a variable is known only after the variable is resolved
    config = parse_yaml('{name: x, port: 1, items: [{a: "${port}"}, {a: "${name}"}]}')
    check_master_types(config, "test")
    with pytest.raises(ConfigError):
        process_variables(config)

    correct_config = parse_yaml('{port: 1, items: [{a: "${port}"}, {a: 2}]}')
    process_variables(correct_config)
    assert get_item(correct_config, "items", 0).get("a", int) == 1


# other sources: the items are converted to the types of the first item in the master config


def test_convert_items():
    type_reference = parse_yaml("{items: [{name: a, ratio: 1.5, dir: /opt, o: {p: text}, n: [{q: 1.5}]}]}")
    config = parse_yaml(
        "{items: ["
        "{name: 1, ratio: 2, dir: data, o: {p: true}, n: [{q: 1}, {q: 2}]}, "
        "{name: b, ratio: 0.5, dir: /x, o: {p: y}, n: [{q: 3}], extra: 5}"
        "]}"
    )

    convert_types(config, type_reference, "test")

    first = get_item(config, "items", 0)
    assert get_typed_property(first, "name") == "string 1"
    assert get_typed_property(first, "ratio") == "float 2.0"
    assert get_typed_property(first, "dir") == "path data"
    assert get_typed_property(first.get_object("o"), "p") == "string true"
    assert get_typed_property(get_item(first, "n", 1), "q") == "float 2.0"
    # the keys that are not in the master config keep their types
    assert get_item(config, "items", 1).get("extra", int) == 5


def test_convert_item_with_missing_key_throws():
    type_reference = parse_yaml("{items: [{name: a, o: {p: 1, r: 2}, n: [{q: 1, s: 2}]}]}")

    missing_key = parse_yaml(
        "{items: [{name: a, o: {p: 1, r: 2}, n: [{q: 1, s: 2}]}, {o: {p: 1, r: 2}, n: [{q: 1, s: 2}]}]}"
    )
    message = get_error(convert_types, missing_key, type_reference, "test source")
    assert "'items[1]'" in message
    assert "'name'" in message
    assert "test source" in message

    # keys of the nested objects
    missing_nested_key = parse_yaml("{items: [{name: a, o: {p: 1}, n: [{q: 1, s: 2}]}]}")
    message = get_error(convert_types, missing_nested_key, type_reference, "test")
    assert "'items[0].o'" in message
    assert "'r'" in message

    # keys of the items of the nested arrays of objects
    missing_nested_item_key = parse_yaml("{items: [{name: a, o: {p: 1, r: 2}, n: [{q: 1, s: 2}, {q: 1}]}]}")
    message = get_error(convert_types, missing_nested_item_key, type_reference, "test")
    assert "'items[0].n[1]'" in message
    assert "'s'" in message


@pytest.mark.parametrize(
    "yaml",
    [
        "{items: 1}",
        "{items: [1, 2]}",
        "{items: {a: 1}}",
        "{items: [{a: text}]}",
        "{numbers: [{a: 1}]}",
        "{object: [{a: 1}]}",
        "{scalar: [{a: 1}]}",
    ],
)
def test_convert_wrong_kind_throws(yaml: str):
    type_reference = parse_yaml("{items: [{a: 1}], numbers: [1], object: {a: 1}, scalar: 1}")

    with pytest.raises(ConfigError):
        convert_types(parse_yaml(yaml), type_reference, "test")


# merging


def test_later_array_replaces_the_whole_array():
    base = parse_yaml("{items: [{a: 1}, {a: 2}, {a: 3}], other: 1}")
    overriding = parse_yaml("{items: [{a: 9}]}")

    merged = merge(base, overriding)

    compare_config_objects(parse_yaml("{items: [{a: 9}], other: 1}"), merged)


# whole loading

ZOO_MASTER_YAML = """\
name: zoo
base_legs: 4
animals:
  - animal: bear
    legs: "${base_legs}"
    label: ${name}-bear
    photo: ./bear.png
  - animal: chicken
    legs: 2
    label: ${name}-chicken
    photo: ./chicken.png
"""


def write_config(directory: Path, file_name: str, content: str) -> Path:
    path = directory / file_name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    return path


def load(directory: Path, master_yaml: str, local_yaml: str = "", arguments: list[str] | None = None) -> ConfigObject:
    """Loads the master config, the local config (if not empty), and the command line arguments (if given)."""
    config_definitions: list[ConfigDefinitionBase] = [
        ConfigDefinition(write_config(directory, "master.yaml", master_yaml))
    ]
    if local_yaml:
        config_definitions.append(
            ConfigDefinition(write_config(directory, "local/local.yaml", local_yaml), ConfigType.LOCAL)
        )
    if arguments:
        config_definitions.append(CommandLineConfigDefinition(["program_name", *arguments]))
    return load_config(config_definitions)


def test_loading_master_only(tmp_path: Path):
    config = load(tmp_path, ZOO_MASTER_YAML)

    animals = config.get_object_array("animals")
    assert len(animals) == 2
    # the variables in the items are resolved, and the type is determined from the resolved value
    assert animals[0].get("legs", int) == 4
    assert animals[0].get("label", str) == "zoo-bear"
    assert animals[1].get("label", str) == "zoo-chicken"
    # the relative paths in the items are made absolute
    assert animals[0].get("photo", Path) == tmp_path.resolve() / "bear.png"


def test_loading_local_array_replaces_master_array(tmp_path: Path):
    config = load(
        tmp_path,
        ZOO_MASTER_YAML,
        "name: local_zoo\n"
        "animals:\n"
        "  - animal: 8\n"
        '    legs: "${base_legs}"\n'
        "    label: ${name}-spider\n"
        "    photo: spider.png\n",
    )

    animals = config.get_object_array("animals")
    assert len(animals) == 1
    # the values are converted to the types of the first item in the master config
    assert animals[0].get("animal", str) == "8"
    assert animals[0].get("legs", int) == 4
    assert animals[0].get("label", str) == "local_zoo-spider"
    assert animals[0].get("photo", Path) == tmp_path.resolve() / "local" / "spider.png"


def test_loading_local_item_with_missing_key_throws(tmp_path: Path):
    message = get_error(load, tmp_path, ZOO_MASTER_YAML, "animals:\n  - animal: spider\n    legs: 8\n    label: x\n")

    assert "'animals[0]'" in message
    assert "'photo'" in message
    assert "local.yaml" in message


def test_loading_local_item_with_wrong_type_throws(tmp_path: Path):
    item_end = "    label: x\n    photo: ./x.png\n"

    message = get_error(load, tmp_path, ZOO_MASTER_YAML, "animals:\n  - animal: spider\n    legs: many\n" + item_end)
    assert "'animals[0].legs'" in message

    # the value with a variable is converted after the variable is resolved
    message = get_error(
        load, tmp_path, ZOO_MASTER_YAML, 'animals:\n  - animal: spider\n    legs: "${name}"\n' + item_end
    )
    assert "'animals[0].legs'" in message

    for local_yaml in ["animals: [1, 2]\n", "animals: text\n"]:
        with pytest.raises(ConfigError):
            load(tmp_path, ZOO_MASTER_YAML, local_yaml)


def test_loading_keys_in_items_are_not_command_line_arguments(tmp_path: Path):
    master_yaml = "legs: 1\nanimals:\n  - animal: bear\n    legs: 4\n"

    # the key in the items does not make the key in the root object ambiguous
    config = load(tmp_path, master_yaml, arguments=["--legs", "5"])
    assert config.get("legs", int) == 5
    assert get_item(config, "animals", 0).get("legs", int) == 4

    # the keys that are only in the items are unknown arguments
    with pytest.raises(ConfigError):
        load(tmp_path, master_yaml, arguments=["--animal", "wolf"])

    # an array of objects cannot be set from the command line
    with pytest.raises(ConfigError):
        load(tmp_path, master_yaml, arguments=["--animals", "wolf"])


def test_loading_dependency_variables_in_items_follow_bind_path(tmp_path: Path):
    config = load_config([
        ConfigDefinition(
            write_config(
                tmp_path, "dependency.yaml", 'name: lib\nitems:\n  - label: ${name}-1\n    tags: ["${name}", fixed]\n'
            ),
            ConfigType.DEPENDENCY,
            "libraries.dep",
        ),
        ConfigDefinition(write_config(tmp_path, "master.yaml", "name: app\nlibraries:\n  dep:\n    name: client\n")),
    ])

    item = get_item(config.get_object("libraries").get_object("dep"), "items", 0)
    assert item.get("label", str) == "client-1"
    assert item.get_array("tags", str) == ["client", "fixed"]


def test_loading_builder_config(tmp_path: Path):
    config = load_config_for_builder([ConfigDefinition(write_config(tmp_path, "master.yaml", ZOO_MASTER_YAML))])

    animals = config.get_object_array("animals")
    assert len(animals) == 2
    assert animals[0].get("legs", int) == 4
    assert animals[0].get("label", str) == "zoo-bear"


def test_loading_master_items_with_different_structure_throw(tmp_path: Path):
    with pytest.raises(ConfigError):
        load(tmp_path, "animals:\n  - animal: bear\n    legs: 4\n  - animal: snake\n")
    with pytest.raises(ConfigError):
        load(tmp_path, 'n: x\np: 1\nitems:\n  - a: "${p}"\n  - a: "${n}"\n')
