from __future__ import annotations

from dataclasses import FrozenInstanceError
from pathlib import Path

import pytest

from onecall_ai.analyzer.build_parser import parse_build_metadata
from onecall_ai.analyzer.models import BuildMetadata, ValidatedProject


def project_with_files(tmp_path: Path, **files: str) -> ValidatedProject:
    project = tmp_path / "fallback-project"
    project.mkdir()

    for file_name, content in files.items():
        (project / file_name).write_text(content, encoding="utf-8")

    return ValidatedProject(path=project, build_files=tuple(files))


def test_parses_double_quoted_gradle_project_name(tmp_path: Path) -> None:
    project = project_with_files(
        tmp_path,
        **{"settings.gradle": 'rootProject.name = "gradle-project"'},
    )

    result = parse_build_metadata(project)

    assert result.project_name == "gradle-project"


def test_parses_single_quoted_gradle_project_name(tmp_path: Path) -> None:
    project = project_with_files(
        tmp_path,
        **{"settings.gradle": "rootProject.name = 'gradle-project'"},
    )

    result = parse_build_metadata(project)

    assert result.project_name == "gradle-project"


def test_parses_gradle_kotlin_project_name(tmp_path: Path) -> None:
    project = project_with_files(
        tmp_path,
        **{"settings.gradle.kts": 'rootProject.name = "kotlin-project"'},
    )

    result = parse_build_metadata(project)

    assert result.project_name == "kotlin-project"


def test_parses_gradle_assignment_with_whitespace(tmp_path: Path) -> None:
    project = project_with_files(
        tmp_path,
        **{"settings.gradle": '  rootProject.name  =  " spaced-project "  '},
    )

    result = parse_build_metadata(project)

    assert result.project_name == "spaced-project"


def test_ignores_commented_gradle_assignment(tmp_path: Path) -> None:
    project = project_with_files(
        tmp_path,
        **{"settings.gradle": '// rootProject.name = "ignored-project"'},
    )

    result = parse_build_metadata(project)

    assert result.project_name == "fallback-project"


def test_ignores_gradle_assignment_in_block_comment(tmp_path: Path) -> None:
    project = project_with_files(
        tmp_path,
        **{
            "settings.gradle": (
                '/*\nrootProject.name = "ignored-project"\n*/\n'
                "pluginManagement {}"
            )
        },
    )

    result = parse_build_metadata(project)

    assert result.project_name == "fallback-project"


def test_ignores_empty_gradle_project_name(tmp_path: Path) -> None:
    project = project_with_files(
        tmp_path,
        **{"settings.gradle": 'rootProject.name = "   "'},
    )

    result = parse_build_metadata(project)

    assert result.project_name == "fallback-project"


def test_parses_maven_project_name(tmp_path: Path) -> None:
    project = project_with_files(
        tmp_path,
        **{"pom.xml": "<project><artifactId>maven-project</artifactId></project>"},
    )

    result = parse_build_metadata(project)

    assert result.project_name == "maven-project"


def test_parses_namespaced_maven_project_name(tmp_path: Path) -> None:
    project = project_with_files(
        tmp_path,
        **{
            "pom.xml": (
                '<project xmlns="http://maven.apache.org/POM/4.0.0">'
                "<artifactId>namespaced-project</artifactId>"
                "</project>"
            )
        },
    )

    result = parse_build_metadata(project)

    assert result.project_name == "namespaced-project"


def test_ignores_parent_artifact_id(tmp_path: Path) -> None:
    project = project_with_files(
        tmp_path,
        **{
            "pom.xml": (
                "<project><parent><artifactId>parent-project</artifactId>"
                "</parent></project>"
            )
        },
    )

    result = parse_build_metadata(project)

    assert result.project_name == "fallback-project"


def test_falls_back_when_maven_artifact_id_is_missing(tmp_path: Path) -> None:
    project = project_with_files(
        tmp_path,
        **{"pom.xml": "<project><groupId>com.example</groupId></project>"},
    )

    result = parse_build_metadata(project)

    assert result.project_name == "fallback-project"


def test_falls_back_when_maven_xml_is_invalid(tmp_path: Path) -> None:
    project = project_with_files(
        tmp_path,
        **{"pom.xml": "<project><artifactId>broken"},
    )

    result = parse_build_metadata(project)

    assert result.project_name == "fallback-project"


def test_tries_maven_after_gradle_metadata_is_missing(tmp_path: Path) -> None:
    project = project_with_files(
        tmp_path,
        **{
            "settings.gradle": "pluginManagement {}",
            "pom.xml": "<project><artifactId>maven-fallback</artifactId></project>",
        },
    )

    result = parse_build_metadata(project)

    assert result.project_name == "maven-fallback"


def test_prefers_gradle_project_name_over_maven(tmp_path: Path) -> None:
    project = project_with_files(
        tmp_path,
        **{
            "settings.gradle": 'rootProject.name = "gradle-first"',
            "pom.xml": "<project><artifactId>maven-second</artifactId></project>",
        },
    )

    result = parse_build_metadata(project)

    assert result.project_name == "gradle-first"


def test_build_metadata_is_immutable() -> None:
    metadata = BuildMetadata(project_name="sample-project")

    with pytest.raises(FrozenInstanceError):
        metadata.project_name = "changed-project"
