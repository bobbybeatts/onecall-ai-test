from __future__ import annotations

from dataclasses import FrozenInstanceError
from pathlib import Path

import pytest

from onecall_ai.analyzer import analyze_project
from onecall_ai.analyzer.exceptions import ProjectValidationError
from onecall_ai.analyzer.models import (
    BuildInfo,
    BuildMetadata,
    BuildTool,
    FrameworkInfo,
    FrameworkType,
    JavaSourceInfo,
    JavaVersionInfo,
    JavaVersionSource,
    PackageAnalysis,
    ProjectAnalysis,
    ValidatedProject,
)


def test_analyzes_gradle_project_with_existing_components(tmp_path: Path) -> None:
    project_path = tmp_path / "gradle-project"
    project_path.mkdir()
    (project_path / "settings.gradle").write_text(
        'rootProject.name = "service-gradle"',
        encoding="utf-8",
    )
    (project_path / "build.gradle").write_text(
        (
            'plugins { id "org.springframework.boot" }\n'
            "sourceCompatibility = JavaVersion.VERSION_17"
        ),
        encoding="utf-8",
    )
    source_file = project_path / "src/main/java/Sample.java"
    source_file.parent.mkdir(parents=True)
    source_file.touch()

    result = analyze_project(project_path)

    assert result.project.path == project_path.resolve()
    assert result.project.build_files == ("build.gradle", "settings.gradle")
    assert result.build == BuildInfo(tool=BuildTool.GRADLE)
    assert result.metadata == BuildMetadata(project_name="service-gradle")
    assert result.framework == FrameworkInfo(
        framework=FrameworkType.SPRING_BOOT
    )
    assert result.java_version == JavaVersionInfo(
        version="17",
        source=JavaVersionSource.GRADLE_SOURCE_COMPATIBILITY,
    )
    assert result.java_sources.source_files == (source_file,)
    assert result.packages.packages[0].source_files == (source_file,)
    assert result.packages.packages[0].package_name is None
    assert result.warnings == ()


def test_analyzes_maven_project_and_aggregates_warnings(tmp_path: Path) -> None:
    project_path = tmp_path / "maven-project"
    project_path.mkdir()
    (project_path / "pom.xml").write_text(
        (
            "<project><artifactId>service-maven</artifactId>"
            "<parent><groupId>org.springframework.boot</groupId></parent>"
            "<properties><java.version>11</java.version>"
            "<maven.compiler.release>17</maven.compiler.release>"
            "</properties></project>"
        ),
        encoding="utf-8",
    )

    result = analyze_project(project_path)

    assert result.build.tool is BuildTool.MAVEN
    assert result.metadata.project_name == "service-maven"
    assert result.framework.framework is FrameworkType.SPRING_BOOT
    assert result.java_version.version == "17"
    assert result.warnings == result.java_version.warnings
    assert len(result.warnings) == 1
    assert "Conflicting Java versions were found" in result.warnings[0]


def test_preserves_unknown_java_version(tmp_path: Path) -> None:
    project_path = tmp_path / "unknown-java-project"
    project_path.mkdir()
    (project_path / "build.gradle").write_text(
        'plugins { id "java" }',
        encoding="utf-8",
    )

    result = analyze_project(project_path)

    assert result.java_version == JavaVersionInfo(version=None, source=None)


