import math
from collections.abc import ItemsView, Iterator
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path

from fconfig.errors import ConfigError


@dataclass(frozen=True, slots=True)
class PathValue:
    """
    Config value of the path type. The text of the path is kept exactly as it was written, so it can be used in
    variables and logs. It is converted to `pathlib.Path` when the value is read from the config object.
    """

    text: str


type ConfigScalar = str | int | float | bool | PathValue
"""Scalar config value. The type of the value is determined when the config is loaded."""

type ConfigValue = ConfigScalar | list[ConfigScalar] | ConfigObject | list[ConfigObject]
"""Value of a config property: a scalar, an array of scalars, an object, or an array of objects."""


def get_type_name(scalar: ConfigScalar) -> str:
    """Returns the name of the type of the scalar value: string, int, float, bool, or path."""
    match scalar:
        # bool is a subclass of int, so it has to be checked first
        case bool():
            return "bool"
        case str():
            return "string"
        case int():
            return "int"
        case float():
            return "float"
        case PathValue():
            return "path"


def float_to_string(value: float) -> str:
    """Returns a text representation of a floating point number that is read back as a floating point number."""
    if math.isnan(value):
        return ".nan"
    if math.isinf(value):
        return ".inf" if value > 0 else "-.inf"

    # The shortest representation that is read back as the same number, in the fixed or in the scientific notation,
    # whichever is shorter (the fixed notation is preferred). This is the format of std::to_chars in C++.
    sign, digit_tuple, exponent = Decimal(repr(value)).as_tuple()
    digits = "".join(str(digit) for digit in digit_tuple).lstrip("0")
    stripped_digits = digits.rstrip("0")
    exponent += len(digits) - len(stripped_digits)
    digits = stripped_digits
    prefix = "-" if sign else ""
    if not digits:
        return f"{prefix}0.0"

    if exponent >= 0:
        # an integer: all its digits are written, not only the digits needed to read the same number back
        fixed = str(abs(int(value)))
    elif len(digits) > -exponent:
        fixed = f"{digits[:exponent]}.{digits[exponent:]}"
    else:
        fixed = f"0.{'0' * (-exponent - len(digits))}{digits}"

    scientific_exponent = len(digits) - 1 + exponent
    mantissa = digits[0] if len(digits) == 1 else f"{digits[0]}.{digits[1:]}"
    scientific = f"{mantissa}e{'-' if scientific_exponent < 0 else '+'}{abs(scientific_exponent):02d}"

    text = scientific if len(scientific) < len(fixed) else fixed
    if "." not in text and "e" not in text:
        text += ".0"
    return prefix + text


def to_string(scalar: ConfigScalar) -> str:
    """Returns the text representation of the scalar value, as it would be written in a YAML file."""
    match scalar:
        case bool():
            return "true" if scalar else "false"
        case str():
            return scalar
        case int():
            return str(scalar)
        case float():
            return float_to_string(scalar)
        case PathValue():
            return scalar.text


def _convert_scalar[T: (str, int, float, bool, Path)](scalar: ConfigScalar, key: str, value_type: type[T]) -> T:
    if value_type is float:
        # integer values can be read as floating point numbers
        if type(scalar) is int:
            return float(scalar)
        requested_type_name, matches = "float", type(scalar) is float
    elif value_type is Path:
        if type(scalar) is PathValue:
            return Path(scalar.text)
        requested_type_name, matches = "path", False
    elif value_type is str:
        requested_type_name, matches = "string", type(scalar) is str
    elif value_type is int:
        requested_type_name, matches = "int", type(scalar) is int
    elif value_type is bool:
        requested_type_name, matches = "bool", type(scalar) is bool
    else:
        raise TypeError(f"Config values cannot be read as {value_type}: use str, int, float, bool, or pathlib.Path")

    if not matches:
        raise ConfigError(
            f"Property {key} is of type {get_type_name(scalar)}, it cannot be read as {requested_type_name}"
        )
    return scalar


def is_scalar(value: ConfigValue) -> bool:
    return not isinstance(value, (ConfigObject, list))


def is_array(value: ConfigValue) -> bool:
    """Checks if the value is an array of scalars."""
    return isinstance(value, list) and not isinstance(value[0], ConfigObject)


def is_object(value: ConfigValue) -> bool:
    return isinstance(value, ConfigObject)


def is_object_array(value: ConfigValue) -> bool:
    return isinstance(value, list) and isinstance(value[0], ConfigObject)


class ConfigObject:
    """
    Config object: a mapping of the keys to the config values. The values are scalars, arrays of scalars (lists),
    objects, and arrays of objects. The arrays are never empty.
    """

    def __init__(self, properties: dict[str, ConfigValue] | None = None) -> None:
        self.properties: dict[str, ConfigValue] = {} if properties is None else properties

    def __contains__(self, key: str) -> bool:
        return key in self.properties

    def __getitem__(self, key: str) -> ConfigValue:
        return self.properties[key]

    def __setitem__(self, key: str, value: ConfigValue) -> None:
        self.properties[key] = value

    def __iter__(self) -> Iterator[str]:
        return iter(self.properties)

    def __len__(self) -> int:
        return len(self.properties)

    def __repr__(self) -> str:
        return f"ConfigObject({self.properties!r})"

    def items(self) -> ItemsView[str, ConfigValue]:
        return self.properties.items()

    def get[T: (str, int, float, bool, Path)](self, key: str, value_type: type[T]) -> T:
        """
        Gets a scalar property. The requested type has to match the type of the value: `str` for strings, `bool` for
        booleans, `pathlib.Path` for paths, `int` for integers, and `float` for floating point numbers and integers.

        :raises ConfigError: if the property is not a scalar or if it is of a different type
        """
        value = self.properties[key]
        if is_scalar(value):
            return _convert_scalar(value, key, value_type)
        raise ConfigError(f"Property {key} is not a scalar")

    def get_array[T: (str, int, float, bool, Path)](self, key: str, item_type: type[T]) -> list[T]:
        """
        Gets an array property. The same rules as for the scalar properties apply for each item of the array.

        :raises ConfigError: if the property is not an array of scalars or if some item is of a different type
        """
        value = self.properties[key]
        if is_array(value):
            return [_convert_scalar(item, key, item_type) for item in value]
        raise ConfigError(f"Property {key} is not an array of scalars")

    def get_object(self, key: str) -> "ConfigObject":
        """
        Gets an object property.

        :raises ConfigError: if the property is not an object
        """
        value = self.properties[key]
        if is_object(value):
            return value
        raise ConfigError(f"Property {key} is not an object")

    def get_object_array(self, key: str) -> list["ConfigObject"]:
        """
        Gets an array of objects.

        :raises ConfigError: if the property is not an array of objects
        """
        value = self.properties[key]
        if is_object_array(value):
            return value
        raise ConfigError(f"Property {key} is not an array of objects")
