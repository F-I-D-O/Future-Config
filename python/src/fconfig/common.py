from pathlib import Path

from fconfig.errors import ConfigError


def check_path(path: Path) -> Path:
    """
    Checks that the file exists.

    :return: the canonical path to the file
    :raises ConfigError: if the file does not exist
    """
    absolute_path = path.absolute()
    if not absolute_path.exists():
        message = f"File does not exists: {path} "
        if absolute_path != path:
            message += f" absolute path: {absolute_path}"
        raise ConfigError(message)
    return path.resolve(strict=True)
