"""Counterpart of `cpp/test/typing_test.cpp`."""

from pathlib import Path

import pytest

from common import (
    compare_config_objects,
    get_error,
    get_typed_items,
    get_typed_property,
    get_typed_scalar,
    get_typed_value,
    parse_yaml,
)
from fconfig.common import CommandLineConfigDefinition, ConfigDefinition, ConfigDefinitionBase, ConfigType
from fconfig.config_object import ConfigObject, float_to_string
from fconfig.config_typing import (
    check_master_types,
    convert_types,
    get_type_reference,
    make_paths_absolute,
    process_variables,
)
from fconfig.errors import ConfigError
from fconfig.loading import load_config, load_config_for_builder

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


def test_float_text_is_the_same_as_in_cpp():
    # the texts were produced by std::to_chars, which is used by the C++ implementation
    for value, text in [
        (0.0, "0.0"),
        (-0.0, "-0.0"),
        (10000.0, "10000.0"),
        (100000.0, "1e+05"),
        (120000.0, "120000.0"),
        (1200000.0, "1200000.0"),
        (1234567.0, "1234567.0"),
        (1.5e10, "1.5e+10"),
        (9.223372036854776e18, "9223372036854775808.0"),
        (1.2345678901234567e20, "123456789012345667584.0"),
        (1e22, "1e+22"),
        (1.7976931348623157e308, "1.7976931348623157e+308"),
        (5e-324, "5e-324"),
        (0.001, "0.001"),
        (0.0001, "1e-04"),
        (0.00012, "0.00012"),
        (0.000123456, "0.000123456"),
        (1e-7, "1e-07"),
        (2.5e-5, "2.5e-05"),
    ]:
        assert float_to_string(value) == text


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


def test_convert_string_to_path():
    type_reference = parse_yaml("{out_dir: /opt/out, files: [/opt/a], name: text}")
    config = parse_yaml("{out_dir: results, files: [a.txt, sub/b.txt], name: ./relative}")

    convert_types(config, type_reference, "test source")

    # strings given for the path properties are paths, even without a form of a path
    assert get_typed_property(config, "out_dir") == "path results"
    assert config.get_array("files", Path) == [Path("a.txt"), Path("sub/b.txt")]
    # paths given for the string properties are strings
    assert get_typed_property(config, "name") == "string ./relative"


@pytest.mark.parametrize("value", ["5", "1.5", "true"])
def test_convert_other_types_to_path_throws(value: str):
    type_reference = parse_yaml("{out_dir: /opt/out}")
    config = parse_yaml("{out_dir: " + value + "}")

    with pytest.raises(ConfigError):
        convert_types(config, type_reference, "test source")


def test_variables_in_paths():
    config = parse_yaml(
        '{name: app, data_dir: /opt/data, in_path: "./in/${name}", from_variable: "${data_dir}/out", '
        'tagged: !path "${data_dir}/out", text: "${name}/out"}'
    )

    process_variables(config)

    # a path with a variable stays a path
    assert get_typed_property(config, "in_path") == "path ./in/app"
    assert get_typed_property(config, "tagged") == "path /opt/data/out"
    # the type of a string with a variable is determined from the resolved value
    assert get_typed_property(config, "from_variable") == "path /opt/data/out"
    assert get_typed_property(config, "text") == "string app/out"


def test_path_starting_with_variable_has_to_be_absolute():
    # the variable does not provide an absolute path
    config = parse_yaml('{name: app, tagged: !path "${name}/out"}')
    with pytest.raises(ConfigError):
        process_variables(config)

    config = parse_yaml('{relative_dir: !path data, out: "${relative_dir}/out"}')
    type_reference = parse_yaml("{relative_dir: /opt/data, out: /opt/out}")
    with pytest.raises(ConfigError):
        process_variables(config, type_reference)

    # paths relative to the home directory are accepted
    config = parse_yaml('{home_dir: ~/data, out: "${home_dir}/out"}')
    process_variables(config)
    assert get_typed_property(config, "out") == "path ~/data/out"


