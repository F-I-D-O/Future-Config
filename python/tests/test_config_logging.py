"""Counterpart of `cpp/test/config_logging_test.cpp`."""

import logging

import pytest

from common import TEST_DATA_DIR
from fconfig.common import CommandLineConfigDefinition, ConfigDefinition, ConfigDefinitionBase, ConfigLogLevel, ConfigType
from fconfig.config_object import ConfigObject
from fconfig.configuration import LoadOptions, load
from fconfig.errors import ConfigError
from fconfig.loading import load_config

SOURCES_HEADER = (
    "Future Config sources (in load order; a source with a higher number has higher priority and overrides the lower "
    "ones):\n"
)
VALUES_HEADER = "Future Config values ([n] = source the value comes from):\nConfiguration\n"
CHAIN_HEADER = (
    "Future Config values ([n] = source the value comes from; in the overwrite chains, the highest number wins):\n"
    "Configuration\n"
)

MASTER_CONFIG_PATH = TEST_DATA_DIR / "binding" / "master.yaml"
LOCAL_CONFIG_PATH = TEST_DATA_DIR / "binding" / "network_local.yaml"

PORT_ARGUMENTS = ["program_name", "--port", "5"]

EXPECTED_VALUES = """\
├── name: app                 [1]
├── port: 1                   [1]
├── server
│   ├── network
│   │   ├── label: app-local  [2] ${name}-local
│   │   ├── port: 5           [3]
│   │   ├── secure: false     [1]
│   │   └── timeout: 30       [2]
│   └── port: 8080            [1]
└── tags: [a, b]              [1]
"""

EXPECTED_CHAIN = """\
├── name: app                 [1]
├── port: 1                   [1]
├── server
│   ├── network
│   │   ├── label: app-local  [2]
│   │   │   ┆╌╌ [1] default
│   │   │   ┆╌╌ [2] ${name}-local
│   │   ├── port: 5           [3]
│   │   │   ┆╌╌ [1] 80
│   │   │   ┆╌╌ [3] 5
│   │   ├── secure: false     [1]
│   │   └── timeout: 30       [2]
│   │       ┆╌╌ [1] 10
│   │       ┆╌╌ [2] 30
│   └── port: 8080            [1]
└── tags: [a, b]              [1]
"""


class AnyConfig:
    """Config class that accepts any config."""

    def __init__(self, config_object: ConfigObject) -> None:
        pass


@pytest.fixture
def config_log(caplog: pytest.LogCaptureFixture) -> pytest.LogCaptureFixture:
    """Captures the config log. Nothing is captured without it, as the info level is not logged by default."""
    caplog.set_level(logging.INFO, logger="fconfig")
    return caplog


def get_log(config_log: pytest.LogCaptureFixture) -> str:
    return "".join(f"{record.getMessage()}\n" for record in config_log.records if record.name == "fconfig")


def get_config_definitions(arguments: list[str]) -> list[ConfigDefinitionBase]:
    """Master config, local config bound to server.network, and command line bound to server.network."""
    return [
        ConfigDefinition(MASTER_CONFIG_PATH),
        ConfigDefinition(LOCAL_CONFIG_PATH, ConfigType.LOCAL, "server.network"),
        CommandLineConfigDefinition(arguments, bind_path="server.network"),
    ]


def get_expected_sources() -> str:
    master_path_string = str(MASTER_CONFIG_PATH)
    local_path_string = str(LOCAL_CONFIG_PATH)
    location_width = max(len(master_path_string), len(local_path_string))
    return (
        SOURCES_HEADER
        + f"[1] main          {master_path_string}\n"
        + f"[2] local         {local_path_string:<{location_width}}  -> server.network\n"
        + f"[3] command line  {'':<{location_width}}  -> server.network\n"
    )


def test_nothing_logged_by_default(config_log):
    load_config(get_config_definitions(PORT_ARGUMENTS))

    assert get_log(config_log) == ""


def test_sources(config_log):
    load_config(get_config_definitions(PORT_ARGUMENTS), ConfigLogLevel.SOURCES)

    assert get_log(config_log) == get_expected_sources()


def test_values(config_log):
    load_config(get_config_definitions(PORT_ARGUMENTS), ConfigLogLevel.VALUES)

    assert get_log(config_log) == get_expected_sources() + VALUES_HEADER + EXPECTED_VALUES


