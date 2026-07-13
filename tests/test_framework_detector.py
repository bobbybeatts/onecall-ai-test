from __future__ import annotations

from dataclasses import FrozenInstanceError
from pathlib import Path

import pytest

from onecall_ai.analyzer.framework_detector import detect_framework
from onecall_ai.analyzer.models import (
    BuildInfo,
    BuildMetadata,
    BuildTool,
    FrameworkInfo,
    FrameworkType,
    ValidatedProject,
)


def detect_for_files(
    tmp_path: Path,
    build_tool: BuildTool,
    **files: str,
) -> FrameworkInfo:
    project_path = tmp_path / "sample-project"
    project_path.mkdir()

    for file_name, content in files.items():
        (project_path / file_name).write_text(content, encoding="utf-8")

    project = ValidatedProject(
        path=project_path,
        build_files=tuple(files),
    )
    build = BuildInfo(tool=build_tool)
    metadata = BuildMetadata(project_name="sample-project")

    return detect_framework(project, build, metadata)


def test_detects_gradle_plugins_dsl(tmp_path: Path) -> None:
    result = detect_for_files(
        tmp_path,
        BuildTool.GRADLE,
        **{
            "build.gradle": (
                'plugins {\n    id "org.springframework.boot" version "3.5.0"\n}'
            )
        },
    )

    assert result.framework is FrameworkType.SPRING_BOOT


def test_detects_gradle_kotlin_plugins_dsl(tmp_path: Path) -> None:
    result = detect_for_files(
        tmp_path,
        BuildTool.GRADLE,
        **{
            "build.gradle.kts": (
                'plugins {\n    id("org.springframework.boot") version "3.5.0"\n}'
            )
        },
    )

    assert result.framework is FrameworkType.SPRING_BOOT


def test_detects_one_line_gradle_plugins_dsl(tmp_path: Path) -> None:
    result = detect_for_files(
        tmp_path,
        BuildTool.GRADLE,
        **{
            "build.gradle.kts": (
                'plugins { id("org.springframework.boot") version "3.5.0" }'
            )
        },
    )

    assert result.framework is FrameworkType.SPRING_BOOT


def test_detects_gradle_apply_plugin(tmp_path: Path) -> None:
    result = detect_for_files(
        tmp_path,
        BuildTool.GRADLE,
        **{"build.gradle": "apply plugin: 'org.springframework.boot'"},
    )

    assert result.framework is FrameworkType.SPRING_BOOT


def test_ignores_commented_gradle_plugin(tmp_path: Path) -> None:
    result = detect_for_files(
        tmp_path,
        BuildTool.GRADLE,
        **{
            "build.gradle": (
                '// id "org.springframework.boot"\n'
                "/* apply plugin: 'org.springframework.boot' */"
            )
        },
    )

    assert result.framework is FrameworkType.UNKNOWN


def test_detects_maven_spring_boot_parent(tmp_path: Path) -> None:
    result = detect_for_files(
        tmp_path,
        BuildTool.MAVEN,
        **{
            "pom.xml": (
                "<project><parent>"
                "<groupId>org.springframework.boot</groupId>"
                "</parent></project>"
            )
        },
    )

    assert result.framework is FrameworkType.SPRING_BOOT


def test_detects_namespaced_maven_spring_boot_parent(tmp_path: Path) -> None:
    result = detect_for_files(
        tmp_path,
        BuildTool.MAVEN,
        **{
            "pom.xml": (
                '<project xmlns="http://maven.apache.org/POM/4.0.0">'
                "<parent><groupId>org.springframework.boot</groupId></parent>"
                "</project>"
            )
        },
    )

    assert result.framework is FrameworkType.SPRING_BOOT


def test_detects_maven_spring_boot_dependency(tmp_path: Path) -> None:
    result = detect_for_files(
        tmp_path,
        BuildTool.MAVEN,
        **{
            "pom.xml": (
                "<project><dependencies><dependency>"
                "<groupId>org.springframework.boot</groupId>"
                "</dependency></dependencies></project>"
            )
        },
    )

    assert result.framework is FrameworkType.SPRING_BOOT


def test_detects_namespaced_maven_spring_boot_dependency(tmp_path: Path) -> None:
    result = detect_for_files(
        tmp_path,
        BuildTool.MAVEN,
        **{
            "pom.xml": (
                '<project xmlns="http://maven.apache.org/POM/4.0.0">'
                "<dependencies><dependency>"
                "<groupId>org.springframework.boot</groupId>"
                "</dependency></dependencies></project>"
            )
        },
    )

    assert result.framework is FrameworkType.SPRING_BOOT


def test_returns_unknown_for_non_spring_gradle_project(tmp_path: Path) -> None:
    result = detect_for_files(
        tmp_path,
        BuildTool.GRADLE,
        **{"build.gradle": 'plugins { id "java" }'},
    )

    assert result.framework is FrameworkType.UNKNOWN


def test_returns_unknown_for_non_spring_maven_project(tmp_path: Path) -> None:
    result = detect_for_files(
        tmp_path,
        BuildTool.MAVEN,
        **{
            "pom.xml": (
                "<project><dependencies><dependency>"
                "<groupId>com.example</groupId>"
                "</dependency></dependencies></project>"
            )
        },
    )

    assert result.framework is FrameworkType.UNKNOWN


def test_ignores_maven_plugin_group(tmp_path: Path) -> None:
    result = detect_for_files(
        tmp_path,
        BuildTool.MAVEN,
        **{
            "pom.xml": (
                "<project><build><plugins><plugin>"
                "<groupId>org.springframework.boot</groupId>"
                "</plugin></plugins></build></project>"
            )
        },
    )

    assert result.framework is FrameworkType.UNKNOWN


def test_returns_unknown_for_invalid_maven_xml(tmp_path: Path) -> None:
    result = detect_for_files(
        tmp_path,
        BuildTool.MAVEN,
        **{"pom.xml": "<project><parent>"},
    )

    assert result.framework is FrameworkType.UNKNOWN


def test_does_not_use_maven_evidence_for_gradle_project(tmp_path: Path) -> None:
    result = detect_for_files(
        tmp_path,
        BuildTool.GRADLE,
        **{
            "build.gradle": 'plugins { id "java" }',
            "pom.xml": (
                "<project><parent>"
                "<groupId>org.springframework.boot</groupId>"
                "</parent></project>"
            ),
        },
    )

    assert result.framework is FrameworkType.UNKNOWN


def test_framework_info_is_immutable() -> None:
    info = FrameworkInfo(framework=FrameworkType.SPRING_BOOT)

    with pytest.raises(FrozenInstanceError):
        info.framework = FrameworkType.UNKNOWN
