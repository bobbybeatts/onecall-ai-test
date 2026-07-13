from __future__ import annotations

from dataclasses import FrozenInstanceError
from pathlib import Path

import pytest

from onecall_ai.analyzer.java_version_detector import detect_java_version
from onecall_ai.analyzer.models import (
    BuildInfo,
    BuildTool,
    JavaVersionInfo,
    JavaVersionSource,
    ValidatedProject,
)


def detect_for_files(
    tmp_path: Path,
    build_tool: BuildTool,
    **files: str,
) -> JavaVersionInfo:
    project_path = tmp_path / "sample-project"
    project_path.mkdir()

    for file_name, content in files.items():
        (project_path / file_name).write_text(content, encoding="utf-8")

    project = ValidatedProject(path=project_path, build_files=tuple(files))
    return detect_java_version(project, BuildInfo(tool=build_tool))


def test_detects_gradle_string_source_compatibility(tmp_path: Path) -> None:
    result = detect_for_files(
        tmp_path,
        BuildTool.GRADLE,
        **{"build.gradle": "sourceCompatibility = '17'"},
    )

    assert result.version == "17"
    assert result.source is JavaVersionSource.GRADLE_SOURCE_COMPATIBILITY
    assert result.warnings == ()


def test_detects_gradle_java_version_enum_and_normalizes_legacy_version(
    tmp_path: Path,
) -> None:
    result = detect_for_files(
        tmp_path,
        BuildTool.GRADLE,
        **{"build.gradle": "sourceCompatibility = JavaVersion.VERSION_1_8"},
    )

    assert result.version == "8"
    assert result.source is JavaVersionSource.GRADLE_SOURCE_COMPATIBILITY


def test_detects_gradle_kotlin_dsl(tmp_path: Path) -> None:
    result = detect_for_files(
        tmp_path,
        BuildTool.GRADLE,
        **{
            "build.gradle.kts": (
                "java {\n"
                "    targetCompatibility = JavaVersion.VERSION_17\n"
                "}"
            )
        },
    )

    assert result.version == "17"
    assert result.source is JavaVersionSource.GRADLE_TARGET_COMPATIBILITY


@pytest.mark.parametrize(
    "declaration",
    [
        "languageVersion = JavaLanguageVersion.of(21)",
        "languageVersion.set(JavaLanguageVersion.of(21))",
    ],
)
def test_detects_gradle_toolchain(
    tmp_path: Path,
    declaration: str,
) -> None:
    result = detect_for_files(
        tmp_path,
        BuildTool.GRADLE,
        **{
            "build.gradle.kts": (
                "java {\n    toolchain {\n"
                f"        {declaration}\n"
                "    }\n}"
            )
        },
    )

    assert result.version == "21"
    assert result.source is JavaVersionSource.GRADLE_TOOLCHAIN


def test_prefers_gradle_toolchain_over_compatibility_declarations(
    tmp_path: Path,
) -> None:
    result = detect_for_files(
        tmp_path,
        BuildTool.GRADLE,
        **{
            "build.gradle": (
                "sourceCompatibility = '11'\n"
                "targetCompatibility = '8'\n"
                "languageVersion = JavaLanguageVersion.of(17)"
            )
        },
    )

    assert result.version == "17"
    assert result.source is JavaVersionSource.GRADLE_TOOLCHAIN
    assert result.warnings == (
        "Conflicting Java versions were found; selected 17 from Gradle toolchain, "
        "but also found: 8, 11.",
    )


def test_prefers_gradle_source_over_conflicting_target(tmp_path: Path) -> None:
    result = detect_for_files(
        tmp_path,
        BuildTool.GRADLE,
        **{
            "build.gradle": (
                "sourceCompatibility = JavaVersion.VERSION_17\n"
                "targetCompatibility = JavaVersion.VERSION_11"
            )
        },
    )

    assert result.version == "17"
    assert result.source is JavaVersionSource.GRADLE_SOURCE_COMPATIBILITY
    assert len(result.warnings) == 1


