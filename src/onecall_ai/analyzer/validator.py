from __future__ import annotations

import os
from pathlib import Path

from onecall_ai.analyzer.exceptions import ProjectValidationError
from onecall_ai.analyzer.models import ValidatedProject

SUPPORTED_BUILD_FILES = (
    "build.gradle",
    "build.gradle.kts",
    "pom.xml",
    "settings.gradle",
    "settings.gradle.kts",
)


def validate_project(path: str | Path) -> ValidatedProject:
    project_path = Path(path).expanduser().resolve()

    if not project_path.exists():
        raise ProjectValidationError(
            f"Project path does not exist: {project_path}"
        )

    if not project_path.is_dir():
        raise ProjectValidationError(
            f"Project path is not a directory: {project_path}"
        )

    if not os.access(project_path, os.R_OK | os.X_OK):
        raise ProjectValidationError(
            f"Project path is not readable: {project_path}"
        )

    build_files = tuple(
        file_name
        for file_name in SUPPORTED_BUILD_FILES
        if (project_path / file_name).is_file()
        and not (project_path / file_name).is_symlink()
    )

    if not build_files:
        raise ProjectValidationError(
            f"No supported build file was found in: {project_path}"
        )

    return ValidatedProject(path=project_path, build_files=build_files)
