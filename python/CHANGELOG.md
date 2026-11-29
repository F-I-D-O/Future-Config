# 2.0.0
The Python implementation is rewritten to be aligned with the C++ implementation (0.3.0). The config files, the generated config classes, and the API are not compatible with the previous versions.

## Added

- YAML config files, parsed by the py-yaml12 library (YAML 1.2 Core schema)
- Typed config values: string, int, float, bool, and path. The generated config classes have typed members
- The master config determines the types: values from local config files and the command line are converted to the type of the key in the master config, or rejected with an error naming the property and the source
- Path type: values in an unambiguous path form or tagged with `!path` are paths (`pathlib.Path` members in the generated classes). Relative paths are made absolute while loading: the base is the directory of the config file the value comes from, or the working directory for the command line
- Arrays of objects: a `<Path>Item` class is generated for the items. An array from a later source replaces the whole array
- Variables in the `${path.to.value}` form, usable inside strings, paths, array items, and items of arrays of objects
- Command line arguments as a config source: `--key value`, switches for boolean properties, and allowed arguments for the arguments processed by the application
- Binding config sources to objects: a bind path can be set for local config files and command line arguments. Dependency configs are bound to their key in the main config, and their variables follow the bind path
- Config logging: four levels (`none`, `sources`, `values`, `chain`) set by the `--fconfig_log` command line argument or in `LoadOptions`, written to the `fconfig` logger
- `fconfig.load(ConfigClass, LoadOptions(...))` function and the config definitions (`ConfigDefinition`, `DependencyConfigDefinition`, `CommandLineConfigDefinition`) for a custom load order
- `fconfig_builder` command (also `python -m fconfig`) with the same arguments as the C++ builder, including multiple main configs
- `ConfigError` exception for all errors in the configuration
- README

## Changed

- Python 3.13 or newer is required
- The config classes are generated to a single module, `<package>/config/<name>_config.py`, with a class for each object
- The master config is `<package>/data/config.yaml` by default (was `<package>/resources/config.cfg`)
- Arrays from a later config source replace the whole array (the items were merged by their index)
- Errors raise exceptions instead of terminating the program
- Packaging: `pyproject.toml` with the hatchling backend replaces `setup.py`. The tests are not a part of the package
- Jinja2 is used for the templates instead of Mako

## Removed

- The legacy config file format (`.cfg` files), including the `$variable` references and the string concatenation by `+`
- `configuration.generate_config()` (replaced by the `fconfig_builder` command)
- The config loaded when the generated module is imported, and the `config` global in the generated module
- The `-lc` command line argument (replaced by `LoadOptions.local_config_path`), and its processing when `fconfig` is imported
- Logging configuration (`logging.basicConfig`) when `fconfig` is imported
- Dependencies on `Mako`, `setuptools`, `typing`, and `pytest`


# 1.1.0

## Changed
- `loader.get_config_content_from_resource`
    - `sys.exit()` changed to exceptions
    - `config_name` param is no longer ignored
- only one template is now used internally for bth root and normal config file
    
## Added
- docstring comments for several methods:
    - `loader.get_config_content_from_resource`
- support for negative numbers
- support for one letter names/keys
    
## Fixed
- array generation in builder for root file
- array of objects building

## Tests
- new test for correct variable overiding added to `resolver_test.py`: `test_config_override`
- builder tests
- builder complete test (test the whole process from parsing to building)
- special test based on issue #40 (https://github.com/F-I-D-O/Future-Config/issues/40)