def test_returns_unknown_when_gradle_declaration_is_missing(tmp_path: Path) -> None:
    result = detect_for_files(
        tmp_path,
        BuildTool.GRADLE,
        **{"build.gradle": 'plugins { id "java" }'},
    )

    assert result == JavaVersionInfo(version=None, source=None)


def test_ignores_gradle_comments_and_similar_identifiers(tmp_path: Path) -> None:
    result = detect_for_files(
        tmp_path,
        BuildTool.GRADLE,
        **{
            "build.gradle": (
                "// sourceCompatibility = '17'\n"
                "/* targetCompatibility = JavaVersion.VERSION_21 */\n"
                "customSourceCompatibility = '11'"
            )
        },
    )

    assert result.version is None


def test_warns_when_gradle_build_file_cannot_be_read(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    project_path = tmp_path / "sample-project"
    project_path.mkdir()
    build_file = project_path / "build.gradle"
    build_file.touch()
    project = ValidatedProject(path=project_path, build_files=("build.gradle",))

    original_read_text = Path.read_text

    def fail_for_build_file(path: Path, *args: object, **kwargs: object) -> str:
        if path == build_file:
            raise OSError("unreadable")
        return original_read_text(path, *args, **kwargs)

    monkeypatch.setattr(Path, "read_text", fail_for_build_file)

    result = detect_java_version(project, BuildInfo(tool=BuildTool.GRADLE))

    assert result.version is None
    assert result.warnings == ("Could not read Gradle build file: build.gradle.",)


def test_detects_maven_java_version_and_normalizes_legacy_value(
    tmp_path: Path,
) -> None:
    result = detect_for_files(
        tmp_path,
        BuildTool.MAVEN,
        **{
            "pom.xml": (
                "<project><properties>"
                "<java.version>1.8</java.version>"
                "</properties></project>"
            )
        },
    )

    assert result.version == "8"
    assert result.source is JavaVersionSource.MAVEN_JAVA_VERSION


def test_detects_namespaced_maven_compiler_release(tmp_path: Path) -> None:
    result = detect_for_files(
        tmp_path,
        BuildTool.MAVEN,
        **{
            "pom.xml": (
                '<project xmlns="http://maven.apache.org/POM/4.0.0">'
                "<properties>"
                "<maven.compiler.release>17</maven.compiler.release>"
                "</properties></project>"
            )
        },
    )

    assert result.version == "17"
    assert result.source is JavaVersionSource.MAVEN_COMPILER_RELEASE


def test_prefers_maven_source_over_conflicting_target(tmp_path: Path) -> None:
    result = detect_for_files(
        tmp_path,
        BuildTool.MAVEN,
        **{
            "pom.xml": (
                "<project><properties>"
                "<maven.compiler.source>17</maven.compiler.source>"
                "<maven.compiler.target>11</maven.compiler.target>"
                "</properties></project>"
            )
        },
    )

    assert result.version == "17"
    assert result.source is JavaVersionSource.MAVEN_COMPILER_SOURCE
    assert len(result.warnings) == 1


@pytest.mark.parametrize(
    ("element", "source"),
    [
        ("release", JavaVersionSource.MAVEN_PLUGIN_RELEASE),
        ("source", JavaVersionSource.MAVEN_PLUGIN_SOURCE),
        ("target", JavaVersionSource.MAVEN_PLUGIN_TARGET),
    ],
)
def test_detects_maven_compiler_plugin_configuration(
    tmp_path: Path,
    element: str,
    source: JavaVersionSource,
) -> None:
    result = detect_for_files(
        tmp_path,
        BuildTool.MAVEN,
        **{
            "pom.xml": (
                "<project><build><plugins><plugin>"
                "<artifactId>maven-compiler-plugin</artifactId>"
                f"<configuration><{element}>21</{element}></configuration>"
                "</plugin></plugins></build></project>"
            )
        },
    )

    assert result.version == "21"
    assert result.source is source


def test_applies_full_maven_priority_and_reports_conflict(tmp_path: Path) -> None:
    result = detect_for_files(
        tmp_path,
        BuildTool.MAVEN,
        **{
            "pom.xml": (
                "<project><properties>"
                "<java.version>11</java.version>"
                "<maven.compiler.release>17</maven.compiler.release>"
                "<maven.compiler.source>8</maven.compiler.source>"
                "</properties><build><plugins><plugin>"
                "<artifactId>maven-compiler-plugin</artifactId>"
                "<configuration><release>21</release></configuration>"
                "</plugin></plugins></build></project>"
            )
        },
    )

    assert result.version == "17"
    assert result.source is JavaVersionSource.MAVEN_COMPILER_RELEASE
    assert result.warnings == (
        "Conflicting Java versions were found; selected 17 from Maven "
        "maven.compiler.release, but also found: 8, 11, 21.",
    )


def test_ignores_other_maven_plugin_and_plugin_management(tmp_path: Path) -> None:
    result = detect_for_files(
        tmp_path,
        BuildTool.MAVEN,
        **{
            "pom.xml": (
                "<project><build><pluginManagement><plugins><plugin>"
                "<artifactId>maven-compiler-plugin</artifactId>"
                "<configuration><release>21</release></configuration>"
                "</plugin></plugins></pluginManagement><plugins><plugin>"
                "<artifactId>other-plugin</artifactId>"
                "<configuration><release>17</release></configuration>"
                "</plugin></plugins></build></project>"
            )
        },
    )

    assert result.version is None


def test_returns_unknown_when_maven_declaration_is_missing(tmp_path: Path) -> None:
    result = detect_for_files(
        tmp_path,
        BuildTool.MAVEN,
        **{"pom.xml": "<project><artifactId>sample</artifactId></project>"},
    )

    assert result == JavaVersionInfo(version=None, source=None)


def test_warns_for_malformed_maven_xml(tmp_path: Path) -> None:
    result = detect_for_files(
        tmp_path,
        BuildTool.MAVEN,
        **{"pom.xml": "<project><properties>"},
    )

    assert result.version is None
    assert result.warnings == ("Could not parse Maven build file: pom.xml.",)


def test_gradle_build_info_does_not_use_maven_evidence(tmp_path: Path) -> None:
    result = detect_for_files(
        tmp_path,
        BuildTool.GRADLE,
        **{
            "build.gradle": 'plugins { id "java" }',
            "pom.xml": (
                "<project><properties><java.version>21</java.version>"
                "</properties></project>"
            ),
        },
    )

    assert result.version is None


def test_maven_build_info_does_not_use_gradle_evidence(tmp_path: Path) -> None:
    result = detect_for_files(
        tmp_path,
        BuildTool.MAVEN,
        **{
            "build.gradle": "sourceCompatibility = '21'",
            "pom.xml": "<project />",
        },
    )

    assert result.version is None


def test_only_reads_build_files_recorded_by_validated_project(tmp_path: Path) -> None:
    project_path = tmp_path / "sample-project"
    project_path.mkdir()
    (project_path / "pom.xml").write_text(
        "<project><properties><java.version>21</java.version></properties></project>",
        encoding="utf-8",
    )
    project = ValidatedProject(path=project_path, build_files=("build.gradle",))

    result = detect_java_version(project, BuildInfo(tool=BuildTool.MAVEN))

    assert result.version is None


def test_does_not_revalidate_project(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    project_path = tmp_path / "sample-project"
    project_path.mkdir()
    (project_path / "build.gradle").write_text(
        "sourceCompatibility = '17'",
        encoding="utf-8",
    )
    project = ValidatedProject(path=project_path, build_files=("build.gradle",))

    def fail_validation(*args: object, **kwargs: object) -> None:
        raise AssertionError("validator must not be called")

    monkeypatch.setattr(
        "onecall_ai.analyzer.validator.validate_project",
        fail_validation,
    )

    result = detect_java_version(project, BuildInfo(tool=BuildTool.GRADLE))

    assert result.version == "17"


def test_java_version_info_is_immutable() -> None:
    info = JavaVersionInfo(
        version="17",
        source=JavaVersionSource.GRADLE_TOOLCHAIN,
    )

    with pytest.raises(FrozenInstanceError):
        info.version = "21"
