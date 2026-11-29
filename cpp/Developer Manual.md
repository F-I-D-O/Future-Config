
# Testing
There are many types of tests in the C++ implementation of Future Config. All tests are located in the `test` directory.

All **unit tests** can be executed by running ctest. The unit tests include:

- C++ tests: these can be also executed by running the `test_run` target
- CMake tests

The config files used by the C++ tests are in the [`test-data`](../test-data) directory in the repository root, as they are shared with the other implementations. Only the C++ specific test data (the expected outputs of the builder) are in [`data/test`](data/test). Both are copied to the `data/test` directory next to the `test_run` executable.

## Static analysis
Two checks run when the `test_run` target is built, and a finding is a build error. Both use the LLVM tools:

- **Includes** ([clang-tidy](https://clang.llvm.org/extra/clang-tidy/), configured in [`.clang-tidy`](.clang-tidy)): the `misc-include-cleaner` check requires that every used symbol is provided by a directly included header, and that every included header is used. This prevents code that compiles only with some standard libraries, because of their transitive includes.
- **Exported symbols** (clang-query, rules in [`test/cmake/missing_exports.query`](test/cmake/missing_exports.query)): everything declared in a public header (`include/future-config`) and defined in a source file has to have the `FUTURE_CONFIG_EXPORT` macro, either itself or its class. Without the macro, the symbol is missing in the shared library on Windows, while on Linux it works. What is not a part of the API belongs to an internal header in `src` (e.g., [`src/common_internal.h`](src/common_internal.h)).

The checks require clang-tidy 17 or newer, clang-query from the same LLVM installation, and a Makefile or Ninja generator; the configuration fails otherwise. They can be turned off by setting `FCONFIG_ENABLE_CLANG_TIDY` to `OFF` (the platform tests do that).

Limitations:

- The include check analyses the `.cpp` files of the `test_run` target (all library sources and tests), not the headers on their own and not `src/builder_runner.cpp`. Code in a preprocessor branch of another platform is not checked.
- The export check does not cover friend declarations and `extern template` declarations.

## Platform tests
Additionally, there are platform tests that check the library on all supported platforms and compilers. They are run by a CMake script, [`test/run_tests.cmake`](test/run_tests.cmake):

```bash
cmake -P test/run_tests.cmake
```

There are three suites, each with several variants:

- Main tests (`main`): test the configuration, build and unit tests.
- Usage tests (`usage`): test the usage of the library in a client project, with the library installed either by CMake or by vcpkg.
- Vcpkg tests (`vcpkg`): test the installation of the vcpkg port for various triplets.

The variants are run as follows:

- **Linux variants** (current GCC, GCC 11) run in containers, so they can be run on any system. The container images are built automatically from [`test/docker/Dockerfile`](test/docker/Dockerfile). The first run takes longer, because the images are built, including the library dependencies.
- **Windows variants** (MSVC) run natively, so they are skipped if the script is not run on Windows.

Requirements:

- CMake and a running Docker (with Linux containers) on all systems,
- on Windows, additionally Visual Studio and vcpkg, with the `VCPKG_ROOT` environment variable set to the root directory of the vcpkg installation.
    - The Windows variants use the default CMake generator, which has to be a Visual Studio generator. If the CMake version is older than the installed Visual Studio, CMake does not know it and falls back to `NMake Makefiles`: update CMake in that case (Visual Studio 2026 requires CMake 4.2 or newer).
    - The dependencies are built from the ports of this vcpkg installation, so it has to be up to date (`fkyaml` port from March 2026 or newer).

No other setup is needed: the tests install the library dependencies themselves, into their build directories (`ctest-build`), and the vcpkg installation is not modified. Administrator rights are not needed.

The script can be configured by variables passed with `-D` before the `-P` argument:

| Variable | Meaning | Default |
|---|---|---|
| `FCONFIG_TEST_SUITES` | list of suites to run | `main;usage;vcpkg` |
| `FCONFIG_TEST_VARIANTS` | regular expression selecting the variants by name, e.g. `gcc-11` or `^usage-windows` | all variants |
| `FCONFIG_TEST_LIST_ONLY` | if `ON`, the selected variants are only listed | `OFF` |
| `FCONFIG_TEST_SUBMIT` | if `OFF`, the results are not submitted to CDash | `ON` |

For example, to run the usage tests with GCC 11 without submitting the results:

```bash
cmake -D FCONFIG_TEST_SUITES=usage -D FCONFIG_TEST_VARIANTS=gcc-11 -D FCONFIG_TEST_SUBMIT=OFF -P test/run_tests.cmake
```

The script prints a summary with the result of each variant and fails if any variant fails. The output of each variant is saved in `ctest-build/logs`.