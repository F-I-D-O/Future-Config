from importlib.resources import files
from pathlib import Path

from fconfig.errors import ConfigError


def get_resource_path(package: str, relative_path: str) -> Path:
    """
    Returns the path to a resource (data file) of a package.

    :param package: name of the package, e.g. `my_project`
    :param relative_path: path to the resource, relative to the directory of the package, e.g. `data/config.yaml`
    """
    if not package:
        raise ConfigError(
            f"The package of the resource '{relative_path}' is not known. The generated config classes have to be in "
            "the config package of the project package (<project package>.config), the config directory cannot be "
            "used as a top-level package."
        )
    return Path(str(files(package).joinpath(relative_path)))