def test_chain(config_log):
    load_config(get_config_definitions(PORT_ARGUMENTS), ConfigLogLevel.CHAIN)

    assert get_log(config_log) == get_expected_sources() + CHAIN_HEADER + EXPECTED_CHAIN


def test_single_source(config_log):
    config_path = TEST_DATA_DIR / "config.yaml"

    load_config([ConfigDefinition(config_path)], ConfigLogLevel.CHAIN)

    assert get_log(config_log) == (
        SOURCES_HEADER + f"[1] main  {config_path}\n" + CHAIN_HEADER + "└── test_par: 1  [1]\n"
    )


def test_array_of_objects(config_log):
    master_path = TEST_DATA_DIR / "object_array" / "master.yaml"
    local_path = TEST_DATA_DIR / "object_array" / "local.yaml"

    load_config([ConfigDefinition(master_path), ConfigDefinition(local_path, ConfigType.LOCAL)], ConfigLogLevel.CHAIN)

    # The array is a single value with a single origin. The items are written in the flow style, with sorted keys.
    assert get_log(config_log) == (
        SOURCES_HEADER
        + f"[1] main   {master_path}\n"
        + f"[2] local  {local_path}\n"
        + CHAIN_HEADER
        + "├── animals: [{animal: snake, label: zoo-snake, legs: 0}]  [2]\n"
        "│   ┆╌╌ [1] [{animal: bear, label: ${name}-bear, legs: 4}, {animal: chicken, label: ${name}-chicken, legs: 2}]\n"
        "│   ┆╌╌ [2] [{animal: snake, label: ${name}-snake, legs: 0}]\n"
        "└── name: zoo                                              [1]\n"
    )


def test_level_from_command_line(config_log):
    load_config(get_config_definitions(["program_name", "--fconfig_log", "chain", "--port", "5"]))

    assert get_log(config_log) == get_expected_sources() + CHAIN_HEADER + EXPECTED_CHAIN


def test_level_from_command_line_has_priority(config_log):
    sources_arguments = ["program_name", "--port", "5", "--fconfig_log", "sources"]
    load_config(get_config_definitions(sources_arguments), ConfigLogLevel.CHAIN)
    assert get_log(config_log) == get_expected_sources()

    config_log.clear()
    none_arguments = ["program_name", "--fconfig_log", "none", "--port", "5"]
    load_config(get_config_definitions(none_arguments), ConfigLogLevel.CHAIN)
    assert get_log(config_log) == ""


def test_level_from_load_options(config_log):
    load(
        AnyConfig,
        LoadOptions(config_definitions=get_config_definitions(PORT_ARGUMENTS), config_log_level=ConfigLogLevel.VALUES),
    )

    assert get_log(config_log) == get_expected_sources() + VALUES_HEADER + EXPECTED_VALUES


def test_level_from_command_line_in_load_options(config_log):
    load(
        AnyConfig,
        LoadOptions(
            config_definitions=[ConfigDefinition(MASTER_CONFIG_PATH)],
            command_line_arguments=["program_name", "--fconfig_log", "sources"],
        ),
    )

    assert get_log(config_log) == SOURCES_HEADER + f"[1] main          {MASTER_CONFIG_PATH}\n[2] command line\n"


def test_invalid_level_on_command_line_throws(config_log):
    # unknown level name
    with pytest.raises(ConfigError, match="everything"):
        load_config(get_config_definitions(["program_name", "--fconfig_log", "everything"]))

    # missing level name
    with pytest.raises(ConfigError):
        load_config(get_config_definitions(["program_name", "--port", "5", "--fconfig_log"]))

    assert get_log(config_log) == ""


def test_sources_logged_when_loading_fails(config_log):
    # the name key is not present in the object the command line is bound to
    arguments = ["program_name", "--fconfig_log", "chain", "--name", "other"]

    with pytest.raises(ConfigError):
        load_config(get_config_definitions(arguments))

    assert get_log(config_log) == get_expected_sources()


def test_logging_is_not_configured_by_the_library(caplog):
    # without the info level enabled by the application, nothing is logged
    load_config(get_config_definitions(PORT_ARGUMENTS), ConfigLogLevel.CHAIN)

    assert get_log(caplog) == ""
    assert logging.getLogger("fconfig").handlers == []
