"""Counterpart of `cpp/test/typing_test.cpp`."""

from pathlib import Path

import pytest

from common import get_typed_property, get_typed_scalar, get_typed_value, parse_yaml
from fconfig.errors import ConfigError

# types of the values in YAML


def test_integers():
    assert get_typed_value("8080") == "int 8080"
    assert get_typed_value("-3") == "int -3"
    assert get_typed_value("+3") == "int 3"
    assert get_typed_value("0x1F") == "int 31"
    assert get_typed_value("0o17") == "int 15"
    assert get_typed_value("9223372036854775807") == "int 9223372036854775807"


def test_floats():
    assert get_typed_value("1.5") == "float 1.5"
    assert get_typed_value("-0.25") == "float -0.25"
    assert get_typed_value(".5") == "float 0.5"
    assert get_typed_value("1.") == "float 1.0"
    assert get_typed_value("2.0") == "float 2.0"
    assert get_typed_value("1e5") == "float 1e+05"
    # the text representation of a float is read back as a float
    assert get_typed_value("1e+05") == "float 1e+05"
    assert get_typed_value(".inf") == "float .inf"
    assert get_typed_value("-.inf") == "float -.inf"
    assert get_typed_value(".nan") == "float .nan"


def test_booleans():
    assert get_typed_value("true") == "bool true"
    assert get_typed_value("True") == "bool true"
    assert get_typed_value("TRUE") == "bool true"
    assert get_typed_value("false") == "bool false"
    assert get_typed_value("False") == "bool false"


def test_strings():
    assert get_typed_value("hello") == "string hello"
    assert get_typed_value("hello world") == "string hello world"
    assert get_typed_value('""') == "string "

    # values that look like other types in other YAML versions or other languages
    assert get_typed_value("yes") == "string yes"
    assert get_typed_value("on") == "string on"
    assert get_typed_value("1_000") == "string 1_000"
    assert get_typed_value("2026-11-27") == "string 2026-11-27"

    # values with variables
    assert get_typed_value("${port}") == "string ${port}"
    assert get_typed_value('"${name}-x"') == "string ${name}-x"


def test_quoted_values_are_strings():
    assert get_typed_value('"8080"') == "string 8080"
    assert get_typed_value("'8080'") == "string 8080"
    assert get_typed_value('"true"') == "string true"
    assert get_typed_value("'1.5'") == "string 1.5"


def test_tagged_values():
    assert get_typed_value("!!str 8080") == "string 8080"
    assert get_typed_value("!!str true") == "string true"
    assert get_typed_value("!!float 3") == "float 3.0"


def test_arrays():
    config = parse_yaml("{ints: [1, 2], floats: [1.5, 2.5], strings: [a, b], bools: [true, false]}")

    assert config.get_array("ints", int) == [1, 2]
    assert config.get_array("floats", float) == [1.5, 2.5]
    assert config.get_array("strings", str) == ["a", "b"]
    assert config.get_array("bools", bool) == [True, False]


@pytest.mark.parametrize(
    "yaml",
    [
        # null values
        "key: ~\n",
        "key: null\n",
        "key:\n",
        "object:\n  key: ~\n",
        "key: [1, ~]\n",
        # empty arrays, arrays of arrays, and arrays mixing scalar values with objects
        "key: []\n",
        "key: [[1, 2]]\n",
        "key: [{a: 1}, 2]\n",
        "key: [1, {a: 1}]\n",
        "key: [{a: 1}, [1, 2]]\n",
        "key: [{a: [[1]]}]\n",
        # not a valid YAML document
        "key: [1, 2\n",
        # the root node is not a map
        "- 1\n- 2\n",
        "text\n",
    ],
)
def test_unsupported_values_throw(yaml: str):
    with pytest.raises(ConfigError):
        parse_yaml(yaml)


def test_error_contains_property_path():
    with pytest.raises(ConfigError, match="object.inner.key"):
        parse_yaml("object:\n  inner:\n    key: ~\n")


# paths


def test_paths():
    # absolute paths
    assert get_typed_value("/opt/app") == "path /opt/app"
    assert get_typed_value("/") == "path /"
    assert get_typed_value("C:/data/in.csv") == "path C:/data/in.csv"
    assert get_typed_value("C:\\data\\in.csv") == "path C:\\data\\in.csv"
    assert get_typed_value("\\\\server\\share") == "path \\\\server\\share"

    # paths relative to the current or parent directory
    assert get_typed_value("./results") == "path ./results"
    assert get_typed_value("../shared/data.csv") == "path ../shared/data.csv"
    assert get_typed_value(".\\results") == "path .\\results"
    assert get_typed_value(".") == "path ."
    assert get_typed_value("..") == "path .."

    # paths relative to the home directory
    assert get_typed_value("~/data") == "path ~/data"

    # paths with spaces
    assert get_typed_value("./my results/out.csv") == "path ./my results/out.csv"


