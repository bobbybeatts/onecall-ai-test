from __future__ import annotations

import json
import os
import platform
import shutil
import subprocess
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class CheckResult:
    name: str
    success: bool
    value: str
    required: bool = True


def run_command(command: list[str]) -> tuple[bool, str]:
    try:
        result = subprocess.run(
            command,
            capture_output=True,
            text=True,
            check=False,
            timeout=10,
        )

        output = result.stdout.strip() or result.stderr.strip()

        if result.returncode != 0:
            return False, output or f"exit code: {result.returncode}"

        return True, output
    except FileNotFoundError:
        return False, "not installed"
    except subprocess.TimeoutExpired:
        return False, "command timed out"
    except OSError as exc:
        return False, str(exc)


def check_command(name: str, command: list[str], required: bool = True) -> CheckResult:
    executable = shutil.which(command[0])

    if executable is None:
        return CheckResult(
            name=name,
            success=False,
            value="not found",
            required=required,
        )

    success, output = run_command(command)
    first_line = output.splitlines()[0] if output else executable

    return CheckResult(
        name=name,
        success=success,
        value=first_line,
        required=required,
    )


def check_java_home() -> CheckResult:
    java_home = os.getenv("JAVA_HOME")

    if not java_home:
        return CheckResult(
            name="JAVA_HOME",
            success=False,
            value="not set",
        )

    path = Path(java_home)

    return CheckResult(
        name="JAVA_HOME",
        success=path.exists(),
        value=java_home,
    )


def check_python_version() -> CheckResult:
    version = platform.python_version()
    success = platform.python_version_tuple()[:2] == ("3", "11")

    return CheckResult(
        name="Python",
        success=success,
        value=f"{version} ({Path(os.sys.executable)})",
    )


def check_ollama_api() -> CheckResult:
    url = "http://127.0.0.1:11434/api/version"

    try:
        with urllib.request.urlopen(url, timeout=3) as response:
            payload = json.loads(response.read().decode("utf-8"))
            version = payload.get("version", "unknown")

            return CheckResult(
                name="Ollama API",
                success=True,
                value=f"running ({version})",
            )
    except urllib.error.URLError as exc:
        return CheckResult(
            name="Ollama API",
            success=False,
            value=f"unavailable: {exc.reason}",
        )
    except (json.JSONDecodeError, OSError) as exc:
        return CheckResult(
            name="Ollama API",
            success=False,
            value=str(exc),
        )


def check_ollama_models() -> list[CheckResult]:
    required_models = {
        "qwen3.5",
        "qwen2.5-coder",
        "nomic-embed-text",
    }

    success, output = run_command(["ollama", "list"])

    if not success:
        return [
            CheckResult(
                name=f"Ollama model: {model}",
                success=False,
                value="unable to read model list",
            )
            for model in sorted(required_models)
        ]

    installed_models = {
        line.split()[0]
        for line in output.splitlines()[1:]
        if line.strip()
    }

    results: list[CheckResult] = []

    for required_model in sorted(required_models):
        matched_model = next(
            (
                installed
                for installed in installed_models
                if installed == required_model
                or installed.startswith(f"{required_model}:")
            ),
            None,
        )

        results.append(
            CheckResult(
                name=f"Ollama model: {required_model}",
                success=matched_model is not None,
                value=matched_model or "not installed",
            )
        )

    return results


def collect_environment_checks() -> list[CheckResult]:
    results = [
        CheckResult(
            name="Operating System",
            success=platform.system() == "Darwin",
            value=f"{platform.system()} {platform.release()}",
        ),
        CheckResult(
            name="Architecture",
            success=platform.machine() == "arm64",
            value=platform.machine(),
        ),
        check_python_version(),
        check_command("Git", ["git", "--version"]),
        check_command("Java", ["java", "-version"]),
        check_java_home(),
        check_command("Node", ["node", "--version"]),
        check_command("npm", ["npm", "--version"]),
        check_command("pipx", ["pipx", "--version"], required=False),
        check_command("Bun", ["bun", "--version"], required=False),
        check_command("Docker", ["docker", "--version"], required=False),
        check_command("Ollama", ["ollama", "--version"]),
        check_ollama_api(),
    ]

    results.extend(check_ollama_models())

    return results
