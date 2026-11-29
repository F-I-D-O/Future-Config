# 0.3.0

## Added

- Typed config values: scalars are stored as string, int, float, or bool according to the YAML 1.2 Core schema instead of as text
- The master config determines the types: values from local config files and the command line are converted to the type of the key in the master config, or rejected with an error naming the property and the source
- Path type: values in an unambiguous path form or tagged with `!path` are stored as `std::filesystem::path`, and the generated config classes have `std::filesystem::path` members. The `!!str` tag keeps a string
- Relative paths are made absolute while loading: the base is the directory of the config file the value comes from, or the working directory for the command line
- Arrays of objects: new `std::vector<Config_object>` alternative of `config_property_value`, `Config_object::get_object_array()`, and a generated `<Path>_item` class with a vector member. An array from a later source replaces the whole array
- Dependency configs: the config of a dependency is bound to its key in the main config, and the dependency class name is determined from the dependency config header name
- Binding config sources to objects: a bind path can be set for local config files and command line arguments (`bind_config()`, `rebase_variables()`). Variables in a bound config follow the bind path
- Config logging: four levels (`none`, `sources`, `values`, `chain`) set by the `--fconfig_log` command line argument or in `Load_options`. The config sources and the value tree with origins and overwrite chains are logged using spdlog
- Command line switches: boolean properties can be set to true by passing just the key without a value
- Command line arguments processed by the application can be listed as allowed arguments (`--help` and `--version` are always allowed)
- New `setup_fconfig()` CMake function that sets up the config for the given targets, and `generate_master_config_headers()`. The main configs are loaded automatically from the generated config paths
- Support for multiple main configs in the config builder
- GCC 11 support: the fmt library is used automatically when the standard library has no `<format>` header, and it is propagated to the clients
- Static analysis run when the test target is built (`FCONFIG_ENABLE_CLANG_TIDY`, on by default): clang-tidy `misc-include-cleaner` and a clang-query check that everything declared in the public headers is exported
- CMake presets
- Tests for the CMake functions

## Changed

- YAML parsing switched from yaml-cpp to fkYAML. `Config_object` can no longer be constructed from a YAML node, and no YAML library type is in the public headers
- `get<T>()` requires a matching type and checks the integer range
- Configuration loading is based on the new `Load_options` struct
- Unknown and ambiguous command line keys now raise an exception
- Null values, empty arrays, and an empty master config (main or dependency) now raise an error, both when the config is loaded and in the builder
- The builder resolves variables and takes the property types from the stored values
- `Config_definition` constructor is no longer explicit
- The builder runner no longer accepts an empty config path, and `copy_master_config()` fails if `CONFIG_PATHS` is empty
- `copy_master_config()`: default install path changed
- Master configs use the resource system instead of a plain path
- Floats are converted to text by `std::to_chars`, so the result is the same for all compilers and standard libraries
- Platform tests rewritten as a CMake script (`test/run_tests.cmake`) replacing the PowerShell scripts: Linux variants run in Docker containers, Windows variants run natively, and the dependencies and the library are installed into the build directories
- Line endings normalized to LF

## Removed

- `Scalar_type`, `join()`, and `parse_dependency_config_definitions()` removed from the public `common.h` (moved to the internal headers), as they were not exported
- `builderRunner.cmake` (replaced by `setupFunctions.cmake`)
- WSL test setup with GCC 11 from mamba

## Fixed

- Loading of a config containing an array failed in the variable resolver
- The builder failed for an object with both scalar and array properties
- The number of the config source in the config parsing error message was always 1
- Clear error for a variable referring to an object, an array, or a value inside an array
- Windows: `get_resource_path()` and `get_running_executable_path()` are exported from the shared library, so the clients of the DLL can link
- Windows: the MSVC runtime library follows the vcpkg triplet
- `fmt/format.h` is included instead of `fmt/core.h`, which does not provide `fmt::format` since fmt 11
- Bug in `copy_master_config()`
- Missing and unused includes in all sources
- Build of the tests on GCC/Clang


# 0.2.1
## Added

- new section in README.md about WSL test environment setup


## Fixed

- cmake package version set
- project-specific cmake variables are used for config builder runner defaults instead of top-level ones.
- Config_object transformer refactored to prevent unreached code warnings.
- usage tests fixed so that failed library installation does not kill the test suite.
- dependecy installation added to usage tests.
- usage tests manual library installation: compiler now match the compiler of the client project.
- gcc11 test vcpkg toolchain fixed to pint to `usr/local/bin` instead of `/usr/bin`.
- mamba gcc11 installation script fixed to create the environment in the home directory instead of `/envs`
- Project versioning in CMakeLists.txt fixed


# 0.2.0

## Added

- Command line config definition: Added support for command line arguments to the config definition
- New `load()` function overload for tests that uses only the default config file (master config only)
- GCC-11 mamba installation script for testing (`cpp/test/vcpkg_gcc11/install_gcc-11-mamba.sh`)
- New test data for builder with hyphen in key (`cpp/data/test/builder/hyphen_in_key.h`)
- Usage test for GCC11
- Support for overlay triplets in usage tests

## Changed

- Builder name sanitizing: renamed `sanitize_root_object_name()` to `sanitize_key()` and now sanitizes all property keys, not just root object names
- Configuration loading interface: removed `FUTURE_CONFIG_EXPORT` from template functions `load_config()` and `load_config_for_builder()`
- Template generation now uses sanitized names (`property.name`) for struct members while preserving original keys for config access
- CMakeLists.txt: added `loading.h` to the install target
- Documentation: Manual.md replaced with Developer Manual.md

## Fixed

- Missing `#include <optional>` in `loading.h`
- Configuration loading bugs: fixed optional handling in `load_config()` to properly handle empty config definitions
- Format library detection logic: Format library detection now uses `__has_include` instead of compile-time flag, improving compatibility
- Gitignore pattern fixed (changed from `build*/` to `**/build/*`)

