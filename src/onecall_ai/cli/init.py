from __future__ import annotations

from pathlib import Path

from rich.console import Console

console = Console()

REQUIRED_DIRECTORIES = [
    "config",
    "docs",
    "memory-bank",
    "prompts",
    "rag",
    "scripts",
    "src",
    "storage",
    "templates",
    "tests",
    "workspace",
]

REQUIRED_FILES = [
    ".gitignore",
    ".python-version",
    "README.md",
    "pyproject.toml",
]


def initialize_project() -> None:
    root = Path.cwd()

    console.print("[bold cyan]OneCall AI Project Init[/bold cyan]")
    console.print(f"Target: {root}\n")

    created_count = 0

    for directory_name in REQUIRED_DIRECTORIES:
        directory = root / directory_name

        if directory.exists():
            console.print(f"[green]PASS[/green] {directory_name}/")
            continue

        directory.mkdir(parents=True, exist_ok=True)
        console.print(f"[yellow]CREATE[/yellow] {directory_name}/")
        created_count += 1

    missing_files: list[str] = []

    for file_name in REQUIRED_FILES:
        file_path = root / file_name

        if file_path.exists():
            console.print(f"[green]PASS[/green] {file_name}")
        else:
            console.print(f"[red]MISSING[/red] {file_name}")
            missing_files.append(file_name)

    console.print()

    if created_count:
        console.print(f"[green]{created_count} directorie(s) created.[/green]")
    else:
        console.print("[green]No directories needed to be created.[/green]")

    if missing_files:
        console.print(
            "[yellow]Missing files: "
            + ", ".join(missing_files)
            + "[/yellow]"
        )
    else:
        console.print("[green]Project structure is ready.[/green]")
