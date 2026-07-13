from __future__ import annotations

from pathlib import Path

from onecall_ai.analyzer.build_parser import parse_build_metadata
from onecall_ai.analyzer.detector import detect_build_tool
from onecall_ai.analyzer.framework_detector import detect_framework
from onecall_ai.analyzer.java_version_detector import detect_java_version
from onecall_ai.analyzer.models import ProjectAnalysis
from onecall_ai.analyzer.package_analyzer import analyze_packages
from onecall_ai.analyzer.source_scanner import scan_java_sources
from onecall_ai.analyzer.validator import validate_project


def analyze_project(path: str | Path) -> ProjectAnalysis:
    project = validate_project(path)
    build = detect_build_tool(project)
    metadata = parse_build_metadata(project)
    framework = detect_framework(project, build, metadata)
    java_version = detect_java_version(project, build)
    java_sources = scan_java_sources(project)
    packages = analyze_packages(java_sources)
    warnings = (
        build.warnings
        + java_version.warnings
        + java_sources.warnings
        + packages.warnings
    )

    return ProjectAnalysis(
        project=project,
        build=build,
        metadata=metadata,
        framework=framework,
        java_version=java_version,
        java_sources=java_sources,
        packages=packages,
        warnings=warnings,
    )
