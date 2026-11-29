import copy

from fconfig.config_object import ConfigObject, is_object
from fconfig.errors import ConfigError


def _override_level(config: ConfigObject, overriding_config: ConfigObject, parent_path: str) -> None:
    for key, value in overriding_config.items():
        if is_object(value) and key in config:
            path = f"{parent_path}.{key}" if parent_path else key
            if not is_object(config[key]):
                raise ConfigError(
                    f"Property '{path}' cannot be merged: it is an object in one config source, but not in another."
                )
            _override_level(config[key], value, path)
        else:
            # scalars, arrays, arrays of objects, and new objects replace the previous value
            config[key] = copy.deepcopy(value)


def merge(base_config: ConfigObject, *overriding_configs: ConfigObject) -> ConfigObject:
    """
    Merges the configs. Objects are merged recursively, other values (scalars, arrays, and arrays of objects) are
    replaced by the values from the later configs.

    :return: new config object, the merged configs are not changed
    """
    final_config = copy.deepcopy(base_config)
    for overriding_config in overriding_configs:
        _override_level(final_config, overriding_config, "")
    return final_config
