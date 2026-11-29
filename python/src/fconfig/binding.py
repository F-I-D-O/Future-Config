from fconfig.config_object import ConfigObject, ConfigScalar, PathValue, is_object, is_object_array, is_scalar
from fconfig.errors import ConfigError
from fconfig.resolver import add_prefix_to_variables


def _split_bind_path(bind_path: str) -> list[str]:
    return bind_path.split(".") if bind_path else []


def _add_prefix_to_scalar(scalar: ConfigScalar, prefix: str) -> ConfigScalar:
    match scalar:
        case str():
            return add_prefix_to_variables(scalar, prefix)
        case PathValue():
            return PathValue(add_prefix_to_variables(scalar.text, prefix))
        case _:
            return scalar


def rebase_variables(config: ConfigObject, bind_path: str) -> None:
    """
    Changes the variables in the config so that they refer to the same values after the config is bound to the bind
    path: the bind path is added to the path of each variable. It is used for the dependency configs, in which the
    variables are written relative to the root of the dependency config.
    """
    if not bind_path:
        return
    for key, value in config.items():
        if is_object(value):
            rebase_variables(value, bind_path)
        elif is_object_array(value):
            for item in value:
                rebase_variables(item, bind_path)
        elif is_scalar(value):
            config[key] = _add_prefix_to_scalar(value, bind_path)
        else:
            config[key] = [_add_prefix_to_scalar(item, bind_path) for item in value]


def get_bound_object(config: ConfigObject, bind_path: str, source_description: str) -> ConfigObject:
    """
    Finds the object the bind path refers to. The path has to start in the root object.

    :param source_description: description of the bound config source, for the error messages
    :raises ConfigError: if some key of the bind path is missing, or if it is not an object
    """
    current_object = config
    for key in _split_bind_path(bind_path):
        if key not in current_object:
            raise ConfigError(
                f"Cannot bind {source_description} to '{bind_path}': there is no '{key}' key in the configuration."
            )
        value = current_object[key]
        if not is_object(value):
            raise ConfigError(f"Cannot bind {source_description} to '{bind_path}': '{key}' is not an object.")
        current_object = value
    return current_object


def bind_config(config: ConfigObject, bind_path: str) -> ConfigObject:
    """Wraps the config to the objects from the bind path, so that it can be merged with the whole configuration."""
    # starting from the innermost object
    for key in reversed(_split_bind_path(bind_path)):
        config = ConfigObject({key: config})
    return config
