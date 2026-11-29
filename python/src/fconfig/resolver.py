import re
from collections import deque
from dataclasses import dataclass
from enum import Enum, auto

from fconfig.config_object import ConfigObject, ConfigScalar, PathValue, is_object, is_object_array, is_scalar, to_string
from fconfig.errors import ConfigError

_VARIABLE_PATTERN = re.compile(r"\$\{([^}]+)\}")


class ResolveStatus(Enum):
    FAILED = auto()
    PARTIAL = auto()
    COMPLETE = auto()


def is_text(scalar: ConfigScalar) -> bool:
    """Checks if the value is a string or a path. Only these can contain variables."""
    return isinstance(scalar, (str, PathValue))


def contains_variable(text: str) -> bool:
    """Checks if the text contains a variable (`${variable}`)."""
    return _VARIABLE_PATTERN.search(text) is not None


def add_prefix_to_variables(text: str, prefix: str) -> str:
    """
    Adds a prefix to all variables in the text, e.g. `${key}` with the prefix `object` becomes `${object.key}`.

    :return: the text with the prefixed variables
    """
    return _VARIABLE_PATTERN.sub(lambda match: f"${{{prefix}.{match[1]}}}", text)


@dataclass(frozen=True, slots=True)
class _UnresolvedValue:
    """Value with a variable that has not been resolved yet."""

    # The object or the array that contains the value, and the key or index of the value in it. The structure of the
    # config object is not changed by the resolver.
    container: ConfigObject | list[ConfigScalar]
    key: str | int
    # path to the value from the root object, for the error messages
    path: str

    @property
    def scalar(self) -> ConfigScalar:
        return self.container[self.key]


class Resolver:
    """Replaces the variables (`${path.to.value}`) in the string and path values by the values they refer to."""

    def __init__(self, config: ConfigObject) -> None:
        self.config_object = config
        self._unresolved_variables: deque[_UnresolvedValue] = deque()

    def resolve(self) -> None:
        self._add_all_variables_to_queue(self.config_object, "")
        self._process_queue()

    def _add_variable_to_queue(self, container: ConfigObject | list[ConfigScalar], key: str | int, path: str) -> None:
        scalar = container[key]
        if is_text(scalar) and contains_variable(to_string(scalar)):
            self._unresolved_variables.append(_UnresolvedValue(container, key, path))

    def _add_all_variables_to_queue(self, config_object: ConfigObject, parent_path: str) -> None:
        for key, value in config_object.items():
            path = f"{parent_path}.{key}" if parent_path else key
            if is_object(value):
                self._add_all_variables_to_queue(value, path)
            elif is_object_array(value):
                for index, item in enumerate(value):
                    self._add_all_variables_to_queue(item, f"{path}[{index}]")
            elif is_scalar(value):
                self._add_variable_to_queue(config_object, key, path)
            else:
                for index in range(len(value)):
                    self._add_variable_to_queue(value, index, f"{path}[{index}]")

    def _process_queue(self) -> None:
        unresolved_variables = self._unresolved_variables
        last_queue_length = len(unresolved_variables)

        # at least one variable has to be resolved before trying the same variables again
        check_counter = last_queue_length

        while unresolved_variables:
            unresolved_value = unresolved_variables.popleft()
            scalar = unresolved_value.scalar
            status, variable_value = self.resolve_value(scalar)

            if status is not ResolveStatus.FAILED:
                # the value with the resolved variable stays a string or a path
                unresolved_value.container[unresolved_value.key] = (
                    PathValue(variable_value) if isinstance(scalar, PathValue) else variable_value
                )

            if status is not ResolveStatus.COMPLETE:
                unresolved_variables.append(unresolved_value)

            # check for unresolvable references
            if check_counter == 0:
                if last_queue_length == len(unresolved_variables):
                    remaining_variables = "\n".join(
                        f"{remaining_value.path}: {to_string(remaining_value.scalar)}"
                        for remaining_value in unresolved_variables
                    )
                    unresolved_variables.clear()
                    raise ConfigError(
                        "Unresolvable variables in config. None of the remaining variables can be resolved. "
                        f"Remaining variables:\n{remaining_variables}"
                    )
                last_queue_length = len(unresolved_variables)
                check_counter = last_queue_length
            check_counter -= 1

    def resolve_value(self, scalar: ConfigScalar) -> tuple[ResolveStatus, str]:
        string_value = to_string(scalar)
        variable_counter = 1
        while (match := _VARIABLE_PATTERN.search(string_value)) is not None:
            variable_value = self.get_value(match[1])

            if contains_variable(variable_value):
                if variable_counter == 1:
                    return ResolveStatus.FAILED, string_value
                return ResolveStatus.PARTIAL, string_value
            string_value = string_value[: match.start()] + variable_value + string_value[match.end() :]
            variable_counter += 1

        return ResolveStatus.COMPLETE, string_value

    def get_value(self, variable_name: str) -> str:
        """Returns the text representation of the value the variable refers to."""
        current_object = self.config_object
        keys = variable_name.split(".")
        for index, key in enumerate(keys):
            if key not in current_object:
                raise ConfigError(f"Variable not found in config: {variable_name}")
            value = current_object[key]
            if index < len(keys) - 1:
                if not is_object(value):
                    raise ConfigError(
                        f"Variable '{variable_name}' cannot be resolved: '{key}' is not an object. Variables cannot "
                        "refer to the values inside arrays."
                    )
                current_object = value
            else:
                if not is_scalar(value):
                    raise ConfigError(
                        f"Variable '{variable_name}' cannot be resolved: it does not refer to a scalar value. "
                        "Variables cannot refer to objects and arrays."
                    )
                # the variables are replaced by the text representation of the value
                return to_string(value)
        raise ConfigError(f"Variable not found in config: {variable_name}")