def test_make_paths_absolute():
    config = parse_yaml(
        "{current: ./results, parent: ../shared/data.csv, bare: !path logs/app.log, dot: ., "
        'absolute: /opt/app, windows: C:/data, home: ~/data, variable: !path "${dir}/out", '
        'inner_variable: "./out/${name}", array: [./a.txt, /opt/b.txt], object: {nested: ./nested}, '
        "text: plain, number: 5}"
    )

    make_paths_absolute(config, Path("/base/dir"))

    # Relative paths. The paths are compared as paths, not as texts: the normalization converts the directory
    # separators to the separators preferred by the platform.
    assert config.get("current", Path) == Path("/base/dir/results")
    assert config.get("parent", Path) == Path("/base/shared/data.csv")
    assert config.get("bare", Path) == Path("/base/dir/logs/app.log")
    assert config.get("dot", Path) == Path("/base/dir/")
    assert config.get("inner_variable", Path) == Path("/base/dir/out/${name}")
    assert config.get_object("object").get("nested", Path) == Path("/base/dir/nested")
    assert config.get_array("array", Path) == [Path("/base/dir/a.txt"), Path("/opt/b.txt")]

    # the directory separator at the end is kept, so a file name can be appended to the path using a variable
    assert get_typed_property(config, "dot").endswith(("dir/", "dir\\"))

    # paths that are not changed
    assert get_typed_property(config, "absolute") == "path /opt/app"
    assert get_typed_property(config, "windows") == "path C:/data"
    assert get_typed_property(config, "home") == "path ~/data"
    assert get_typed_property(config, "variable") == "path ${dir}/out"

    # other values
    assert get_typed_property(config, "text") == "string plain"
    assert get_typed_property(config, "number") == "int 5"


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


# conversion to the types determined by the master config

MASTER_YAML = """
name: app
port: 8080
ratio: 1.5
debug: false
tags: [a, b]
limits: [1, 2]
server:
  host: localhost
  timeout: 10
port_copy: ${port}
url: "http://${server.host}:${port}"
"""


def convert_to_master_types(yaml: str):
    """Converts the config to the types of the master config."""
    config = parse_yaml(yaml)
    convert_types(config, get_type_reference(parse_yaml(MASTER_YAML)), "test source")
    return config


def test_type_reference_resolves_variables():
    type_reference = get_type_reference(parse_yaml(MASTER_YAML))

    # the type of a value with variables is determined from the resolved value
    assert get_typed_property(type_reference, "port_copy") == "int 8080"
    assert get_typed_property(type_reference, "url") == "string http://localhost:8080"
    assert get_typed_property(type_reference, "port") == "int 8080"


def test_type_reference_does_not_change_master_config():
    master_config = parse_yaml(MASTER_YAML)

    get_type_reference(master_config)

    assert get_typed_property(master_config, "port_copy") == "string ${port}"


def test_convert_same_types():
    yaml = "{name: other, port: 1, ratio: 2.5, debug: true, tags: [x], limits: [5], server: {timeout: 3}}"

    compare_config_objects(parse_yaml(yaml), convert_to_master_types(yaml))


def test_convert_any_scalar_to_string():
    config = convert_to_master_types("{name: 123, tags: [1, true, 2.5, text]}")

    assert get_typed_property(config, "name") == "string 123"
    assert config.get_array("tags", str) == ["1", "true", "2.5", "text"]


def test_convert_int_to_float():
    config = convert_to_master_types("{ratio: 2}")

    assert get_typed_property(config, "ratio") == "float 2.0"


def test_convert_unknown_property_keeps_type():
    config = convert_to_master_types("{extra: 5, extra_object: {port: text}, server: {extra: true}}")

    assert get_typed_property(config, "extra") == "int 5"
    assert get_typed_property(config.get_object("extra_object"), "port") == "string text"
    assert get_typed_property(config.get_object("server"), "extra") == "bool true"


