"""Counterpart of `cpp/test/command_line_parser_test.cpp`."""

from collections.abc import Sequence

import pytest

from common import compare_config_objects, parse_yaml
from fconfig.command_line_parser import parse_command_line
from fconfig.config_object import ConfigObject
from fconfig.errors import ConfigError

MASTER_YAML = """{
    flag: false,
    enabled_flag: true,
    number: 1,
    name: test,
    list: [1, 2],
    object: {nested_flag: false}
}"""


def parse_arguments(
    arguments: list[str], master_config: ConfigObject | None = None, allowed_arguments: Sequence[str] = ()
) -> ConfigObject:
    if master_config is None:
        master_config = parse_yaml(MASTER_YAML)
    # the first argument is the program name
    return parse_command_line(["program_name", *arguments], master_config, allowed_arguments)


def test_key_with_value():
    config = parse_arguments(["--number", "5"])

    compare_config_objects(parse_yaml("{number: 5}"), config)


def test_switch_as_last_argument():
    config = parse_arguments(["--number", "5", "--flag"])

    compare_config_objects(parse_yaml("{number: 5, flag: true}"), config)
    assert config.get("flag", bool) is True


def test_switch_followed_by_another_key():
    config = parse_arguments(["--flag", "--number", "5"])

    compare_config_objects(parse_yaml("{flag: true, number: 5}"), config)


def test_multiple_switches():
    config = parse_arguments(["--flag", "--enabled_flag"])

    compare_config_objects(parse_yaml("{flag: true, enabled_flag: true}"), config)


def test_nested_switch():
    config = parse_arguments(["--nested_flag"])

    compare_config_objects(parse_yaml("{object: {nested_flag: true}}"), config)


def test_boolean_with_explicit_value():
    config = parse_arguments(["--enabled_flag", "false", "--flag", "true"])

    compare_config_objects(parse_yaml("{enabled_flag: false, flag: true}"), config)


@pytest.mark.parametrize("arguments", [["--number"], ["--name", "--flag"], ["--list"], ["--object"]])
def test_switch_for_non_boolean_property_throws(arguments: list[str]):
    with pytest.raises(ConfigError):
        parse_arguments(arguments)


def test_unknown_argument_throws():
    with pytest.raises(ConfigError):
        parse_arguments(["--unknown", "--flag"])
    with pytest.raises(ConfigError):
        parse_arguments(["--flag", "--unknown", "value"])
    # allowing one argument does not allow the others
    with pytest.raises(ConfigError):
        parse_arguments(["--unknown"], allowed_arguments=["local_config"])


def test_default_allowed_arguments_are_skipped():
    config = parse_arguments(["--help", "--flag", "--version"])

    compare_config_objects(parse_yaml("{flag: true}"), config)


def test_allowed_arguments_are_skipped():
    # allowed arguments are skipped together with their values, the default allowed arguments are still allowed
    config = parse_arguments(
        ["--local_config", "path/to/config.yaml", "--number", "5", "--dry_run", "--help"],
        allowed_arguments=["local_config", "dry_run"],
    )

    compare_config_objects(parse_yaml("{number: 5}"), config)


def test_positional_arguments_are_ignored():
    config = parse_arguments(["positional", "--number", "5", "-s", "another"])

    compare_config_objects(parse_yaml("{number: 5}"), config)


def test_ambiguous_key_throws():
    ambiguous_config = parse_yaml("""{
        key: 1,
        unique: 2,
        object: {key: 3, other_object: {deep: 4}},
        another_object: {deep: 5}
    }""")

    with pytest.raises(ConfigError, match="key, object.key"):
        parse_arguments(["--key", "5"], ambiguous_config)
    with pytest.raises(ConfigError):
        parse_arguments(["--deep", "5"], ambiguous_config)
    # ambiguous keys cannot be allowed
    with pytest.raises(ConfigError):
        parse_arguments(["--key", "5"], ambiguous_config, ["key"])

    # unique keys in the same config still work
    config = parse_arguments(["--unique", "7"], ambiguous_config)
    compare_config_objects(parse_yaml("{unique: 7}"), config)
