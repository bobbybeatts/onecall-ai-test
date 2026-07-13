from __future__ import annotations

from pathlib import Path

import pytest

from onecall_ai.analyzer.exceptions import ProjectValidationError
from onecall_ai.analyzer.validator import validate_project


def create_project(root: Path, *build_files: str) -> Path:
    project = root / "sample-project"
    project.mkdir()

    for build_file in build_files:
        (project / build_file).touch()

    return project


def test_validates_gradle_project(tmp_path: Path) -> None:
    project = create_project(tmp_path, "build.gradle")

    result = validate_project(project)

    assert result.path == project.resolve()
    assert result.build_files == ("build.gradle",)


def test_validates_gradle_kotlin_dsl_project(tmp_path: Path) -> None:
    project = create_project(tmp_path, "build.gradle.kts")

    result = validate_project(project)

    assert result.build_files == ("build.gradle.kts",)


def test_validates_maven_project(tmp_path: Path) -> None:
    project = create_project(tmp_path, "pom.xml")

    result = validate_project(project)

    assert result.build_files == ("pom.xml",)


def test_validates_project_with_only_settings_gradle(tmp_path: Path) -> None:
    project = create_project(tmp_path, "settings.gradle")

    result = validate_project(project)

    assert result.build_files == ("settings.gradle",)


def test_returns_all_discovered_build_files(tmp_path: Path) -> None:
    project = create_project(
        tmp_path,
        "build.gradle",
        "pom.xml",
        "settings.gradle",
    )

    result = validate_project(project)

    assert result.build_files == (
        "build.gradle",
        "pom.xml",
        "settings.gradle",
    )


def test_validates_relative_path(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    project = create_project(tmp_path, "build.gradle")
    monkeypatch.chdir(tmp_path)

    result = validate_project(Path(project.name))

    assert result.path == project.resolve()


def test_rejects_missing_path(tmp_path: Path) -> None:
    missing_path = tmp_path / "missing"

    with pytest.raises(ProjectValidationError, match="Project path does not exist"):
        validate_project(missing_path)


def test_rejects_file_path(tmp_path: Path) -> None:
    file_path = tmp_path / "build.gradle"
    file_path.touch()

    with pytest.raises(ProjectValidationError, match="Project path is not a directory"):
        validate_project(file_path)


def test_rejects_unreadable_directory(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    project = create_project(tmp_path, "build.gradle")
    monkeypatch.setattr("onecall_ai.analyzer.validator.os.access", lambda *_: False)

    with pytest.raises(ProjectValidationError, match="Project path is not readable"):
        validate_project(project)


def test_rejects_directory_without_supported_build_file(tmp_path: Path) -> None:
    project = create_project(tmp_path, "pyproject.toml")

    with pytest.raises(ProjectValidationError, match="No supported build file was found"):
        validate_project(project)


def test_normalized_path_is_absolute(tmp_path: Path) -> None:
    project = create_project(tmp_path, "pom.xml")

    result = validate_project(project / ".." / project.name)

    assert result.path.is_absolute()
    assert result.path == project.resolve()


def test_build_file_order_is_stable(tmp_path: Path) -> None:
    project = create_project(
        tmp_path,
        "settings.gradle.kts",
        "pom.xml",
        "build.gradle.kts",
        "settings.gradle",
        "build.gradle",
    )

    result = validate_project(project)

    assert result.build_files == (
        "build.gradle",
        "build.gradle.kts",
        "pom.xml",
        "settings.gradle",
        "settings.gradle.kts",
    )


def test_does_not_search_child_directories(tmp_path: Path) -> None:
    project = create_project(tmp_path)
    child_project = project / "child"
    child_project.mkdir()
    (child_project / "build.gradle").touch()

    with pytest.raises(ProjectValidationError, match="No supported build file was found"):
        validate_project(project)


def test_ignores_symlinked_build_file(tmp_path: Path) -> None:
    project = create_project(tmp_path)
    build_file = tmp_path / "external-build.gradle"
    build_file.touch()
    (project / "build.gradle").symlink_to(build_file)

    with pytest.raises(ProjectValidationError, match="No supported build file was found"):
        validate_project(project)