def test_convert_value_with_variable_is_skipped():
    config = convert_to_master_types('{port: "${other_port}", debug: "${flag}"}')

    assert get_typed_property(config, "port") == "string ${other_port}"
    assert get_typed_property(config, "debug") == "string ${flag}"


@pytest.mark.parametrize(
    "yaml",
    [
        "{port: abc}",
        "{port: 1.5}",
        "{port: true}",
        '{port: "8080"}',
        "{ratio: abc}",
        "{ratio: true}",
        "{debug: 1}",
        "{debug: yes}",
        "{server: {timeout: abc}}",
        "{limits: [1, x]}",
        "{limits: [1.5]}",
        # the type of the port_copy property is determined from the resolved variable
        "{port_copy: abc}",
    ],
)
def test_convert_wrong_scalar_type_throws(yaml: str):
    with pytest.raises(ConfigError):
        convert_to_master_types(yaml)


def test_convert_to_type_of_resolved_variable():
    assert get_typed_property(convert_to_master_types("{port_copy: 5}"), "port_copy") == "int 5"


@pytest.mark.parametrize(
    "yaml", ["{server: 5}", "{server: [1, 2]}", "{port: {a: 1}}", "{port: [1, 2]}", "{tags: x}", "{tags: {a: 1}}"]
)
def test_convert_wrong_structure_throws(yaml: str):
    with pytest.raises(ConfigError):
        convert_to_master_types(yaml)


def test_conversion_error_message():
    message = get_error(convert_to_master_types, "{server: {timeout: abc}}")

    # the property, the source, the value and both types are mentioned
    assert "server.timeout" in message
    assert "test source" in message
    assert "'abc'" in message
    assert "string" in message
    assert "int" in message


def test_master_array_with_different_types_throws():
    for yaml in ["{array: [1, two]}", "{array: [1, 2.5]}", "{object: {array: [a, true]}}", "{array: [1, true]}"]:
        with pytest.raises(ConfigError):
            check_master_types(parse_yaml(yaml), "test source")
    check_master_types(parse_yaml("{array: [1, 2], other: [a, b]}"), "test source")


# variables in array items


def test_array_items_with_variables_get_type_of_other_items():
    config = parse_yaml(
        "{port: 8080, name: app, dir: /opt/data, "
        'ports: [80, "${port}"], names: ["${port}", x], files: [./a.txt, "${dir}/b.txt"]}'
    )
    check_master_types(config, "test")
    process_variables(config)

    assert config.get_array("ports", int) == [80, 8080]

    # the item is not an integer, because the other items are strings
    assert config.get_array("names", str) == ["8080", "x"]
    assert config.get_array("files", Path) == [Path("./a.txt"), Path("/opt/data/b.txt")]


def test_array_with_variables_in_all_items():
    config = parse_yaml('{port: 8080, other_port: 81, ports: ["${port}", "${other_port}"]}')
    check_master_types(config, "test")
    process_variables(config)

    # the type is determined from the resolved values
    assert config.get_array("ports", int) == [8080, 81]

    # the resolved values have to be of the same type
    different_types = parse_yaml('{port: 8080, name: app, items: ["${port}", "${name}"]}')
    with pytest.raises(ConfigError):
        process_variables(different_types)


def test_array_items_with_variables_get_type_from_reference():
    type_reference = parse_yaml("{port: 8080, ports: [1], names: [a], ratios: [0.5]}")
    config = parse_yaml('{port: 8080, ports: ["${port}"], names: ["${port}"], ratios: ["${port}", 1]}')
    convert_types(config, type_reference, "test")
    process_variables(config, type_reference)

    assert config.get_array("ports", int) == [8080]
    assert config.get_array("names", str) == ["8080"]
    assert get_typed_items(config, "ratios") == ["float 8080.0", "float 1.0"]

    # the resolved value cannot be converted to the type of the array
    wrong_type = parse_yaml('{name: app, ports: ["${name}"]}')
    with pytest.raises(ConfigError):
        process_variables(wrong_type, type_reference)


