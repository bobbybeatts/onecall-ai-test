from __future__ import annotations

from onecall_ai.analyzer.models import BuildInfo, BuildTool, ValidatedProject

GRADLE_BUILD_FILES = frozenset({"build.gradle", "build.gradle.kts"})
GRADLE_SETTINGS_FILES = frozenset({"settings.gradle", "settings.gradle.kts"})
MAVEN_BUILD_FILE = "pom.xml"

MISSING_GRADLE_BUILD_WARNING = (
    "Gradle settings file was found, but no Gradle build file exists."
)


def detect_build_tool(project: ValidatedProject) -> BuildInfo:
    build_files = frozenset(project.build_files)
    has_gradle_build = bool(build_files & GRADLE_BUILD_FILES)
    has_gradle_settings = bool(build_files & GRADLE_SETTINGS_FILES)

    if has_gradle_build:
        return BuildInfo(tool=BuildTool.GRADLE)

    if has_gradle_settings:
        return BuildInfo(
            tool=BuildTool.GRADLE,
            warnings=(MISSING_GRADLE_BUILD_WARNING,),
        )

    if MAVEN_BUILD_FILE in build_files:
        return BuildInfo(tool=BuildTool.MAVEN)

    raise ValueError("ValidatedProject does not contain a supported build file.")
