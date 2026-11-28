
# Testing
There are many types of tests in the C++ implementation of Future Config. All tests are located in the `test` directory.

All **unit tests** can be executed by running ctest. The unit tests include:

- C++ tests: these can be also executed by running the `test_run` target
- CMake tests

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