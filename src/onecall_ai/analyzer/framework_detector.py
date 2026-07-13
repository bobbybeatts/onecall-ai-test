from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from pathlib import Path

from onecall_ai.analyzer.models import (
    BuildInfo,
    BuildMetadata,
    BuildTool,
    FrameworkInfo,
    FrameworkType,
    ValidatedProject,
)

GRADLE_BUILD_FILES = ("build.gradle", "build.gradle.kts")
MAVEN_BUILD_FILE = "pom.xml"
SPRING_BOOT_GROUP = "org.springframework.boot"

GRADLE_BLOCK_COMMENT_PATTERN = re.compile(r"/\*.*?\*/", re.DOTALL)
GRADLE_LINE_COMMENT_PATTERN = re.compile(r"//.*$", re.MULTILINE)
SPRING_BOOT_GRADLE_PATTERN = re.compile(
    r"\b(?:"
    r"id\s*(?:\(\s*)?[\"']org\.springframework\.boot[\"']\s*\)?"
    r"|apply\s+plugin\s*:\s*[\"']org\.springframework\.boot[\"']"
    r")",
)


def detect_framework(
    project: ValidatedProject,
    build: BuildInfo,
    metadata: BuildMetadata,
) -> FrameworkInfo:
    if build.tool is BuildTool.GRADLE:
        framework = _detect_gradle_framework(project)
    elif build.tool is BuildTool.MAVEN:
        framework = _detect_maven_framework(project)
    else:
        framework = FrameworkType.UNKNOWN

    return FrameworkInfo(framework=framework)


def _detect_gradle_framework(project: ValidatedProject) -> FrameworkType:
    build_files = frozenset(project.build_files)

    for file_name in GRADLE_BUILD_FILES:
        if file_name not in build_files:
            continue

        content = _read_gradle_file(project.path / file_name)
        if content and SPRING_BOOT_GRADLE_PATTERN.search(content):
            return FrameworkType.SPRING_BOOT

    return FrameworkType.UNKNOWN


def _read_gradle_file(path: Path) -> str | None:
    try:
        content = path.read_text(encoding="utf-8-sig")
    except (OSError, UnicodeError):
        return None

    content = GRADLE_BLOCK_COMMENT_PATTERN.sub("", content)
    return GRADLE_LINE_COMMENT_PATTERN.sub("", content)


def _detect_maven_framework(project: ValidatedProject) -> FrameworkType:
    if MAVEN_BUILD_FILE not in project.build_files:
        return FrameworkType.UNKNOWN

    try:
        root = ET.parse(project.path / MAVEN_BUILD_FILE).getroot()
    except (ET.ParseError, LookupError, OSError, UnicodeError):
        return FrameworkType.UNKNOWN

    if _local_name(root.tag) != "project":
        return FrameworkType.UNKNOWN

    parent = _find_direct_child(root, "parent")
    if parent is not None and _has_spring_boot_group(parent):
        return FrameworkType.SPRING_BOOT

    dependencies = _find_direct_child(root, "dependencies")
    if dependencies is not None:
        for dependency in dependencies:
            if (
                _local_name(dependency.tag) == "dependency"
                and _has_spring_boot_group(dependency)
            ):
                return FrameworkType.SPRING_BOOT

    return FrameworkType.UNKNOWN


def _has_spring_boot_group(element: ET.Element) -> bool:
    group_id = _find_direct_child(element, "groupId")
    return group_id is not None and (group_id.text or "").strip() == SPRING_BOOT_GROUP


def _find_direct_child(element: ET.Element, name: str) -> ET.Element | None:
    return next(
        (child for child in element if _local_name(child.tag) == name),
        None,
    )


def _local_name(tag: str) -> str:
    return tag.rsplit("}", maxsplit=1)[-1]