def test_values_that_are_not_paths():
    assert get_typed_value("logs/app.log") == "string logs/app.log"
    assert get_typed_value("text/plain") == "string text/plain"
    assert get_typed_value("1/2") == "string 1/2"
    assert get_typed_value("11/27/2026") == "string 11/27/2026"
    assert get_typed_value("http://example.com/a") == "string http://example.com/a"
    assert get_typed_value("config.yaml") == "string config.yaml"
    assert get_typed_value("example.com") == "string example.com"
    assert get_typed_value(".hidden") == "string .hidden"
    assert get_typed_value("...") == "string ..."
    assert get_typed_value("a:b") == "string a:b"
    assert get_typed_value('"C:"') == "string C:"
    assert get_typed_value("~user") == "string ~user"


def test_path_tags():
    # the !path tag makes a path from any string
    assert get_typed_value("!path logs/app.log") == "path logs/app.log"
    assert get_typed_value("!path results") == "path results"


def test_quoted_paths():
    # the quoted and plain strings cannot be distinguished
    assert get_typed_value('"./results"') == "path ./results"


def test_path_arrays():
    config = parse_yaml("{files: [./a.txt, /opt/b.txt]}")

    assert config.get_array("files", Path) == [Path("./a.txt"), Path("/opt/b.txt")]


def test_get_path():
    config = parse_yaml("{out_dir: ./results, name: text}")

    assert config.get("out_dir", Path) == Path("./results")
    with pytest.raises(ConfigError):
        config.get("out_dir", str)
    with pytest.raises(ConfigError):
        config.get("name", Path)


# types of the values given as text


def test_parse_scalar():
    assert get_typed_scalar("5") == "int 5"
    assert get_typed_scalar("-5") == "int -5"
    assert get_typed_scalar("1.5") == "float 1.5"
    assert get_typed_scalar("true") == "bool true"
    assert get_typed_scalar("hello") == "string hello"
    assert get_typed_scalar("") == "string "
    assert get_typed_scalar("./results") == "path ./results"
    assert get_typed_scalar("/opt/my app") == "path /opt/my app"
    assert get_typed_scalar("logs/app.log") == "string logs/app.log"


def test_parse_scalar_text_with_yaml_syntax():
    # texts that would not be scalars, or would be different scalars, if they were parsed as YAML documents
    assert get_typed_scalar("hello world") == "string hello world"
    assert get_typed_scalar("5 #comment") == "string 5 #comment"
    assert get_typed_scalar("a: b") == "string a: b"
    assert get_typed_scalar("a:b") == "string a:b"
    assert get_typed_scalar("[1,2]") == "string [1,2]"
    assert get_typed_scalar("{a}") == "string {a}"
    assert get_typed_scalar("[1") == "string [1"
    # a path relative to the home directory
    assert get_typed_scalar("~") == "path ~"
    assert get_typed_scalar("null") == "string null"
    assert get_typed_scalar("*alias") == "string *alias"
    assert get_typed_scalar("&anchor") == "string &anchor"
    assert get_typed_scalar("!tag") == "string !tag"
    assert get_typed_scalar("#5") == "string #5"
    assert get_typed_scalar('"5"') == 'string "5"'
    assert get_typed_scalar("${var}") == "string ${var}"
    assert get_typed_scalar("--") == "string --"
    assert get_typed_scalar("-") == "string -"
    assert get_typed_scalar("%x") == "string %x"
    assert get_typed_scalar("|") == "string |"
    assert get_typed_scalar(">") == "string >"
    assert get_typed_scalar("@x") == "string @x"


# reading the values


def test_get_matching_types():
    config = parse_yaml("{integer: 42, float: 1.5, boolean: true, string: text}")

    assert config.get("integer", int) == 42
    assert config.get("float", float) == 1.5
    assert config.get("boolean", bool) is True
    assert config.get("string", str) == "text"

    # integers can be read as floating point numbers
    value = config.get("integer", float)
    assert value == 42.0
    assert type(value) is float


def test_get_different_type_throws():
    config = parse_yaml(
        '{integer: 42, float: 1.5, boolean: true, string: text, number_string: "42", array: [1, 2], object: {a: 1}}'
    )

    for key, value_type in [
        ("float", int),
        ("string", int),
        ("boolean", int),
        ("integer", bool),
        ("string", bool),
        ("string", float),
        # a boolean is not a number, although bool is a subclass of int in Python
        ("boolean", float),
        ("integer", str),
        ("boolean", str),
        ("string", Path),
        # no conversion from text
        ("number_string", int),
        # not scalars
        ("array", int),
        ("object", int),
    ]:
        with pytest.raises(ConfigError):
            config.get(key, value_type)

    with pytest.raises(ConfigError):
        config.get_array("integer", int)
    with pytest.raises(ConfigError):
        config.get_array("array", str)


def test_get_error_contains_key_and_types():
    config = parse_yaml("{port: text}")
    with pytest.raises(ConfigError) as error:
        config.get("port", int)
    message = str(error.value)
    assert "port" in message
    assert "string" in message
    assert "int" in message


def test_get_unsupported_type_throws():
    config = parse_yaml("{port: 1}")
    with pytest.raises(TypeError):
        config.get("port", list)
