"""Counterpart of `cpp/test/resolver_tests.cpp`."""

import pytest

from common import parse_yaml
from fconfig.errors import ConfigError
from fconfig.resolver import Resolver


def test_single_variable():
    config = parse_yaml("""{
        var: value,
        var_2: "${var}_2"
    }""")

    Resolver(config).resolve()

    assert config.get("var_2", str) == "value_2"


def test_multiple_variables():
    config = parse_yaml("""{
        string: String,
        string2: "${string} composed",
        string4: "${string}${string3}",
        string3: "composed ${string}",
        string5: "${string} ${string}",
        string6: "another ${string} composed"
    }""")

    Resolver(config).resolve()

    assert config.get("string", str) == "String"
    assert config.get("string2", str) == "String composed"
    assert config.get("string3", str) == "composed String"
    assert config.get("string4", str) == "Stringcomposed String"
    assert config.get("string5", str) == "String String"
    assert config.get("string6", str) == "another String composed"


def test_variables_in_array_items():
    config = parse_yaml("""{
        var: value,
        array: [a, "${var}", "${var}_${object.inner_var}"],
        object: {inner_var: inner, inner_array: ["${var_2}", b]},
        var_2: "${var}_2"
    }""")

    Resolver(config).resolve()

    assert config.get("var_2", str) == "value_2"
    assert config.get_array("array", str) == ["a", "value", "value_inner"]
    assert config.get_object("object").get_array("inner_array", str) == ["value_2", "b"]


def test_unresolvable_variable_in_array_item():
    config = parse_yaml('{first: "${array_user}", array: [a, "${first}"], array_user: "${first}"}')

    with pytest.raises(ConfigError) as error:
        Resolver(config).resolve()

    # the unresolved values are listed
    assert "array[1]: ${first}" in str(error.value)


@pytest.mark.parametrize("variable", ["object", "array", "items", "items.a", "array.a", "var.a", "missing"])
def test_variable_referring_to_object_or_array_throws(variable: str):
    config = parse_yaml(
        "{var: value, object: {a: 1}, array: [1, 2], items: [{a: 1}], user: \"${" + variable + "}\"}"
    )

    with pytest.raises(ConfigError):
        Resolver(config).resolve()
