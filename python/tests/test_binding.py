"""Counterpart of `cpp/test/binding_test.cpp`."""

import pytest

from common import TEST_DATA_DIR, compare_config_objects, parse_yaml
from fconfig.binding import bind_config, get_bound_object, rebase_variables
from fconfig.common import (
    CommandLineConfigDefinition,
    ConfigDefinition,
    ConfigDefinitionBase,
    ConfigType,
    DependencyConfigDefinition,
)
from fconfig.config_object import ConfigObject
from fconfig.configuration import LoadOptions, load
from fconfig.errors import ConfigError
from fconfig.loading import load_config, load_config_for_builder
from fconfig.resolver import add_prefix_to_variables

BINDING_DATA_DIR = TEST_DATA_DIR / "binding"
MASTER_CONFIG_PATH = BINDING_DATA_DIR / "master.yaml"
LOCAL_CONFIG_PATH = BINDING_DATA_DIR / "network_local.yaml"
DEPENDENCY_CONFIG_PATH = BINDING_DATA_DIR / "dependency.yaml"
DEPENDENCY_WITH_VARIABLES_CONFIG_PATH = BINDING_DATA_DIR / "dependency_with_variables.yaml"

HIERARCHY_YAML = "{key: 1, object: {inner_object: {inner_key: 2}, scalar: 3}}"


def get_network(config: ConfigObject) -> ConfigObject:
    return config.get_object("server").get_object("network")


class BindingTestConfig:
    """Config class for the binding test master config."""

    def __init__(self, config_object: ConfigObject) -> None:
        network = get_network(config_object)
        self.root_port = config_object.get("port", int)
        self.network_port = network.get("port", int)
        self.network_timeout = network.get("timeout", int)
        self.network_secure = network.get("secure", bool)


def load_with_master_config(*config_definitions: ConfigDefinitionBase) -> ConfigObject:
    return load_config([ConfigDefinition(MASTER_CONFIG_PATH), *config_definitions])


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


def test_main_config_cannot_be_bound():
    with pytest.raises(ConfigError):
        ConfigDefinition(MASTER_CONFIG_PATH, ConfigType.MAIN, "server")


def test_config_definition_with_missing_file_throws():
    with pytest.raises(ConfigError, match="Configuration file does not exist"):
        ConfigDefinition(BINDING_DATA_DIR / "missing.yaml")


# local config files


def test_local_config_bound_to_object():
    config = load_with_master_config(ConfigDefinition(LOCAL_CONFIG_PATH, ConfigType.LOCAL, "server.network"))

    # only the bound object is changed
    network = get_network(config)
    assert network.get("timeout", int) == 30
    assert network.get("port", int) == 80
    assert config.get("port", int) == 1
    assert config.get_object("server").get("port", int) == 8080
    assert "timeout" not in config

    # variables in the bound config are resolved from the root object
    assert network.get("label", str) == "app-local"


def test_local_config_bound_to_root_by_default():
    config = load_with_master_config(ConfigDefinition(LOCAL_CONFIG_PATH, ConfigType.LOCAL))

    # the content of the local config is placed to the root object, the network object is unchanged
    assert config.get("timeout", int) == 30
    assert get_network(config).get("timeout", int) == 10


@pytest.mark.parametrize("bind_path", ["missing", "server.missing", "server.network.timeout", "network"])
def test_local_config_bound_to_missing_object_throws(bind_path: str):
    with pytest.raises(ConfigError):
        load_with_master_config(ConfigDefinition(LOCAL_CONFIG_PATH, ConfigType.LOCAL, bind_path))


def test_local_config_bound_before_master_config_throws():
    with pytest.raises(ConfigError):
        load_config([ConfigDefinition(LOCAL_CONFIG_PATH, ConfigType.LOCAL, "server.network")])


def test_load_options_local_config_bind_path():
    config = load(
        BindingTestConfig,
        LoadOptions(
            config_definitions=[ConfigDefinition(MASTER_CONFIG_PATH)],
            local_config_path=LOCAL_CONFIG_PATH,
            local_config_bind_path="server.network",
        ),
    )

    assert config.network_timeout == 30
    assert config.network_port == 80
    assert config.root_port == 1


# command line


def test_command_line_bound_to_object():
    config = load_with_master_config(
        CommandLineConfigDefinition(["program_name", "--port", "5", "--secure"], bind_path="server.network")
    )

    # the port key is only unique in the bound object
    network = get_network(config)
    assert network.get("port", int) == 5
    assert network.get("secure", bool) is True
    assert config.get("port", int) == 1
    assert config.get_object("server").get("port", int) == 8080


# port is present multiple times in both the root object and the server object
@pytest.mark.parametrize("bind_path", ["", "server"])
def test_command_line_ambiguous_key_in_bound_object_throws(bind_path: str):
    with pytest.raises(ConfigError):
        load_with_master_config(CommandLineConfigDefinition(["program_name", "--port", "5"], bind_path=bind_path))


