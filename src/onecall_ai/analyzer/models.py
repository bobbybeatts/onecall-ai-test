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


class JavaVersionSource(StrEnum):
    GRADLE_TOOLCHAIN = "Gradle toolchain"
    GRADLE_SOURCE_COMPATIBILITY = "Gradle sourceCompatibility"
    GRADLE_TARGET_COMPATIBILITY = "Gradle targetCompatibility"
    MAVEN_COMPILER_RELEASE = "Maven maven.compiler.release"
    MAVEN_JAVA_VERSION = "Maven java.version"
    MAVEN_COMPILER_SOURCE = "Maven maven.compiler.source"
    MAVEN_COMPILER_TARGET = "Maven maven.compiler.target"
    MAVEN_PLUGIN_RELEASE = "Maven compiler plugin release"
    MAVEN_PLUGIN_SOURCE = "Maven compiler plugin source"
    MAVEN_PLUGIN_TARGET = "Maven compiler plugin target"


@dataclass(frozen=True)
class JavaVersionInfo:
    version: str | None
    source: JavaVersionSource | None
    warnings: tuple[str, ...] = ()


@dataclass(frozen=True)
class JavaSourceInfo:
    source_roots: tuple[Path, ...]
    source_files: tuple[Path, ...]
    warnings: tuple[str, ...] = ()


@dataclass(frozen=True)
class JavaPackageInfo:
    package_name: str | None
    source_files: tuple[Path, ...]


@dataclass(frozen=True)
class PackageAnalysis:
    packages: tuple[JavaPackageInfo, ...]
    warnings: tuple[str, ...] = ()


@dataclass(frozen=True)
class ProjectAnalysis:
    project: ValidatedProject
    build: BuildInfo
    metadata: BuildMetadata
    framework: FrameworkInfo
    java_version: JavaVersionInfo
    java_sources: JavaSourceInfo
    packages: PackageAnalysis = PackageAnalysis(packages=())
    warnings: tuple[str, ...] = ()
