from __future__ import annotations

from pathlib import Path

import pytest
from typer.testing import CliRunner

from onecall_ai.analyzer.models import (
    BuildInfo,
    BuildMetadata,
    BuildTool,
    FrameworkInfo,
    FrameworkType,
    JavaSourceInfo,
    JavaVersionInfo,
    ProjectAnalysis,
    ValidatedProject,
)
from onecall_ai.cli.main import app

runner = CliRunner()


def test_analyze_cli_prints_validation_result(tmp_path: Path) -> None:
    project = tmp_path / "sample-project"
    project.mkdir()
    (project / "build.gradle").touch()
    (project / "settings.gradle").write_text(
        'rootProject.name = "cli-gradle-project"',
        encoding="utf-8",
    )

    result = runner.invoke(app, ["analyze", str(project)])

    assert result.exit_code == 0
    assert "Project validation completed." in result.output
    assert f"Project Path : {project.resolve()}" in result.output
    assert "Build Files  : build.gradle, settings.gradle" in result.output
    assert "Build Tool   : Gradle" in result.output
    assert "Project Name : cli-gradle-project" in result.output
    assert "Framework    : Unknown" in result.output
    assert "Java Version : Unknown" in result.output
    assert "Warnings     : 0" in result.output


def test_analyze_cli_prints_maven_build_tool(tmp_path: Path) -> None:
    project = tmp_path / "maven-project"
    project.mkdir()
    (project / "pom.xml").write_text(
        "<project><artifactId>cli-maven-project</artifactId></project>",
        encoding="utf-8",
    )

    result = runner.invoke(app, ["analyze", str(project)])

    assert result.exit_code == 0
    assert "Build Tool   : Maven" in result.output
    assert "Project Name : cli-maven-project" in result.output
    assert "Framework    : Unknown" in result.output
    assert "Java Version : Unknown" in result.output
    assert "Warnings     : 0" in result.output


def test_analyze_cli_prints_settings_only_warning(tmp_path: Path) -> None:
    project = tmp_path / "settings-project"
    project.mkdir()
    (project / "settings.gradle").write_text(
        'rootProject.name = "cli-settings-project"',
        encoding="utf-8",
    )

    result = runner.invoke(app, ["analyze", str(project)])

    assert result.exit_code == 0
    assert "Build Tool   : Gradle" in result.output
    assert "Project Name : cli-settings-project" in result.output
    assert "Framework    : Unknown" in result.output
    assert "Warnings     : 1" in result.output
    assert (
        "* Gradle settings file was found, but no Gradle build file exists."
        in result.output
    )


def test_analyze_cli_returns_non_zero_for_invalid_path(tmp_path: Path) -> None:
    result = runner.invoke(app, ["analyze", str(tmp_path / "missing")])

    assert result.exit_code != 0
    assert "Error: Project path does not exist:" in result.output


def test_analyze_cli_does_not_print_traceback(tmp_path: Path) -> None:
    result = runner.invoke(app, ["analyze", str(tmp_path / "missing")])

    assert result.exit_code != 0
    assert "Traceback" not in result.output


def test_analyze_cli_prints_spring_boot_framework(tmp_path: Path) -> None:
    project = tmp_path / "spring-project"
    project.mkdir()
    (project / "build.gradle").write_text(
        'plugins {\n    id "org.springframework.boot"\n}',
        encoding="utf-8",
    )

    result = runner.invoke(app, ["analyze", str(project)])

    assert result.exit_code == 0
    assert "Framework    : Spring Boot" in result.output


def test_analyze_cli_prints_maven_spring_boot_framework(tmp_path: Path) -> None:
    project = tmp_path / "maven-spring-project"
    project.mkdir()
    (project / "pom.xml").write_text(
        (
            "<project><artifactId>maven-spring-project</artifactId><parent>"
            "<groupId>org.springframework.boot</groupId>"
            "</parent></project>"
        ),
        encoding="utf-8",
    )

    result = runner.invoke(app, ["analyze", str(project)])

    assert result.exit_code == 0
    assert "Build Tool   : Maven" in result.output
    assert "Framework    : Spring Boot" in result.output


def test_analyze_cli_prints_gradle_java_version(tmp_path: Path) -> None:
    project = tmp_path / "gradle-java-project"
    project.mkdir()
    (project / "build.gradle.kts").write_text(
        (
            "java {\n    toolchain {\n"
            "        languageVersion.set(JavaLanguageVersion.of(21))\n"
            "    }\n}"
        ),
        encoding="utf-8",
    )

    result = runner.invoke(app, ["analyze", str(project)])

    assert result.exit_code == 0
    assert "Java Version : 21" in result.output


def test_analyze_cli_prints_maven_java_version_and_conflict_warning(
    tmp_path: Path,
) -> None:
    project = tmp_path / "maven-java-project"
    project.mkdir()
    (project / "pom.xml").write_text(
        (
            "<project><properties>"
            "<java.version>11</java.version>"
            "<maven.compiler.release>17</maven.compiler.release>"
            "</properties></project>"
        ),
        encoding="utf-8",
    )

    result = runner.invoke(app, ["analyze", str(project)])

    assert result.exit_code == 0
    assert "Java Version : 17" in result.output
    assert "Warnings     : 1" in result.output
    assert "Conflicting Java versions were found" in result.output


def test_analyze_cli_renders_analyzer_service_result(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[str] = []
    analysis = ProjectAnalysis(
        project=ValidatedProject(
            path=Path("/service-project"),
            build_files=("build.gradle",),
        ),
        build=BuildInfo(tool=BuildTool.GRADLE),
        metadata=BuildMetadata(project_name="service-project"),
        framework=FrameworkInfo(framework=FrameworkType.UNKNOWN),
        java_version=JavaVersionInfo(version=None, source=None),
        java_sources=JavaSourceInfo(source_roots=(), source_files=()),
        warnings=("service warning",),
    )

    def analyze(path: str) -> ProjectAnalysis:
        calls.append(path)
        return analysis

    monkeypatch.setattr("onecall_ai.cli.analyze.analyze_project", analyze)

    result = runner.invoke(app, ["analyze", "input-project"])

    assert result.exit_code == 0
    assert calls == ["input-project"]
    assert "Project Path : /service-project" in result.output
    assert "Project Name : service-project" in result.output
    assert "Java Version : Unknown" in result.output
    assert "Warnings     : 1" in result.output
    assert "* service warning" in result.output


def test_analyze_cli_prints_java_source_scanner_warning(tmp_path: Path) -> None:
    project = tmp_path / "invalid-source-root-project"
    project.mkdir()
    (project / "build.gradle").touch()
    source_root = project / "src/main/java"
    source_root.parent.mkdir(parents=True)
    source_root.touch()

    result = runner.invoke(app, ["analyze", str(project)])

    assert result.exit_code == 0
    assert "Warnings     : 1" in result.output
    assert (
        "* Java source root is not a directory: src/main/java."
        in result.output
    )


def test_analyze_cli_prints_package_analyzer_warning(tmp_path: Path) -> None:
    project = tmp_path / "package-warning-project"
    project.mkdir()
    (project / "build.gradle").touch()
    source_file = project / "src/main/java/wrong/Sample.java"
    source_file.parent.mkdir(parents=True)
    source_file.write_text(
        "package com.example; class Sample {}",
        encoding="utf-8",
    )

    result = runner.invoke(app, ["analyze", str(project)])

    assert result.exit_code == 0
    assert "Warnings     : 1" in result.output
    assert (
        "* Package path does not match declaration 'com.example': "
        "wrong/Sample.java."
        in result.output
    )
