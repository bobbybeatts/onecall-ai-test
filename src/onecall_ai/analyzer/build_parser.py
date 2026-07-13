from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from pathlib import Path

from onecall_ai.analyzer.models import BuildMetadata, ValidatedProject

GRADLE_SETTINGS_FILES = ("settings.gradle", "settings.gradle.kts")
MAVEN_BUILD_FILE = "pom.xml"

ROOT_PROJECT_NAME_PATTERN = re.compile(
    r'^\s*rootProject\.name\s*=\s*(["\'])(?P<name>.*?)\1\s*;?\s*(?://.*)?$',
    re.MULTILINE,
)
GRADLE_BLOCK_COMMENT_PATTERN = re.compile(r"/\*.*?\*/", re.DOTALL)


def parse_build_metadata(project: ValidatedProject) -> BuildMetadata:
    build_files = frozenset(project.build_files)

    for file_name in GRADLE_SETTINGS_FILES:
        if file_name not in build_files:
            continue

        project_name = _parse_gradle_project_name(project.path / file_name)
        if project_name:
            return BuildMetadata(project_name=project_name)

    if MAVEN_BUILD_FILE in build_files:
        project_name = _parse_maven_project_name(project.path / MAVEN_BUILD_FILE)
        if project_name:
            return BuildMetadata(project_name=project_name)

    return BuildMetadata(project_name=project.path.name)


def _parse_gradle_project_name(path: Path) -> str | None:
    try:
        content = path.read_text(encoding="utf-8-sig")
    except (OSError, UnicodeError):
        return None

    content = GRADLE_BLOCK_COMMENT_PATTERN.sub("", content)

    for match in ROOT_PROJECT_NAME_PATTERN.finditer(content):
        project_name = match.group("name").strip()
        if project_name:
            return project_name

    return None


def _parse_maven_project_name(path: Path) -> str | None:
    try:
        root = ET.parse(path).getroot()
    except (ET.ParseError, LookupError, OSError, UnicodeError):
        return None

    if _local_name(root.tag) != "project":
        return None

    for child in root:
        if _local_name(child.tag) != "artifactId":
            continue

        project_name = (child.text or "").strip()
        return project_name or None

    return None


def _local_name(tag: str) -> str:
    return tag.rsplit("}", maxsplit=1)[-1]
