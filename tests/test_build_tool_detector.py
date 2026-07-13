from __future__ import annotations

from dataclasses import FrozenInstanceError
from pathlib import Path

import pytest

from onecall_ai.analyzer.detector import detect_build_tool
from onecall_ai.analyzer.models import BuildInfo, BuildTool, ValidatedProject

MISSING_GRADLE_BUILD_WARNING = (
    "Gradle settings file was found, but no Gradle build file exists."
)


def validated_project(*build_files: str) -> ValidatedProject:
    return ValidatedProject(path=Path("/sample-project"), build_files=build_files)


def test_detects_gradle_groovy_build() -> None:
    result = detect_build_tool(validated_project("build.gradle"))

    assert result == BuildInfo(tool=BuildTool.GRADLE)


def test_detects_gradle_kotlin_build() -> None:
    result = detect_build_tool(validated_project("build.gradle.kts"))

    assert result == BuildInfo(tool=BuildTool.GRADLE)


def test_detects_maven_build() -> None:
    result = detect_build_tool(validated_project("pom.xml"))

    assert result == BuildInfo(tool=BuildTool.MAVEN)


def test_prefers_gradle_groovy_build_over_maven() -> None:
    result = detect_build_tool(validated_project("build.gradle", "pom.xml"))

    assert result.tool is BuildTool.GRADLE
    assert result.warnings == ()


def test_prefers_gradle_kotlin_build_over_maven() -> None:
    result = detect_build_tool(validated_project("build.gradle.kts", "pom.xml"))

    assert result.tool is BuildTool.GRADLE
    assert result.warnings == ()


def test_detects_gradle_settings_only_with_warning() -> None:
    result = detect_build_tool(validated_project("settings.gradle"))

    assert result.tool is BuildTool.GRADLE
    assert result.warnings == (MISSING_GRADLE_BUILD_WARNING,)


def test_detects_gradle_kotlin_settings_only_with_warning() -> None:
    result = detect_build_tool(validated_project("settings.gradle.kts"))

    assert result.tool is BuildTool.GRADLE
    assert result.warnings == (MISSING_GRADLE_BUILD_WARNING,)


def test_keeps_settings_warning_when_maven_file_exists() -> None:
    result = detect_build_tool(validated_project("pom.xml", "settings.gradle"))

    assert result.tool is BuildTool.GRADLE
    assert result.warnings == (MISSING_GRADLE_BUILD_WARNING,)


def test_omits_warning_when_gradle_build_and_settings_exist() -> None:
    result = detect_build_tool(
        validated_project("build.gradle", "settings.gradle")
    )

    assert result.tool is BuildTool.GRADLE
    assert result.warnings == ()


def test_omits_warning_when_gradle_kotlin_build_and_settings_exist() -> None:
    result = detect_build_tool(
        validated_project("build.gradle.kts", "settings.gradle.kts")
    )

    assert result.tool is BuildTool.GRADLE
    assert result.warnings == ()


def test_build_info_is_immutable() -> None:
    result = BuildInfo(tool=BuildTool.GRADLE)

    with pytest.raises(FrozenInstanceError):
        result.tool = BuildTool.MAVEN


def test_rejects_validated_project_without_supported_build_file() -> None:
    project = validated_project("unsupported.build")

    with pytest.raises(
        ValueError,
        match="ValidatedProject does not contain a supported build file",
    ):
        detect_build_tool(project)
