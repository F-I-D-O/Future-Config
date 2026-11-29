import json
import keyword
import shutil
from collections.abc import Iterable, Mapping, Sequence
from importlib.resources import files
from pathlib import Path

from jinja2 import Environment

from fconfig.common import ConfigDefinition, DependencyConfigDefinition
from fconfig.config_object import ConfigObject, ConfigScalar, PathValue, is_array, is_object, is_object_array
from fconfig.errors import ConfigError

_TEMPLATE_PATH = "data/config.py.jinja"


def sanitize_key(key: str) -> str:
    """
    Creates a name usable in the generated code from a config key: hyphens are replaced by underscores, and an
    underscore is appended to the Python keywords.

    :raises ConfigError: if the result is not a valid Python identifier
    """
    name = key.replace("-", "_")
    if keyword.iskeyword(name):
        name += "_"
    if not name.isidentifier():
        raise ConfigError(
            f"The key '{key}' cannot be used in the generated config classes: '{name}' is not a valid Python "
            "identifier."
        )
    return name


def get_class_name(snake_case_name: str) -> str:
    """Creates a class name from a sanitized name in the snake case: `zoo_animals_item` becomes `ZooAnimalsItem`."""
    return "".join(part[0].upper() + part[1:] for part in snake_case_name.split("_") if part)


def _get_scalar_type(scalar: ConfigScalar) -> str:
    """Type of the member of the generated config class for the scalar value."""
    match scalar:
        case bool():
            return "bool"
        case str():
            return "str"
        case int():
            return "int"
        case float():
            return "float"
        case PathValue():
            return "Path"


def generate_dependency_config_map(config_definitions: Iterable[ConfigDefinition]) -> dict[str, tuple[str, str]]:
    """
    Creates the map of the dependency configs from the config definitions.

    :return: for each bind path of a dependency config, the module with the config classes of the dependency and the
        name of its root config class
    """
    dependency_config_map = {}
    for config_definition in config_definitions:
        if isinstance(config_definition, DependencyConfigDefinition):
            # The name of the dependency root config class is determined from the name of the dependency config
            # module, using the same rules as when generating the module: <name>.py contains the class <Name>.
            module_name = config_definition.module_path.rpartition(".")[2]
            dependency_config_map[config_definition.bind_path] = (
                config_definition.module_path,
                get_class_name(sanitize_key(module_name)),
            )
    return dependency_config_map


class Builder:
    """Generates the config classes for a config: one module with a class for each object of the config."""

    def __init__(
        self,
        config: ConfigObject,
        output_dir: Path,
        root_object_name: str,
        dependency_config_map: Mapping[str, tuple[str, str]] | None = None,
        main_config_paths: Sequence[str] = (),
    ) -> None:
        """
        :param config: config loaded by `load_config_for_builder`
        :param output_dir: directory of the generated module. Its content is deleted first.
        :param root_object_name: name of the generated module and (as a class name) of the root config class
        :param dependency_config_map: for each bind path of a dependency config, the module with the config classes
            of the dependency and the name of its root config class
        :param main_config_paths: paths to the main config files, relative to the directory of the project package
            (the parent directory of the output directory). They are loaded by default by the generated root class.
        """
        self.config = config
        self.output_dir = output_dir
        self.root_object_name = root_object_name
        self.dependency_config_map = {} if dependency_config_map is None else dependency_config_map
        self.main_config_paths = main_config_paths

    def build_config(self) -> Path:
        """
        Generates the module with the config classes.

        :return: path to the generated module
        """
        self._clean_build_dir()
        return self._generate_config()

    def _clean_build_dir(self) -> None:
        if self.output_dir.exists():
            shutil.rmtree(self.output_dir)

    def _get_template_data_for_class(
        self, config_object: ConfigObject, name: str, path: tuple[str, ...], template_data: dict, *, is_root: bool
    ) -> str:
        properties = []
        for child_key, child_value in config_object.items():
            child_path = (*path, child_key)
            property_data = {"key": child_key, "name": sanitize_key(child_key)}

            if is_object(child_value):
                # dependency configs are identified by the full path of the object they are bound to
                child_path_string = ".".join(child_path)
                if child_path_string in self.dependency_config_map:
                    module, child_class_name = self.dependency_config_map[child_path_string]
                    template_data["imports"].append({"module": module, "class_name": child_class_name})
                else:
                    child_class_name = self._get_template_data_for_class(
                        child_value, sanitize_key(child_key), child_path, template_data, is_root=False
                    )
                property_data |= {"mode": "object", "type": child_class_name}
            elif is_object_array(child_value):
                # The class for the items is generated from the first item, all items have the same keys and types.
                # The name of the class contains the whole path, so that it is unique.
                item_class_name = self._get_template_data_for_class(
                    child_value[0],
                    sanitize_key(f"{'_'.join(child_path)}_item"),
                    child_path,
                    template_data,
                    is_root=False,
                )
                property_data |= {"mode": "object_array", "type": item_class_name}
            elif is_array(child_value):
                property_data |= {"mode": "array", "type": _get_scalar_type(child_value[0])}
            else:
                property_data |= {"mode": "scalar", "type": _get_scalar_type(child_value)}

            if property_data["type"] == "Path":
                template_data["uses_path"] = True
            properties.append(property_data)

        class_name = get_class_name(name)
        used_class_names = [class_data["class_name"] for class_data in template_data["classes"]]
        used_class_names += [import_data["class_name"] for import_data in template_data["imports"]]
        if class_name in used_class_names:
            raise ConfigError(
                f"The config class name '{class_name}' is used for more than one object, the last one is "
                f"'{'.'.join(path)}'. The classes are named by the keys of the objects, so the keys of the objects "
                "have to be unique in the whole configuration."
            )
        template_data["classes"].append({"class_name": class_name, "properties": properties, "is_root": is_root})
        return class_name

    def _generate_config(self) -> Path:
        module_name = sanitize_key(self.root_object_name)

        template_data = {
            "imports": [],
            "classes": [],
            "config_paths": self.main_config_paths,
            # the paths of the main config files are paths too
            "uses_path": bool(self.main_config_paths),
        }
        self._get_template_data_for_class(self.config, module_name, (), template_data, is_root=True)

        # remove newlines after the control statements and whitespace before them
        environment = Environment(trim_blocks=True, lstrip_blocks=True, keep_trailing_newline=True)
        environment.filters["python_string"] = lambda text: json.dumps(text, ensure_ascii=False)
        config_template = environment.from_string(
            files("fconfig").joinpath(_TEMPLATE_PATH).read_text(encoding="utf-8")
        )

        self.output_dir.mkdir(parents=True)
        (self.output_dir / "__init__.py").touch()
        output_path = self.output_dir / f"{module_name}.py"
        output_path.write_text(config_template.render(template_data), encoding="utf-8")
        return output_path
