"""Counterpart of `cpp/test/binding_test.cpp`."""

import pytest

from common import compare_config_objects, parse_yaml
from fconfig.binding import bind_config, get_bound_object, rebase_variables
from fconfig.errors import ConfigError
from fconfig.resolver import add_prefix_to_variables

HIERARCHY_YAML = "{key: 1, object: {inner_object: {inner_key: 2}, scalar: 3}}"

# bind_config


def test_bind_config_to_root():
    config = parse_yaml("{key: value}")

    bound_config = bind_config(config, "")

    compare_config_objects(config, bound_config)


def test_bind_config_to_object():
    config = parse_yaml("{key: value}")

    bound_config = bind_config(config, "object")

    compare_config_objects(parse_yaml("{object: {key: value}}"), bound_config)


def test_bind_config_to_nested_object():
    config = parse_yaml("{key: value, inner: {inner_key: inner_value}}")

    bound_config = bind_config(config, "object.nested.deep")

    expected = parse_yaml("{object: {nested: {deep: {key: value, inner: {inner_key: inner_value}}}}}")
    compare_config_objects(expected, bound_config)


# get_bound_object


def test_get_bound_object_root():
    hierarchy_config = parse_yaml(HIERARCHY_YAML)

    assert get_bound_object(hierarchy_config, "", "test source") is hierarchy_config


def test_get_bound_object_nested():
    bound_object = get_bound_object(parse_yaml(HIERARCHY_YAML), "object.inner_object", "test source")

    compare_config_objects(parse_yaml("{inner_key: 2}"), bound_object)


# the path is not searched in the hierarchy, it has to start in the root object
@pytest.mark.parametrize("bind_path", ["missing", "object.missing", "inner_object"])
def test_get_bound_object_missing_path_throws(bind_path: str):
    with pytest.raises(ConfigError):
        get_bound_object(parse_yaml(HIERARCHY_YAML), bind_path, "test source")


@pytest.mark.parametrize("bind_path", ["key", "object.scalar", "object.scalar.deeper"])
def test_get_bound_object_scalar_in_path_throws(bind_path: str):
    with pytest.raises(ConfigError):
        get_bound_object(parse_yaml(HIERARCHY_YAML), bind_path, "test source")


# variables in dependency configs


def test_add_prefix_to_variables():
    assert add_prefix_to_variables("${key}", "object") == "${object.key}"
    assert (
        add_prefix_to_variables("a ${key} b ${inner.key}${key}", "object.inner_object")
        == "a ${object.inner_object.key} b ${object.inner_object.inner.key}${object.inner_object.key}"
    )
    assert add_prefix_to_variables("no variables: $key {key}", "object") == "no variables: $key {key}"
    assert add_prefix_to_variables("", "object") == ""


def test_rebase_variables():
    config = parse_yaml(
        '{name: lib, label: "${name}-label", dir: !path "${name}/out", tags: ["${name}", fixed], number: 1, '
        'object: {inner: "${object.other}"}, items: [{a: "${name}"}]}'
    )

    rebase_variables(config, "libraries.dep")

    expected = parse_yaml(
        '{name: lib, label: "${libraries.dep.name}-label", dir: !path "${libraries.dep.name}/out", '
        'tags: ["${libraries.dep.name}", fixed], number: 1, object: {inner: "${libraries.dep.object.other}"}, '
        'items: [{a: "${libraries.dep.name}"}]}'
    )
    compare_config_objects(expected, config)


def test_rebase_variables_to_root():
    config = parse_yaml('{name: lib, label: "${name}-label"}')

    rebase_variables(config, "")

    compare_config_objects(parse_yaml('{name: lib, label: "${name}-label"}'), config)
