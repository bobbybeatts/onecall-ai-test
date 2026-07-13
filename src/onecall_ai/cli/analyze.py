from __future__ import annotations

from typing import Annotated

import typer
from rich.console import Console

from onecall_ai.analyzer.exceptions import ProjectValidationError
from onecall_ai.analyzer.service import analyze_project

console = Console()
error_console = Console(stderr=True)


def analyze_command(
    path: Annotated[str, typer.Argument(help="Project path to validate.")],
) -> None:
    """프로젝트의 Build Tool, 이름, Framework, Java 버전을 분석합니다."""
    try:
        analysis = analyze_project(path)
    except ProjectValidationError as exc:
        error_console.print(f"[red]Error:[/red] {exc}", soft_wrap=True)
        raise typer.Exit(code=1) from None

    console.print("[green]Project validation completed.[/green]\n")
    console.print(f"Project Path : {analysis.project.path}", soft_wrap=True)
    console.print(f"Build Files  : {', '.join(analysis.project.build_files)}")
    console.print(f"Build Tool   : {analysis.build.tool}")
    console.print(f"Project Name : {analysis.metadata.project_name}")
    console.print(f"Framework    : {analysis.framework.framework}")
    console.print(f"Java Version : {analysis.java_version.version or 'Unknown'}")
    console.print(f"Warnings     : {len(analysis.warnings)}")

    if analysis.warnings:
        console.print()
        for warning in analysis.warnings:
            console.print(f"* {warning}", soft_wrap=True)
