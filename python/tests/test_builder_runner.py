"""Tests of the builder command, the counterpart of the builder tests in `cpp/test/CMakeLists.txt`."""

from pathlib import Path

import pytest

from common import TEST_DATA_DIR
from fconfig.builder_runner import main


def create_project(directory: Path, config_yaml: str = "test_par: 1\n") -> tuple[Path, Path]:
    """
    Creates a project package with a main config.

    :return: the directory of the package and the path to the main config
    """
    source_dir = directory / "sample_project"
    config_path = source_dir / "data" / "config.yaml"
    config_path.parent.mkdir(parents=True)
    config_path.write_text(config_yaml, encoding="utf-8")
    return source_dir, config_path


def test_missing_config_file(capsys: pytest.CaptureFixture):
    with pytest.raises(SystemExit) as exit_info:
        main(["--name", "test", "--source_dir", "src"])

    assert exit_info.value.code != 0
    assert "-m/--main" in capsys.readouterr().err


def test_success(tmp_path: Path):
    source_dir, config_path = create_project(tmp_path)

    exit_code = main(["--name", "sample_project", "--source_dir", str(source_dir), "--main", str(config_path)])

    assert exit_code == 0
    generated_module = (source_dir / "config" / "sample_project_config.py").read_text(encoding="utf-8")
    assert "class SampleProjectConfig:" in generated_module
    assert "    test_par: int\n" in generated_module
    # the main config is loaded by default from the package
    assert 'get_resource_path(__package__.rpartition(".")[0], "data/config.yaml")' in generated_module
    assert (source_dir / "config" / "__init__.py").exists()


def test_multiple_main_configs_and_dependency(tmp_path: Path):
    source_dir, config_path = create_project(tmp_path, "name: app\nparent_config:\n  extra: main_value\n")
    other_config_path = config_path.with_name("other.yaml")
    other_config_path.write_text("other: ./results\n", encoding="utf-8")
    dependency_config_path = TEST_DATA_DIR / "binding" / "dependency.yaml"

    exit_code = main([
        "-n", "sample_project", "-s", str(source_dir), "-m", str(config_path), "-m", str(other_config_path),
        f"{dependency_config_path},parent_config,parent_lib.config.parent_lib_config",
    ])  # fmt: skip

    assert exit_code == 0
    generated_module = (source_dir / "config" / "sample_project_config.py").read_text(encoding="utf-8")
    assert "from parent_lib.config.parent_lib_config import ParentLibConfig\n" in generated_module
    assert "    parent_config: ParentLibConfig\n" in generated_module
    assert "    other: Path\n" in generated_module
    # only the main configs are loaded by default
    assert '"data/config.yaml"' in generated_module
    assert '"data/other.yaml"' in generated_module
    assert "dependency.yaml" not in generated_module


def test_main_config_outside_source_dir_fails(tmp_path: Path, capsys: pytest.CaptureFixture):
    source_dir, _ = create_project(tmp_path)

    exit_code = main(["-n", "sample_project", "-s", str(source_dir), "-m", str(TEST_DATA_DIR / "config.yaml")])

    assert exit_code == 1
    assert "is not in the source directory" in capsys.readouterr().err
    assert not (source_dir / "config").exists()


def test_missing_main_config_fails(tmp_path: Path, capsys: pytest.CaptureFixture):
    source_dir, config_path = create_project(tmp_path)

    exit_code = main(["-n", "sample_project", "-s", str(source_dir), "-m", str(config_path.with_name("missing.yaml"))])

    assert exit_code == 1
    assert "Configuration file does not exist" in capsys.readouterr().err


def test_invalid_main_config_fails(tmp_path: Path, capsys: pytest.CaptureFixture):
    source_dir, config_path = create_project(tmp_path, "array: []\n")

    exit_code = main(["-n", "sample_project", "-s", str(source_dir), "-m", str(config_path)])

    assert exit_code == 1
    assert "empty array" in capsys.readouterr().err
