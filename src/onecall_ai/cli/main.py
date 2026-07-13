from __future__ import annotations

import typer
from rich.console import Console
from rich.table import Table

from onecall_ai import __version__
from onecall_ai.cli.analyze import analyze_command
from onecall_ai.cli.doctor import collect_environment_checks
from onecall_ai.cli.init import initialize_project

app = typer.Typer(
    name="onecall-ai",
    help="Local-first AI development platform for OneCall.",
    no_args_is_help=True,
)

console = Console()

app.command("analyze")(analyze_command)


@app.command()
def version() -> None:
    """현재 OneCall AI Platform 버전을 출력합니다."""
    console.print(f"onecall-ai {__version__}")


@app.command()
def doctor() -> None:
    """로컬 개발환경과 Ollama 상태를 검사합니다."""
    checks = collect_environment_checks()

    table = Table(title="OneCall AI Environment Doctor")
    table.add_column("Status", justify="center")
    table.add_column("Component")
    table.add_column("Result")

    required_failures = 0

    for check in checks:
        if check.success:
            status = "[green]PASS[/green]"
        elif check.required:
            status = "[red]FAIL[/red]"
            required_failures += 1
        else:
            status = "[yellow]WARN[/yellow]"

        table.add_row(status, check.name, check.value)

    console.print(table)

    if required_failures:
        console.print(
            f"\n[red]{required_failures} required check(s) failed.[/red]"
        )
        raise typer.Exit(code=1)

    console.print("\n[green]Environment is ready.[/green]")

@app.command("init")
def init_command() -> None:
    """현재 디렉토리를 OneCall AI 프로젝트 구조로 초기화합니다."""
    initialize_project()

if __name__ == "__main__":
    app()


