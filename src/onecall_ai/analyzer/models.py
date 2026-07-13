from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path


@dataclass(frozen=True)
class ValidatedProject:
    path: Path
    build_files: tuple[str, ...]


class BuildTool(StrEnum):
    GRADLE = "Gradle"
    MAVEN = "Maven"


@dataclass(frozen=True)
class BuildInfo:
    tool: BuildTool
    warnings: tuple[str, ...] = ()


@dataclass(frozen=True)
class BuildMetadata:
    project_name: str


class FrameworkType(StrEnum):
    SPRING_BOOT = "Spring Boot"
    UNKNOWN = "Unknown"


@dataclass(frozen=True)
class FrameworkInfo:
    framework: FrameworkType
