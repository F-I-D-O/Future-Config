
# Testing
All tests of the Python implementation of Future Config are in the [`tests`](tests) directory, outside the package, so they are not installed with it. They are run by [pytest](https://docs.pytest.org/), which is configured in [`pyproject.toml`](pyproject.toml).

## Running the tests
The tests require Python 3.13 or newer. Install the package as editable, together with the `test` dependency group, and run pytest from the `python` directory:

```bash
cd python
pip install -e . --group test
pytest
```

The `--group` argument requires pip 25.1 or newer. With [uv](https://docs.astral.sh/uv/), no installation step is needed:

```bash
cd python
uv run --group test pytest
```

A single test file or a single test is selected the usual way, e.g. `pytest tests/test_typing.py` or `pytest tests/test_typing.py::test_integers`.

The tests have to be run from a checkout of the whole repository, because they use the config files from the [`test-data`](../test-data) directory in the repository root.

## Test files
The tests are counterparts of the [C++ tests](../cpp/test): the C++ test files have Python test files with the same tests, in the same order and with the same names (in snake case), plus a few Python specific tests. When a test is added or changed in one implementation, the other one should follow.

| Test file | C++ counterpart | What is tested |
|---|---|---|
| [`test_config_object.py`](tests/test_config_object.py) | `config_object_test.cpp` | reading the values from the config object |
| [`test_typing.py`](tests/test_typing.py) | `typing_test.cpp` | types of the parsed values, conversion to the types of the master config, paths, text of the floating point numbers |
| [`test_object_array.py`](tests/test_object_array.py) | `object_array_test.cpp` | arrays of objects |
| [`test_merger.py`](tests/test_merger.py) | `merger_test.cpp` | merging of the config objects |
| [`test_resolver.py`](tests/test_resolver.py) | `resolver_tests.cpp` | variables |
| [`test_binding.py`](tests/test_binding.py) | `binding_test.cpp` | binding of the config sources to the objects of the configuration, configs of the dependencies |
| [`test_command_line_parser.py`](tests/test_command_line_parser.py) | `command_line_parser_test.cpp` | command line arguments |
| [`test_config_logging.py`](tests/test_config_logging.py) | `config_logging_test.cpp` | config log, including its exact text |
| [`test_builder.py`](tests/test_builder.py) | `bulider_tests.cpp` | generated config classes |
| [`test_builder_runner.py`](tests/test_builder_runner.py) | builder tests in CMake | `fconfig_builder` command: arguments, output files, errors |
| [`test_configuration.py`](tests/test_configuration.py) | `configuration_tests.cpp` | `fconfig.load` end to end |

[`tests/common.py`](tests/common.py) contains the helpers shared by the tests (the counterpart of `cpp/test/common.h`), e.g., the comparison of two config objects including the types of the values. It is importable as `common` because the `tests` directory is added to the Python path by the pytest configuration.

Some C++ tests have no Python counterpart: the compile time tests (`compile_time_tests.cpp`), the test of copying the load options (`load_options_copy_test.cpp`), the tests of the CMake functions, and the range checks of the narrow integer types. The tests of the YAML details where the YAML libraries differ follow the behaviour of the Python library; these differences are listed in the [README](README.md#differences-from-the-c-implementation).

## Test data
- **Config files** are in the [`test-data`](../test-data) directory in the repository root, as they are shared with the C++ implementation. A change of these files affects the tests of both implementations.
- **Expected outputs of the builder** are in [`tests/data/builder`](tests/data/builder), one Python module for each builder test. The builder tests generate the config module into a temporary directory and compare it with the expected module as text, so a change of the template ([`src/fconfig/data/config.py.jinja`](src/fconfig/data/config.py.jinja)) requires an update of these files. The `data` directory is excluded from the test collection, because some of the expected modules have names that pytest would take for tests.

Short configs used by a single test are written directly in the test, as YAML strings.

## How the tests work with the generated code
The end-to-end tests ([`test_configuration.py`](tests/test_configuration.py)) do what a user of the library does: they create a project package with a master config in a temporary directory, run the builder on it, import the generated module and load the config with `fconfig.load`. The temporary directory is added to the Python path only for the duration of the test.

The config log is tested through the `fconfig` logger, using the `caplog` fixture of pytest. The expected texts are the same as in the C++ tests.
