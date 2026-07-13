from __future__ import annotations

from typing import Annotated

import typer
from rich.console import Console

from onecall_ai.analyzer.build_parser import parse_build_metadata
from onecall_ai.analyzer.detector import detect_build_tool
from onecall_ai.analyzer.exceptions import ProjectValidationError
from onecall_ai.analyzer.framework_detector import detect_framework
from onecall_ai.analyzer.validator import validate_project

console = Console()
error_console = Console(stderr=True)


def analyze_command(
    path: Annotated[str, typer.Argument(help="Project path to validate.")],
) -> None:
    """프로젝트 경로, Build Tool, Project Name, Framework를 분석합니다."""
    try:
        project = validate_project(path)
    except ProjectValidationError as exc:
        error_console.print(f"[red]Error:[/red] {exc}", soft_wrap=True)
        raise typer.Exit(code=1) from None

    build_info = detect_build_tool(project)
    build_metadata = parse_build_metadata(project)
    framework_info = detect_framework(project, build_info, build_metadata)

    console.print("[green]Project validation completed.[/green]\n")
    console.print(f"Project Path : {project.path}", soft_wrap=True)
    console.print(f"Build Files  : {', '.join(project.build_files)}")
    console.print(f"Build Tool   : {build_info.tool}")
    console.print(f"Project Name : {build_metadata.project_name}")
    console.print(f"Framework    : {framework_info.framework}")
    console.print(f"Warnings     : {len(build_info.warnings)}")

    if build_info.warnings:
        console.print()
        for warning in build_info.warnings:
            console.print(f"* {warning}", soft_wrap=True)
