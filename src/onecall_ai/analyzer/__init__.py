"""Project analysis utilities."""

from onecall_ai.analyzer.build_parser import parse_build_metadata
from onecall_ai.analyzer.detector import detect_build_tool
from onecall_ai.analyzer.exceptions import ProjectValidationError
from onecall_ai.analyzer.framework_detector import detect_framework
from onecall_ai.analyzer.java_version_detector import detect_java_version
from onecall_ai.analyzer.models import (
    BuildInfo,
    BuildMetadata,
    BuildTool,
    FrameworkInfo,
    FrameworkType,
    JavaVersionInfo,
    JavaVersionSource,
    ProjectAnalysis,
    ValidatedProject,
)
from onecall_ai.analyzer.service import analyze_project
from onecall_ai.analyzer.validator import validate_project

__all__ = [
    "BuildInfo",
    "BuildMetadata",
    "BuildTool",
    "FrameworkInfo",
    "FrameworkType",
    "JavaVersionInfo",
    "JavaVersionSource",
    "ProjectAnalysis",
    "ProjectValidationError",
    "ValidatedProject",
    "analyze_project",
    "detect_build_tool",
    "detect_framework",
    "detect_java_version",
    "parse_build_metadata",
    "validate_project",
]
