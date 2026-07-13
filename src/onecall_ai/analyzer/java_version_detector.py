from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from pathlib import Path

from onecall_ai.analyzer.models import (
    BuildInfo,
    BuildTool,
    JavaVersionInfo,
    JavaVersionSource,
    ValidatedProject,
)

GRADLE_BUILD_FILES = ("build.gradle", "build.gradle.kts")
MAVEN_BUILD_FILE = "pom.xml"

GRADLE_BLOCK_COMMENT_PATTERN = re.compile(r"/\*.*?\*/", re.DOTALL)
GRADLE_LINE_COMMENT_PATTERN = re.compile(r"//.*$", re.MULTILINE)
GRADLE_TOOLCHAIN_PATTERNS = (
    re.compile(
        r"^\s*languageVersion\s*=\s*JavaLanguageVersion\.of\(\s*"
        r"(?P<value>['\"]?(?:1\.\d+|\d+)['\"]?)\s*\)\s*;?\s*$",
        re.MULTILINE,
    ),
    re.compile(
        r"^\s*languageVersion\.set\(\s*JavaLanguageVersion\.of\(\s*"
        r"(?P<value>['\"]?(?:1\.\d+|\d+)['\"]?)\s*\)\s*\)\s*;?\s*$",
        re.MULTILINE,
    ),
)
GRADLE_COMPATIBILITY_PATTERNS = {
    JavaVersionSource.GRADLE_SOURCE_COMPATIBILITY: re.compile(
        r"^\s*sourceCompatibility\s*=\s*(?P<value>"
        r"['\"](?:1\.\d+|\d+)['\"]|"
        r"JavaVersion\.VERSION_(?:1_\d+|\d+)|"
        r"(?:1\.\d+|\d+))\s*;?\s*$",
        re.MULTILINE,
    ),
    JavaVersionSource.GRADLE_TARGET_COMPATIBILITY: re.compile(
        r"^\s*targetCompatibility\s*=\s*(?P<value>"
        r"['\"](?:1\.\d+|\d+)['\"]|"
        r"JavaVersion\.VERSION_(?:1_\d+|\d+)|"
        r"(?:1\.\d+|\d+))\s*;?\s*$",
        re.MULTILINE,
    ),
}

SOURCE_PRIORITY = {
    JavaVersionSource.GRADLE_TOOLCHAIN: 0,
    JavaVersionSource.GRADLE_SOURCE_COMPATIBILITY: 1,
    JavaVersionSource.GRADLE_TARGET_COMPATIBILITY: 2,
    JavaVersionSource.MAVEN_COMPILER_RELEASE: 0,
    JavaVersionSource.MAVEN_JAVA_VERSION: 1,
    JavaVersionSource.MAVEN_COMPILER_SOURCE: 2,
    JavaVersionSource.MAVEN_COMPILER_TARGET: 3,
    JavaVersionSource.MAVEN_PLUGIN_RELEASE: 4,
    JavaVersionSource.MAVEN_PLUGIN_SOURCE: 5,
    JavaVersionSource.MAVEN_PLUGIN_TARGET: 6,
}


@dataclass(frozen=True)
class _VersionCandidate:
    version: str
    source: JavaVersionSource
    order: int


def detect_java_version(
    project: ValidatedProject,
    build: BuildInfo,
) -> JavaVersionInfo:
    if build.tool is BuildTool.GRADLE:
        candidates, warnings = _detect_gradle_candidates(project)
    elif build.tool is BuildTool.MAVEN:
        candidates, warnings = _detect_maven_candidates(project)
    else:
        candidates, warnings = [], []

    if not candidates:
        return JavaVersionInfo(version=None, source=None, warnings=tuple(warnings))

    selected = min(
        candidates,
        key=lambda candidate: (SOURCE_PRIORITY[candidate.source], candidate.order),
    )
    conflicting_versions = sorted(
        {candidate.version for candidate in candidates if candidate.version != selected.version},
        key=int,
    )
    if conflicting_versions:
        warnings.append(
            "Conflicting Java versions were found; "
            f"selected {selected.version} from {selected.source}, "
            f"but also found: {', '.join(conflicting_versions)}."
        )

    return JavaVersionInfo(
        version=selected.version,
        source=selected.source,
        warnings=tuple(warnings),
    )


def _detect_gradle_candidates(
    project: ValidatedProject,
) -> tuple[list[_VersionCandidate], list[str]]:
    candidates: list[_VersionCandidate] = []
    warnings: list[str] = []
    build_files = frozenset(project.build_files)

    for file_name in GRADLE_BUILD_FILES:
        if file_name not in build_files:
            continue

        content = _read_gradle_file(project.path / file_name)
        if content is None:
            warnings.append(f"Could not read Gradle build file: {file_name}.")
            continue

        content = GRADLE_BLOCK_COMMENT_PATTERN.sub("", content)
        content = GRADLE_LINE_COMMENT_PATTERN.sub("", content)
        candidates.extend(_parse_gradle_content(content, len(candidates)))

    return candidates, warnings


