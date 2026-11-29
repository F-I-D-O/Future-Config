"""Counterpart of `cpp/test/bulider_tests.cpp`."""

from collections.abc import Mapping, Sequence
from pathlib import Path

import pytest

from common import TEST_DATA_DIR, parse_yaml
from fconfig.builder import Builder, generate_dependency_config_map, get_class_name, sanitize_key
from fconfig.common import parse_dependency_config_definitions
from fconfig.errors import ConfigError
from fconfig.loading import load_config_for_builder

# expected generated modules
BUILDER_DATA_DIR = Path(__file__).parent / "data" / "builder"

PARENT_CONFIG_YAML = "{parent_config: {var: test_var}}"
PARENT_CONFIG = ("dependency", "ParentConfig")


def check_generated_config(
    output_dir: Path,
    yaml: str,
    expected_file_name: str,
    dependency_config_map: Mapping[str, tuple[str, str]] | None = None,
    main_config_paths: Sequence[str] = (),
    root_object_name: str | None = None,
) -> None:
    """
    Checks that the module generated for the config is the same as the expected module. The module is named by the
    expected file if the name of the root object is not given.
    """
    expected_file = BUILDER_DATA_DIR / expected_file_name
    if root_object_name is None:
        root_object_name = f"{expected_file.stem}_config"

    actual_file = Builder(
        parse_yaml(yaml), output_dir / "config", root_object_name, dependency_config_map, main_config_paths
    ).build_config()

    assert actual_file.read_text(encoding="utf-8") == expected_file.read_text(encoding="utf-8")


def test_one_var(tmp_path: Path):
    check_generated_config(tmp_path, "{var: test_var}", "one_var.py")


def test_array(tmp_path: Path):
    check_generated_config(tmp_path, "{array: [1, 2, 3]}", "array.py")


def test_string_array_in_object(tmp_path: Path):
    check_generated_config(
        tmp_path,
        "{comparison: {experiment_names: ['IH-constraint4min-capacity1', 'IH-constraint4min', 'vga-constraint4min']}}",
        "string_array_in_object.py",
    )


def test_path(tmp_path: Path):
    check_generated_config(tmp_path, "{out_dir: ./results}", "path.py")


def test_path_array(tmp_path: Path):
    check_generated_config(tmp_path, "{files: [./a.txt, ../b.txt]}", "path_array.py")


def test_all_scalar_types(tmp_path: Path):
    check_generated_config(
        tmp_path, "{name: app, port: 8080, ratio: 1.5, debug: false, out_dir: ./results}", "all_scalar_types.py"
    )


def test_scalar_and_array_in_one_object(tmp_path: Path):
    # the members are in the order of the keys in the config
    check_generated_config(tmp_path, "{name: app, tags: [a, b], port: 1}", "mixed.py")


def test_hyphen_in_key(tmp_path: Path):
    check_generated_config(tmp_path, "{test-var: 123}", "hyphen_in_key.py")


def test_keyword_key(tmp_path: Path):
    check_generated_config(tmp_path, "{class: a, import: {from: 1}}", "keyword_key.py")


def test_array_of_objects(tmp_path: Path):
    check_generated_config(
        tmp_path,
        '{array_of_objects: [{property: "object\'s 1 property"}, {property: "object\'s 2 property"}]}',
        "array_of_objects.py",
    )


def test_nested_array_of_objects(tmp_path: Path):
    # The item class is named by the whole path, and the items can contain objects and arrays of objects. A class is
    # defined before the classes that use it.
    check_generated_config(
        tmp_path,
        "{zoo: {animals: [{legs: 4, cage: {size: 2.5}, keepers: [{name: Jane}]}]}}",
        "nested_array_of_objects.py",
    )


def test_empty_object(tmp_path: Path):
    check_generated_config(tmp_path, "{name: app, empty: {}}", "empty_object.py")


def test_parent_config(tmp_path: Path):
    check_generated_config(tmp_path, PARENT_CONFIG_YAML, "dependency_test.py", {"parent_config": PARENT_CONFIG})


def test_nested_parent_config(tmp_path: Path):
    # the dependency is bound to the nested object
    check_generated_config(
        tmp_path,
        "{libraries: {parent_config: {var: test_var}}}",
        "dependency_nested_test.py",
        {"libraries.parent_config": PARENT_CONFIG},
    )


def test_parent_config_key_outside_bind_path(tmp_path: Path):
    # the dependency is bound to a different object than the root parent_config, which is therefore a regular object
    check_generated_config(
        tmp_path,
        PARENT_CONFIG_YAML,
        "dependency_outside_bind_path_test.py",
        {"libraries.parent_config": PARENT_CONFIG},
    )


def test_parent_config_from_definitions(tmp_path: Path):
    # dependency config definition in the format used by the builder tool
    config_definitions = parse_dependency_config_definitions([
        f"{TEST_DATA_DIR / 'binding' / 'dependency.yaml'},libraries.parent_config,parent_lib.config.parent_lib_config"
    ])
    config = load_config_for_builder(config_definitions)

    actual_file = Builder(
        config,
        tmp_path / "config",
        "dependency_from_definitions_test_config",
        generate_dependency_config_map(config_definitions),
    ).build_config()

    # the dependency class name is determined from the name of the dependency config module
    expected_file = BUILDER_DATA_DIR / "dependency_from_definitions_test.py"
    assert actual_file.read_text(encoding="utf-8") == expected_file.read_text(encoding="utf-8")


def test_invalid_dependency_config_definition_throws():
    with pytest.raises(ConfigError, match="<config path>,<key in main config>,<module path>"):
        parse_dependency_config_definitions([f"{TEST_DATA_DIR / 'binding' / 'dependency.yaml'},parent_config"])


def test_root_object_name_sanitize(tmp_path: Path):
    check_generated_config(
        tmp_path, "{var: test_var}", "root_object_name_sanitization.py", root_object_name="test-project-name_config"
    )

    # the name of the module is sanitized too, so that it can be imported
    assert (tmp_path / "config" / "test_project_name_config.py").exists()


def test_main_config_paths(tmp_path: Path):
    check_generated_config(
        tmp_path, "{var: test_var}", "main_config_paths.py", main_config_paths=["data/config.yaml", "data/other.yaml"]
    )


def test_output_directory_is_a_clean_package(tmp_path: Path):
    output_dir = tmp_path / "config"
    output_dir.mkdir()
    (output_dir / "old_config.py").touch()

    Builder(parse_yaml("{var: test_var}"), output_dir, "new_config").build_config()

    assert sorted(path.name for path in output_dir.iterdir()) == ["__init__.py", "new_config.py"]


def test_objects_with_same_key_throw(tmp_path: Path):
    # the classes are named by the keys of the objects
    config = parse_yaml("{server: {network: {port: 1}}, client: {network: {port: 2}}}")

    with pytest.raises(ConfigError, match="'Network'"):
        Builder(config, tmp_path / "config", "same_key_config").build_config()


def test_key_that_is_not_identifier_throws(tmp_path: Path):
    with pytest.raises(ConfigError, match="'1st key'"):
        Builder(parse_yaml("{1st key: 1}"), tmp_path / "config", "invalid_key_config").build_config()


def test_names():
    assert sanitize_key("test-var") == "test_var"
    assert sanitize_key("class") == "class_"
    assert get_class_name("zoo_animals_item") == "ZooAnimalsItem"
    assert get_class_name("test_project_name_config") == "TestProjectNameConfig"
    assert get_class_name("server") == "Server"
    # only the first letters of the words are changed
    assert get_class_name("httpServer_URL") == "HttpServerURL"