def test_array_path_item_starting_with_variable_has_to_be_absolute():
    config = parse_yaml('{dir: data, files: [./a.txt, "${dir}/b.txt"]}')
    with pytest.raises(ConfigError):
        process_variables(config)


def test_master_array_with_different_types_and_variable_throws():
    config = parse_yaml('{port: 8080, items: [1, "${port}", text]}')
    with pytest.raises(ConfigError):
        check_master_types(config, "test")


def test_variables_are_replaced_by_text_of_typed_values():
    config = parse_yaml(
        '{integer: 42, float: 1.5, boolean: true, text: "${integer}-${float}-${boolean}", copy: "${float}"}'
    )

    process_variables(config)

    assert get_typed_property(config, "text") == "string 42-1.5-true"
    # without a type reference, the type is determined from the resolved value
    assert get_typed_property(config, "copy") == "float 1.5"


# whole config loading


def write_config(directory: Path, file_name: str, content: str) -> Path:
    path = directory / file_name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    return path


def load(directory: Path, local_yaml: str = "", arguments: list[str] | None = None) -> ConfigObject:
    """Loads the master config, the local config (if not empty), and the command line arguments (if given)."""
    config_definitions: list[ConfigDefinitionBase] = [
        ConfigDefinition(write_config(directory, "master.yaml", MASTER_YAML))
    ]
    if local_yaml:
        config_definitions.append(ConfigDefinition(write_config(directory, "local.yaml", local_yaml), ConfigType.LOCAL))
    if arguments:
        config_definitions.append(CommandLineConfigDefinition(["program_name", *arguments]))
    return load_config(config_definitions)


@pytest.mark.parametrize("content", ["", "# only a comment\n", "{}"])
def test_loading_empty_master_config_throws(tmp_path: Path, content: str):
    # an empty file, a file with comments only, and an empty map
    config_definition = ConfigDefinition(write_config(tmp_path, "empty.yaml", content))

    with pytest.raises(ConfigError):
        load_config([config_definition])
    with pytest.raises(ConfigError):
        load_config_for_builder([config_definition])


def test_loading_empty_dependency_config_throws(tmp_path: Path):
    config_definitions = [
        ConfigDefinition(write_config(tmp_path, "master.yaml", "{key: 1}")),
        ConfigDefinition(write_config(tmp_path, "dependency.yaml", "{}"), ConfigType.DEPENDENCY, "dependency"),
    ]

    with pytest.raises(ConfigError):
        load_config(config_definitions)


def test_loading_master_only(tmp_path: Path):
    config = load(tmp_path)

    assert get_typed_property(config, "port") == "int 8080"
    assert get_typed_property(config, "port_copy") == "int 8080"
    assert get_typed_property(config, "url") == "string http://localhost:8080"
    assert get_typed_property(config, "ratio") == "float 1.5"
    assert get_typed_property(config, "debug") == "bool false"


def test_loading_local_config_values_are_converted(tmp_path: Path):
    config = load(tmp_path, "name: 123\nratio: 2\ntags: [1, true]\nextra: 5\nserver:\n  timeout: 30\n")

    assert get_typed_property(config, "name") == "string 123"
    assert get_typed_property(config, "ratio") == "float 2.0"
    assert config.get_array("tags", str) == ["1", "true"]
    assert get_typed_property(config, "extra") == "int 5"
    assert get_typed_property(config.get_object("server"), "timeout") == "int 30"