def _read_gradle_file(path: Path) -> str | None:
    try:
        return path.read_text(encoding="utf-8-sig")
    except (OSError, UnicodeError):
        return None


def _parse_gradle_content(
    content: str,
    start_order: int,
) -> list[_VersionCandidate]:
    matches: list[tuple[int, JavaVersionSource, str]] = []

    for pattern in GRADLE_TOOLCHAIN_PATTERNS:
        matches.extend(
            (match.start(), JavaVersionSource.GRADLE_TOOLCHAIN, match.group("value"))
            for match in pattern.finditer(content)
        )

    for source, pattern in GRADLE_COMPATIBILITY_PATTERNS.items():
        matches.extend(
            (match.start(), source, match.group("value"))
            for match in pattern.finditer(content)
        )

    candidates: list[_VersionCandidate] = []
    for offset, (_, source, raw_version) in enumerate(sorted(matches)):
        version = _normalize_version(raw_version)
        if version is not None:
            candidates.append(
                _VersionCandidate(
                    version=version,
                    source=source,
                    order=start_order + offset,
                )
            )

    return candidates


def _detect_maven_candidates(
    project: ValidatedProject,
) -> tuple[list[_VersionCandidate], list[str]]:
    if MAVEN_BUILD_FILE not in project.build_files:
        return [], []

    try:
        root = ET.parse(project.path / MAVEN_BUILD_FILE).getroot()
    except (ET.ParseError, LookupError, OSError, UnicodeError):
        return [], ["Could not parse Maven build file: pom.xml."]

    if _local_name(root.tag) != "project":
        return [], ["Maven build file root element is not project: pom.xml."]

    candidates = _parse_maven_properties(root)
    candidates.extend(_parse_maven_compiler_plugins(root, len(candidates)))
    return candidates, []


def _parse_maven_properties(root: ET.Element) -> list[_VersionCandidate]:
    properties = _find_direct_child(root, "properties")
    if properties is None:
        return []

    sources = {
        "maven.compiler.release": JavaVersionSource.MAVEN_COMPILER_RELEASE,
        "java.version": JavaVersionSource.MAVEN_JAVA_VERSION,
        "maven.compiler.source": JavaVersionSource.MAVEN_COMPILER_SOURCE,
        "maven.compiler.target": JavaVersionSource.MAVEN_COMPILER_TARGET,
    }
    candidates: list[_VersionCandidate] = []

    for child in properties:
        source = sources.get(_local_name(child.tag))
        version = _normalize_version(child.text or "")
        if source is not None and version is not None:
            candidates.append(
                _VersionCandidate(
                    version=version,
                    source=source,
                    order=len(candidates),
                )
            )

    return candidates


def _parse_maven_compiler_plugins(
    root: ET.Element,
    start_order: int,
) -> list[_VersionCandidate]:
    build = _find_direct_child(root, "build")
    plugins = _find_direct_child(build, "plugins") if build is not None else None
    if plugins is None:
        return []

    sources = {
        "release": JavaVersionSource.MAVEN_PLUGIN_RELEASE,
        "source": JavaVersionSource.MAVEN_PLUGIN_SOURCE,
        "target": JavaVersionSource.MAVEN_PLUGIN_TARGET,
    }
    candidates: list[_VersionCandidate] = []

    for plugin in plugins:
        if _local_name(plugin.tag) != "plugin":
            continue
        artifact_id = _find_direct_child(plugin, "artifactId")
        if artifact_id is None or (artifact_id.text or "").strip() != "maven-compiler-plugin":
            continue
        configuration = _find_direct_child(plugin, "configuration")
        if configuration is None:
            continue

        for child in configuration:
            source = sources.get(_local_name(child.tag))
            version = _normalize_version(child.text or "")
            if source is not None and version is not None:
                candidates.append(
                    _VersionCandidate(
                        version=version,
                        source=source,
                        order=start_order + len(candidates),
                    )
                )

    return candidates


def _normalize_version(value: str) -> str | None:
    normalized = value.strip().strip("'\"")
    enum_prefix = "JavaVersion.VERSION_"
    if normalized.startswith(enum_prefix):
        normalized = normalized.removeprefix(enum_prefix).replace("_", ".")

    match = re.fullmatch(r"(?:1\.)?(?P<version>\d+)", normalized)
    if match is None:
        return None

    version = int(match.group("version"))
    return str(version) if version > 0 else None


def _find_direct_child(
    element: ET.Element,
    name: str,
) -> ET.Element | None:
    return next(
        (child for child in element if _local_name(child.tag) == name),
        None,
    )


def _local_name(tag: str) -> str:
    return tag.rsplit("}", maxsplit=1)[-1]
