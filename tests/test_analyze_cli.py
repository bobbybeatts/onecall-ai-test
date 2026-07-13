from __future__ import annotations

from pathlib import Path

from typer.testing import CliRunner

from onecall_ai.cli.main import app

runner = CliRunner()


def test_analyze_cli_prints_validation_result(tmp_path: Path) -> None:
    project = tmp_path / "sample-project"
    project.mkdir()
    (project / "build.gradle").touch()
    (project / "settings.gradle").touch()

    result = runner.invoke(app, ["analyze", str(project)])

    assert result.exit_code == 0
    assert "Project validation completed." in result.output
    assert f"Project Path : {project.resolve()}" in result.output
    assert "Build Files  : build.gradle, settings.gradle" in result.output
    assert "Build Tool   : Gradle" in result.output
    assert "Warnings     : 0" in result.output


def test_analyze_cli_prints_maven_build_tool(tmp_path: Path) -> None:
    project = tmp_path / "maven-project"
    project.mkdir()
    (project / "pom.xml").touch()

    result = runner.invoke(app, ["analyze", str(project)])

    assert result.exit_code == 0
    assert "Build Tool   : Maven" in result.output
    assert "Warnings     : 0" in result.output


def test_analyze_cli_prints_settings_only_warning(tmp_path: Path) -> None:
    project = tmp_path / "settings-project"
    project.mkdir()
    (project / "settings.gradle").touch()

    result = runner.invoke(app, ["analyze", str(project)])

    assert result.exit_code == 0
    assert "Build Tool   : Gradle" in result.output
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