def test_command_line_key_outside_bound_object_throws():
    # name is a key in the root object, but not in the bound object
    with pytest.raises(ConfigError):
        load_with_master_config(
            CommandLineConfigDefinition(["program_name", "--name", "other"], bind_path="server.network")
        )


def test_command_line_allowed_arguments_in_bound_object():
    config = load_with_master_config(
        CommandLineConfigDefinition(
            ["program_name", "--name", "other", "--timeout", "20"], ["name"], "server.network"
        )
    )

    assert get_network(config).get("timeout", int) == 20
    assert config.get("name", str) == "app"


def test_command_line_bound_to_missing_object_throws():
    with pytest.raises(ConfigError):
        load_with_master_config(
            CommandLineConfigDefinition(["program_name", "--timeout", "20"], bind_path="server.missing")
        )


def test_load_options_command_line_bind_path():
    config = load(
        BindingTestConfig,
        LoadOptions(
            config_definitions=[ConfigDefinition(MASTER_CONFIG_PATH)],
            command_line_arguments=["program_name", "--port", "5", "--secure"],
            command_line_bind_path="server.network",
        ),
    )

    assert config.network_port == 5
    assert config.network_secure is True
    assert config.root_port == 1


def test_local_config_and_command_line_bound_to_different_objects():
    config = load(
        BindingTestConfig,
        LoadOptions(
            config_definitions=[ConfigDefinition(MASTER_CONFIG_PATH)],
            local_config_path=LOCAL_CONFIG_PATH,
            local_config_bind_path="server.network",
            command_line_arguments=["program_name", "--name", "other"],
        ),
    )

    assert config.network_timeout == 30


# dependency configs


def test_dependency_config_bound_to_key_in_main_config():
    config = load_config_for_builder([
        DependencyConfigDefinition(DEPENDENCY_CONFIG_PATH, "parent_config", "dependency"),
        ConfigDefinition(BINDING_DATA_DIR / "main_with_dependency.yaml"),
    ])

    # the dependency config is placed to the bound object, where it is merged with the main config
    expected = parse_yaml("{main_var: 1, parent_config: {var: dependency_var, extra: main_value}}")
    compare_config_objects(expected, config)


def test_dependency_config_bound_to_nested_object():
    config = load_config_for_builder([
        DependencyConfigDefinition(DEPENDENCY_CONFIG_PATH, "libraries.parent_config", "dependency")
    ])

    compare_config_objects(parse_yaml("{libraries: {parent_config: {var: dependency_var}}}"), config)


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


@pytest.mark.parametrize("bind_path", ["dep", "libraries.dep"])
def test_dependency_variables_follow_bind_path(bind_path: str):
    config = load_config([
        ConfigDefinition(DEPENDENCY_WITH_VARIABLES_CONFIG_PATH, ConfigType.DEPENDENCY, bind_path)
    ])

    # the variables refer to the values of the dependency config
    dependency = get_bound_object(config, bind_path, "test")
    assert dependency.get("label", str) == "lib-label"
    files = dependency.get_object("files")
    assert files.get("log", str) == "lib.log"
    assert files.get("description", str) == "lib writes to lib.log"
    assert dependency.get_array("tags", str) == ["lib", "fixed"]


def test_dependency_variables_bound_to_root_are_unchanged():
    config = load_config([ConfigDefinition(DEPENDENCY_WITH_VARIABLES_CONFIG_PATH, ConfigType.DEPENDENCY)])

    assert config.get("label", str) == "lib-label"
    assert config.get_object("files").get("description", str) == "lib writes to lib.log"


def test_dependency_variables_use_values_overridden_by_main_config():
    config = load_config([
        ConfigDefinition(DEPENDENCY_WITH_VARIABLES_CONFIG_PATH, ConfigType.DEPENDENCY, "dep"),
        ConfigDefinition(BINDING_DATA_DIR / "main_with_dependency_variables.yaml"),
    ])

    # The main config has its own `name` in the root object, and it overrides the `name` of the dependency. The
    # variables of the dependency refer to the latter.
    assert config.get("name", str) == "app"
    dependency = config.get_object("dep")
    assert dependency.get("label", str) == "client-label"
    assert dependency.get_object("files").get("description", str) == "client writes to client.log"


def test_dependency_variables_follow_bind_path_in_builder():
    config = load_config_for_builder([
        DependencyConfigDefinition(DEPENDENCY_WITH_VARIABLES_CONFIG_PATH, "libraries.dep", "dependency")
    ])

    expected = parse_yaml(
        "{libraries: {dep: {name: lib, label: lib-label, tags: [lib, fixed], "
        "files: {log: lib.log, description: lib writes to lib.log}}}}"
    )
    compare_config_objects(expected, config)