def test_loading_local_config_wrong_type_throws(tmp_path: Path):
    message = get_error(load, tmp_path, "port: abc\n")

    assert "'port'" in message
    assert "local.yaml" in message

    for local_yaml in ["debug: 1\n", "server: 5\n", "limits: [a]\n"]:
        with pytest.raises(ConfigError):
            load(tmp_path, local_yaml)


def test_loading_local_config_variables_are_converted(tmp_path: Path):
    # the variables in the overriding values are resolved and converted to the type of the property
    config = load(tmp_path, 'server:\n  timeout: "${port}"\nname: "${port}"\nport: 9000\n')

    assert get_typed_property(config.get_object("server"), "timeout") == "int 9000"
    assert get_typed_property(config, "name") == "string 9000"
    assert get_typed_property(config, "port_copy") == "int 9000"


def test_loading_local_config_variable_with_wrong_type_throws(tmp_path: Path):
    message = get_error(load, tmp_path, 'debug: "${name}"\n')

    assert "'debug'" in message
    assert "variable" in message


def test_loading_command_line_values_are_converted(tmp_path: Path):
    config = load(
        tmp_path, arguments=["--name", "123", "--port", "9000", "--ratio", "2", "--debug", "--timeout", "5"]
    )

    # the value for a string property is not changed
    assert get_typed_property(config, "name") == "string 123"
    assert get_typed_property(config, "port") == "int 9000"
    assert get_typed_property(config, "ratio") == "float 2.0"
    assert get_typed_property(config, "debug") == "bool true"
    assert get_typed_property(config.get_object("server"), "timeout") == "int 5"


def test_loading_command_line_string_value_is_kept_as_written(tmp_path: Path):
    assert get_typed_property(load(tmp_path, arguments=["--name", "1.50"]), "name") == "string 1.50"
    assert get_typed_property(load(tmp_path, arguments=["--name", "True"]), "name") == "string True"
    assert get_typed_property(load(tmp_path, arguments=["--name", "0x1F"]), "name") == "string 0x1F"
    server = load(tmp_path, arguments=["--host", "10"]).get_object("server")
    assert get_typed_property(server, "host") == "string 10"


def test_loading_command_line_wrong_type_throws(tmp_path: Path):
    message = get_error(load, tmp_path, "", ["--port", "abc"])

    assert "'port'" in message
    assert "command line" in message

    for arguments in [
        ["--port", "1.5"],
        ["--debug", "1"],
        ["--ratio", "abc"],
        # switch for a property that is not boolean
        ["--port"],
        ["--name"],
    ]:
        with pytest.raises(ConfigError):
            load(tmp_path, arguments=arguments)


def test_loading_command_line_value_for_property_with_variable(tmp_path: Path):
    # the type of the properties with variables is determined from the resolved master config
    assert get_typed_property(load(tmp_path, arguments=["--port_copy", "7"]), "port_copy") == "int 7"
    assert get_typed_property(load(tmp_path, arguments=["--url", "7"]), "url") == "string 7"
    with pytest.raises(ConfigError):
        load(tmp_path, arguments=["--port_copy", "abc"])


def test_loading_command_line_before_master_config_throws():
    with pytest.raises(ConfigError):
        load_config([CommandLineConfigDefinition(["program_name", "--port", "5"])])


def test_loading_without_config_definitions_throws():
    with pytest.raises(ConfigError):
        load_config([])
    with pytest.raises(ConfigError):
        load_config_for_builder([])


def test_loading_path_values_from_other_sources(tmp_path: Path):
    config = load_config([
        ConfigDefinition(write_config(tmp_path, "master.yaml", "out_dir: /opt/out\nin_dir: /opt/in\nname: app\n")),
        ConfigDefinition(write_config(tmp_path, "local.yaml", "out_dir: /srv/results\n"), ConfigType.LOCAL),
        CommandLineConfigDefinition(["program_name", "--in_dir", "/srv/my input", "--name", "./x"]),
    ])

    assert get_typed_property(config, "out_dir") == "path /srv/results"
    assert get_typed_property(config, "in_dir") == "path /srv/my input"
    # a path given for a string property is a string
    assert get_typed_property(config, "name") == "string ./x"


