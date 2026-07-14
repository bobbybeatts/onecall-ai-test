"""Project analysis utilities."""

from onecall_ai.analyzer.build_parser import parse_build_metadata
from onecall_ai.analyzer.detector import detect_build_tool
from onecall_ai.analyzer.endpoint_analyzer import analyze_api_endpoints
from onecall_ai.analyzer.exceptions import ProjectValidationError
from onecall_ai.analyzer.framework_detector import detect_framework
from onecall_ai.analyzer.java_source_facts import analyze_java_source_facts
from onecall_ai.analyzer.java_version_detector import detect_java_version
from onecall_ai.analyzer.models import (
    ApiEndpointInfo,
    BuildInfo,
    BuildMetadata,
    BuildTool,
    EndpointAnalysis,
    EndpointAnnotationEvidence,
    EndpointAnnotationResolution,
    EndpointMappingScope,
    EvidenceStrength,
    FrameworkInfo,
    FrameworkType,
    HttpMethod,
    JavaAnnotationInfo,
    JavaFileAnalysisStatus,
    JavaFileFacts,
    JavaImportInfo,
    JavaPackageInfo,
    JavaSourceFacts,
    JavaSourceInfo,
    JavaTopLevelTypeInfo,
    JavaTypeKind,
    JavaTypeModifier,
    JavaVersionInfo,
    JavaVersionSource,
    PackageAnalysis,
    ProjectAnalysis,
    RoleAnalysis,
    RoleEvidence,
    RoleEvidenceKind,
    SemanticRole,
    TypeRoleInfo,
    ValidatedProject,
)
from onecall_ai.analyzer.package_analyzer import analyze_packages
from onecall_ai.analyzer.role_classifier import classify_spring_roles
from onecall_ai.analyzer.service import analyze_project
from onecall_ai.analyzer.source_scanner import scan_java_sources
from onecall_ai.analyzer.validator import validate_project

__all__ = [
    "ApiEndpointInfo",
    "BuildInfo",
    "BuildMetadata",
    "BuildTool",
    "EvidenceStrength",
    "EndpointAnalysis",
    "EndpointAnnotationEvidence",
    "EndpointAnnotationResolution",
    "EndpointMappingScope",
    "FrameworkInfo",
    "FrameworkType",
    "HttpMethod",
    "JavaAnnotationInfo",
    "JavaFileAnalysisStatus",
    "JavaFileFacts",
    "JavaImportInfo",
    "JavaPackageInfo",
    "JavaSourceFacts",
    "JavaSourceInfo",
    "JavaTopLevelTypeInfo",
    "JavaTypeKind",
    "JavaTypeModifier",
    "JavaVersionInfo",
    "JavaVersionSource",
    "PackageAnalysis",
    "ProjectAnalysis",
    "ProjectValidationError",
    "RoleAnalysis",
    "RoleEvidence",
    "RoleEvidenceKind",
    "SemanticRole",
    "TypeRoleInfo",
    "ValidatedProject",
    "analyze_api_endpoints",
    "analyze_java_source_facts",
    "analyze_packages",
    "analyze_project",
    "classify_spring_roles",
    "detect_build_tool",
    "detect_framework",
    "detect_java_version",
    "parse_build_metadata",
    "scan_java_sources",
    "validate_project",
]
