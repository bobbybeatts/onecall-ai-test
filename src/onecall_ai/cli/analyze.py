from __future__ import annotations

from typing import Annotated

import typer
from rich.console import Console

from onecall_ai.analyzer.exceptions import ProjectValidationError
from onecall_ai.analyzer.validator import validate_project

console = Console()
error_console = Console(stderr=True)


def analyze_command(
    path: Annotated[str, typer.Argument(help="Project path to validate.")],
) -> None:
    """입력 경로가 분석 가능한 프로젝트인지 검증합니다."""
    try:
        project = validate_project(path)
    except ProjectValidationError as exc:
        error_console.print(f"[red]Error:[/red] {exc}", soft_wrap=True)
        raise typer.Exit(code=1) from None

    console.print("[green]Project validation completed.[/green]\n")
    console.print(f"Project Path : {project.path}", soft_wrap=True)
    console.print(f"Build Files  : {', '.join(project.build_files)}")
