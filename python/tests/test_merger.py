"""Counterpart of `cpp/test/merger_test.cpp`."""

import pytest

from common import compare_config_objects, parse_yaml
from fconfig.errors import ConfigError
from fconfig.merger import merge


def test_single_config():
    config = parse_yaml("""{
        key1: value1,
        key2: value2,
        key3: {key4: value4}
    }""")

    merged_config = merge(config)

    compare_config_objects(config, merged_config)


def test_two_configs():
    config1 = parse_yaml("""{
        key1: value1,
        key2: value2,
        key3: {key4: value4}
    }""")
    config2 = parse_yaml("""{
        key1: value1_new,
        key3: {key4: value4_new}
    }""")
    expected_merged_config = parse_yaml("""{
        key1: value1_new,
        key2: value2,
        key3: {key4: value4_new}
    }""")

    merged_config = merge(config1, config2)

    compare_config_objects(expected_merged_config, merged_config)


def test_merged_configs_are_not_changed():
    base = parse_yaml("{key: 1, object: {inner: 1}}")
    overriding = parse_yaml("{object: {inner: 2, array: [1]}}")

    merged_config = merge(base, overriding)
    merged_config.get_object("object")["inner"] = 3
    merged_config.get_object("object")["array"][0] = 3

    compare_config_objects(parse_yaml("{key: 1, object: {inner: 1}}"), base)
    compare_config_objects(parse_yaml("{object: {inner: 2, array: [1]}}"), overriding)


def test_object_over_other_value_throws():
    with pytest.raises(ConfigError, match="'server.port'"):
        merge(parse_yaml("{server: {port: 1}}"), parse_yaml("{server: {port: {a: 1}}}"))
