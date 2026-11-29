import logging
from dataclasses import dataclass

from fconfig.command_line_parser import CONFIG_LOG_ARGUMENT_NAME
from fconfig.common import (
    CommandLineConfigDefinition,
    ConfigDefinition,
    ConfigDefinitionBase,
    ConfigLogLevel,
    ConfigType,
)
from fconfig.config_object import ConfigObject, ConfigValue, is_object, is_object_array, is_scalar, to_string
from fconfig.errors import ConfigError

logger = logging.getLogger("fconfig")
"""Logger used for the config log, with the info level."""

_TYPE_NAMES = {
    ConfigType.MAIN: "main",
    ConfigType.DEPENDENCY: "dependency",
    ConfigType.LOCAL: "local",
    ConfigType.COMMAND_LINE: "command line",
}

# lines of the configuration hierarchy
_HIERARCHY_ITEM = "├── "
_HIERARCHY_LAST_ITEM = "└── "
_HIERARCHY_INDENT = "│   "
_HIERARCHY_LAST_INDENT = "    "

# lines of the overwrite chain of a single value
_CHAIN_ITEM = "┆╌╌ "


@dataclass(frozen=True, slots=True)
class _Source:
    type: str
    location: str
    bind_path: str


@dataclass(frozen=True, slots=True)
class _ValueRecord:
    """Value provided by a single source."""

    source_number: int
    value: str


@dataclass(frozen=True, slots=True)
class _TreeLine:
    """Line of the value tree. The origin is kept separately, so that the origins can be aligned in one column."""

    text: str
    origin: str = ""


def _get_object_string(config_object: ConfigObject) -> str:
    """String representation of an object in the flow style: {key: value, ...}"""
    properties = ", ".join(f"{key}: {_get_value_string(config_object[key])}" for key in sorted(config_object))
    return f"{{{properties}}}"


def _get_value_string(value: ConfigValue) -> str:
    """String representation of a value. Arrays and the objects in arrays are written in the flow style."""
    if is_scalar(value):
        return to_string(value)
    if is_object(value):
        return _get_object_string(value)
    if is_object_array(value):
        return f"[{', '.join(_get_object_string(item) for item in value)}]"
    return f"[{', '.join(to_string(item) for item in value)}]"


def get_command_line_log_level(command_line_config: CommandLineConfigDefinition) -> ConfigLogLevel | None:
    """
    Reads the config log level from the command line arguments.

    :return: the config log level, or None if the config log argument is not present
    :raises ConfigError: if the config log argument has no value or if the value is not a name of a log level
    """
    argument = f"--{CONFIG_LOG_ARGUMENT_NAME}"
    arguments = command_line_config.arguments
    level_names = ", ".join(level.value for level in ConfigLogLevel)
    for index in range(1, len(arguments)):
        if arguments[index] != argument:
            continue
        if index + 1 >= len(arguments):
            raise ConfigError(f"Command line argument {argument} requires a value, one of: {level_names}.")
        level_name = arguments[index + 1]
        if level_name not in (level.value for level in ConfigLogLevel):
            raise ConfigError(
                f"Unknown value of the command line argument {argument}: '{level_name}'. "
                f"Supported values: {level_names}."
            )
        return ConfigLogLevel(level_name)
    return None