def test_calls_components_once_in_pipeline_order(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[str] = []
    project = ValidatedProject(
        path=Path("/sample-project"),
        build_files=("build.gradle",),
    )
    build = BuildInfo(tool=BuildTool.GRADLE, warnings=("build warning",))
    metadata = BuildMetadata(project_name="sample-project")
    framework = FrameworkInfo(framework=FrameworkType.UNKNOWN)
    java_version = JavaVersionInfo(
        version="17",
        source=JavaVersionSource.GRADLE_SOURCE_COMPATIBILITY,
        warnings=("java warning",),
    )
    java_sources = JavaSourceInfo(
        source_roots=(Path("/sample-project/src/main/java"),),
        source_files=(Path("/sample-project/src/main/java/Sample.java"),),
        warnings=("source warning",),
    )
    packages = PackageAnalysis(
        packages=(),
        warnings=("package warning",),
    )

    def validate(path: str | Path) -> ValidatedProject:
        calls.append("validate")
        assert path == "input-project"
        return project

    def detect_build(received: ValidatedProject) -> BuildInfo:
        calls.append("build")
        assert received is project
        return build

    def parse_metadata(received: ValidatedProject) -> BuildMetadata:
        calls.append("metadata")
        assert received is project
        return metadata

    def detect_project_framework(
        received_project: ValidatedProject,
        received_build: BuildInfo,
        received_metadata: BuildMetadata,
    ) -> FrameworkInfo:
        calls.append("framework")
        assert received_project is project
        assert received_build is build
        assert received_metadata is metadata
        return framework

    def detect_project_java_version(
        received_project: ValidatedProject,
        received_build: BuildInfo,
    ) -> JavaVersionInfo:
        calls.append("java")
        assert received_project is project
        assert received_build is build
        return java_version

    def scan_sources(received_project: ValidatedProject) -> JavaSourceInfo:
        calls.append("sources")
        assert received_project is project
        return java_sources

    def analyze_source_packages(
        received_sources: JavaSourceInfo,
    ) -> PackageAnalysis:
        calls.append("packages")
        assert received_sources is java_sources
        return packages

    monkeypatch.setattr("onecall_ai.analyzer.service.validate_project", validate)
    monkeypatch.setattr(
        "onecall_ai.analyzer.service.detect_build_tool",
        detect_build,
    )
    monkeypatch.setattr(
        "onecall_ai.analyzer.service.parse_build_metadata",
        parse_metadata,
    )
    monkeypatch.setattr(
        "onecall_ai.analyzer.service.detect_framework",
        detect_project_framework,
    )
    monkeypatch.setattr(
        "onecall_ai.analyzer.service.detect_java_version",
        detect_project_java_version,
    )
    monkeypatch.setattr(
        "onecall_ai.analyzer.service.scan_java_sources",
        scan_sources,
    )
    monkeypatch.setattr(
        "onecall_ai.analyzer.service.analyze_packages",
        analyze_source_packages,
    )

    result = analyze_project("input-project")

    assert calls == [
        "validate",
        "build",
        "metadata",
        "framework",
        "java",
        "sources",
        "packages",
    ]
    assert result.project is project
    assert result.build is build
    assert result.metadata is metadata
    assert result.framework is framework
    assert result.java_version is java_version
    assert result.java_sources is java_sources
    assert result.packages is packages
    assert result.warnings == (
        "build warning",
        "java warning",
        "source warning",
        "package warning",
    )


def test_stops_pipeline_when_validation_fails(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[str] = []

    def fail_validation(path: str | Path) -> ValidatedProject:
        calls.append("validate")
        raise ProjectValidationError(f"invalid: {path}")

    def fail_if_called(project: ValidatedProject) -> BuildInfo:
        calls.append("build")
        raise AssertionError("downstream component must not be called")

    monkeypatch.setattr(
        "onecall_ai.analyzer.service.validate_project",
        fail_validation,
    )
    monkeypatch.setattr(
        "onecall_ai.analyzer.service.detect_build_tool",
        fail_if_called,
    )

    with pytest.raises(ProjectValidationError, match="invalid: missing"):
        analyze_project("missing")

    assert calls == ["validate"]


def test_propagates_component_error_and_stops_later_steps(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    project = ValidatedProject(
        path=Path("/sample-project"),
        build_files=("build.gradle",),
    )
    build = BuildInfo(tool=BuildTool.GRADLE)
    later_calls: list[str] = []

    monkeypatch.setattr(
        "onecall_ai.analyzer.service.validate_project",
        lambda path: project,
    )
    monkeypatch.setattr(
        "onecall_ai.analyzer.service.detect_build_tool",
        lambda received: build,
    )

    def fail_parsing(received: ValidatedProject) -> BuildMetadata:
        raise ValueError("metadata contract failure")

    def record_framework_call(*args: object) -> FrameworkInfo:
        later_calls.append("framework")
        return FrameworkInfo(framework=FrameworkType.UNKNOWN)

    monkeypatch.setattr(
        "onecall_ai.analyzer.service.parse_build_metadata",
        fail_parsing,
    )
    monkeypatch.setattr(
        "onecall_ai.analyzer.service.detect_framework",
        record_framework_call,
    )

    with pytest.raises(ValueError, match="metadata contract failure"):
        analyze_project("input-project")

    assert later_calls == []


def test_project_analysis_is_immutable() -> None:
    analysis = ProjectAnalysis(
        project=ValidatedProject(
            path=Path("/sample-project"),
            build_files=("build.gradle",),
        ),
        build=BuildInfo(tool=BuildTool.GRADLE),
        metadata=BuildMetadata(project_name="sample-project"),
        framework=FrameworkInfo(framework=FrameworkType.UNKNOWN),
        java_version=JavaVersionInfo(version=None, source=None),
        java_sources=JavaSourceInfo(source_roots=(), source_files=()),
    )

    with pytest.raises(FrozenInstanceError):
        analysis.warnings = ("changed",)