def test_loading_relative_paths_are_relative_to_their_source(tmp_path: Path):
    master_directory = tmp_path.resolve()
    local_directory = master_directory / "local"

    config = load_config([
        ConfigDefinition(write_config(
            tmp_path,
            "master.yaml",
            "master_dir: ./master\nlocal_dir: ./master\ncli_dir: ./master\nabsolute: /opt/app\nfiles: [./a.txt]\n"
            "data_dir: ./data\nfrom_variable: ${data_dir}/out\nlocal_from_variable: ./x\n",
        )),
        # a bare path, and a path with a variable from the master config
        ConfigDefinition(
            write_config(
                tmp_path,
                "local/local.yaml",
                "local_dir: results\nfiles: [b.txt, ../c.txt]\nlocal_from_variable: ${data_dir}/y\n",
            ),
            ConfigType.LOCAL,
        ),
        CommandLineConfigDefinition(["program_name", "--cli_dir", "cli_results", "--absolute", "/srv/app"]),
    ])

    assert config.get("master_dir", Path) == master_directory / "master"
    assert config.get("local_dir", Path) == local_directory / "results"
    assert config.get("cli_dir", Path) == Path.cwd() / "cli_results"
    assert config.get("absolute", Path) == Path("/srv/app")
    assert config.get_array("files", Path) == [local_directory / "b.txt", master_directory / "c.txt"]

    # the variable holds a path that was made absolute in the master config
    assert config.get("from_variable", Path) == master_directory / "data" / "out"
    assert config.get("local_from_variable", Path) == master_directory / "data" / "y"


def test_loading_relative_path_after_variable_substitution_throws(tmp_path: Path):
    config_definition = ConfigDefinition(write_config(tmp_path, "master.yaml", "name: app\nout_dir: !path ${name}/out\n"))

    message = get_error(load_config, [config_definition])

    assert "'out_dir'" in message
    assert "app/out" in message


def test_loading_later_master_config_is_converted(tmp_path: Path):
    config_definitions = [
        ConfigDefinition(write_config(tmp_path, "master.yaml", MASTER_YAML)),
        ConfigDefinition(write_config(tmp_path, "master_2.yaml", "ratio: 3\nnew: 1\n")),
    ]

    config = load_config(config_definitions)

    assert get_typed_property(config, "ratio") == "float 3.0"
    assert get_typed_property(config, "new") == "int 1"

    # the types are determined by the first master config
    config_definitions.append(ConfigDefinition(write_config(tmp_path, "master_3.yaml", "port: abc\n")))
    with pytest.raises(ConfigError):
        load_config(config_definitions)


def test_loading_master_array_with_different_types_throws(tmp_path: Path):
    with pytest.raises(ConfigError):
        load_config([ConfigDefinition(write_config(tmp_path, "master.yaml", "array: [1, two]\n"))])


def test_loading_parse_error_contains_number_and_path_of_the_source(tmp_path: Path):
    config_definitions = [
        ConfigDefinition(write_config(tmp_path, "master.yaml", MASTER_YAML)),
        ConfigDefinition(write_config(tmp_path, "local.yaml", "port: [1, 2\n"), ConfigType.LOCAL),
    ]

    message = get_error(load_config, config_definitions)

    assert "Failed to parse the 2. configuration" in message
    assert "local.yaml" in message


def test_loading_builder_config_has_resolved_variables(tmp_path: Path):
    config = load_config_for_builder([ConfigDefinition(write_config(tmp_path, "master.yaml", MASTER_YAML))])

    # the types of the generated config class members are determined from the resolved values
    assert get_typed_property(config, "port_copy") == "int 8080"
    assert get_typed_property(config, "url") == "string http://localhost:8080"