class ConfigLoadLog:
    """
    Collects the information about the config loading and logs it according to the config log level. The `fconfig`
    logger is used for logging, with the info level.
    """

    def __init__(self, level: ConfigLogLevel) -> None:
        self._level = level
        self._sources: list[_Source] = []
        # values provided by the sources, in the load order. The key is the path to the value from the root object.
        self._value_records: dict[str, list[_ValueRecord]] = {}

    @property
    def _logs_values(self) -> bool:
        return self._level in (ConfigLogLevel.VALUES, ConfigLogLevel.CHAIN)

    def add_source(self, config_definition: ConfigDefinitionBase) -> None:
        """Registers a config source. The sources have to be registered in the load order."""
        if self._level is ConfigLogLevel.NONE:
            return
        location = (
            str(config_definition.yaml_file_path) if isinstance(config_definition, ConfigDefinition) else ""
        )
        self._sources.append(_Source(_TYPE_NAMES[config_definition.type], location, config_definition.bind_path))

    def log_sources(self) -> None:
        """Logs the registered config sources."""
        if self._level is ConfigLogLevel.NONE:
            return

        type_width = max((len(source.type) for source in self._sources), default=0)
        location_width = max((len(source.location) for source in self._sources), default=0)

        lines = [
            "Future Config sources (in load order; a source with a higher number has higher priority and overrides "
            "the lower ones):"
        ]
        for source_number, source in enumerate(self._sources, start=1):
            line = f"[{source_number}] {source.type}"
            if source.location or source.bind_path:
                line += " " * (type_width - len(source.type)) + "  " + source.location
            if source.bind_path:
                line += " " * (location_width - len(source.location)) + "  -> " + source.bind_path
            lines.append(line)
        logger.info("\n".join(lines))

    def add_values(self, source_number: int, config: ConfigObject, parent_path: str = "") -> None:
        """
        Registers the values provided by a config source.

        :param source_number: number of the source in the load order, starting from 1
        :param config: content of the source, placed in the object the source is bound to
        """
        if not self._logs_values:
            return
        for key, value in config.items():
            path = f"{parent_path}.{key}" if parent_path else key
            if is_object(value):
                self.add_values(source_number, value, path)
            else:
                self._value_records.setdefault(path, []).append(_ValueRecord(source_number, _get_value_string(value)))

    def _add_tree_lines(self, config: ConfigObject, parent_path: str, indent: str, lines: list[_TreeLine]) -> None:
        keys = sorted(config)
        for key in keys:
            value = config[key]
            last = key == keys[-1]
            path = f"{parent_path}.{key}" if parent_path else key
            item_prefix = indent + (_HIERARCHY_LAST_ITEM if last else _HIERARCHY_ITEM)
            child_indent = indent + (_HIERARCHY_LAST_INDENT if last else _HIERARCHY_INDENT)

            if is_object(value):
                lines.append(_TreeLine(item_prefix + key))
                self._add_tree_lines(value, path, child_indent, lines)
                continue

            value_string = _get_value_string(value)
            records = self._value_records[path]

            # the value comes from the last source that provided it
            origin_record = records[-1]
            origin = f"[{origin_record.source_number}]"

            # the value in the source differs from the final value if it contains variables
            resolved = origin_record.value != value_string
            if self._level is ConfigLogLevel.VALUES and resolved:
                origin += f" {origin_record.value}"
            lines.append(_TreeLine(f"{item_prefix}{key}: {value_string}", origin))

            if self._level is ConfigLogLevel.CHAIN and (len(records) > 1 or resolved):
                lines += [
                    _TreeLine(f"{child_indent}{_CHAIN_ITEM}[{record.source_number}] {record.value}")
                    for record in records
                ]

    def log_values(self, final_config: ConfigObject) -> None:
        """
        Logs the configuration values together with the sources they come from.

        :param final_config: resulting configuration with all sources merged and all variables resolved
        """
        if not self._logs_values:
            return

        tree_lines: list[_TreeLine] = []
        self._add_tree_lines(final_config, "", "", tree_lines)

        # the origins are aligned in a single column
        text_width = max((len(line.text) for line in tree_lines if line.origin), default=0)

        header = "Future Config values ([n] = source the value comes from"
        if self._level is ConfigLogLevel.CHAIN:
            header += "; in the overwrite chains, the highest number wins"
        lines = [f"{header}):", "Configuration"]
        lines += [f"{line.text:<{text_width}}  {line.origin}" if line.origin else line.text for line in tree_lines]
        logger.info("\n".join(lines))
