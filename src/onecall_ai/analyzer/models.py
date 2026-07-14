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


class JavaTypeKind(StrEnum):
    CLASS = "Class"
    INTERFACE = "Interface"
    ENUM = "Enum"
    RECORD = "Record"
    ANNOTATION = "Annotation"


class JavaTypeModifier(StrEnum):
    PUBLIC = "public"
    ABSTRACT = "abstract"
    FINAL = "final"
    SEALED = "sealed"
    NON_SEALED = "non-sealed"
    STRICTFP = "strictfp"


class JavaFileAnalysisStatus(StrEnum):
    ANALYZED = "Analyzed"
    PARTIAL = "Partial"
    SKIPPED = "Skipped"


@dataclass(frozen=True)
class JavaImportInfo:
    name: str
    is_static: bool
    is_wildcard: bool
    declaration_line: int


@dataclass(frozen=True)
class JavaAnnotationInfo:
    name: str
    declaration_line: int


@dataclass(frozen=True)
class JavaTopLevelTypeInfo:
    name: str
    qualified_name: str
    kind: JavaTypeKind
    package_name: str | None
    source_file: Path
    declaration_line: int
    modifiers: tuple[JavaTypeModifier, ...] = ()
    annotations: tuple[JavaAnnotationInfo, ...] = ()


@dataclass(frozen=True)
class JavaFileFacts:
    source_file: Path
    package_name: str | None
    imports: tuple[JavaImportInfo, ...]
    top_level_types: tuple[JavaTopLevelTypeInfo, ...]
    status: JavaFileAnalysisStatus
    warnings: tuple[str, ...] = ()


@dataclass(frozen=True)
class JavaSourceFacts:
    files: tuple[JavaFileFacts, ...]
    warnings: tuple[str, ...] = ()


class SemanticRole(StrEnum):
    CONTROLLER = "Controller"
    SERVICE = "Service"
    REPOSITORY = "Repository"
    ENTITY = "Entity"
    DTO = "DTO"
    CONFIGURATION = "Configuration"
    EXCEPTION = "Exception"
    COMPONENT = "Component"
    UNKNOWN = "Unknown"


class EvidenceStrength(StrEnum):
    EXPLICIT = "Explicit"
    STRUCTURAL = "Structural"
    CONVENTION = "Convention"


class RoleEvidenceKind(StrEnum):
    QUALIFIED_ANNOTATION = "Qualified annotation"
    IMPORTED_ANNOTATION = "Imported annotation"
    TYPE_KIND = "Type kind"
    PACKAGE_NAME = "Package convention"
    TYPE_NAME = "Type name convention"


@dataclass(frozen=True)
class RoleEvidence:
    role: SemanticRole
    kind: RoleEvidenceKind
    value: str
    strength: EvidenceStrength
    source_file: Path
    declaration_line: int


@dataclass(frozen=True)
class TypeRoleInfo:
    type_id: str
    source_file: Path
    declaration_line: int
    roles: tuple[SemanticRole, ...]
    evidence: tuple[RoleEvidence, ...]


@dataclass(frozen=True)
class RoleAnalysis:
    types: tuple[TypeRoleInfo, ...]
    warnings: tuple[str, ...] = ()


class HttpMethod(StrEnum):
    ANY = "ANY"
    GET = "GET"
    POST = "POST"
    PUT = "PUT"
    PATCH = "PATCH"
    DELETE = "DELETE"
    HEAD = "HEAD"
    OPTIONS = "OPTIONS"
    TRACE = "TRACE"


class EndpointMappingScope(StrEnum):
    TYPE = "Type"
    METHOD = "Method"


class EndpointAnnotationResolution(StrEnum):
    QUALIFIED = "Qualified"
    IMPORTED = "Imported"


@dataclass(frozen=True)
class EndpointAnnotationEvidence:
    annotation_name: str
    resolution: EndpointAnnotationResolution
    scope: EndpointMappingScope
    source_file: Path
    declaration_line: int


@dataclass(frozen=True)
class ApiEndpointInfo:
    endpoint_id: str
    http_method: HttpMethod
    path: str
    declaring_type_id: str
    handler_method_id: str
    method_name: str
    source_file: Path
    declaration_line: int
    mapping_evidence: tuple[EndpointAnnotationEvidence, ...]
    controller_evidence: tuple[RoleEvidence, ...]


@dataclass(frozen=True)
class EndpointAnalysis:
    endpoints: tuple[ApiEndpointInfo, ...]
    warnings: tuple[str, ...] = ()


class RepositoryCategory(StrEnum):
    SPRING_DATA = "Spring Data Repository"
    CUSTOM_INTERFACE = "Custom Repository Interface"
    IMPLEMENTATION = "Repository Implementation"
    UNKNOWN = "Unknown Repository-like Type"


class RepositoryEvidenceKind(StrEnum):
    SPRING_DATA_INHERITANCE = "Spring Data inheritance"
    CUSTOM_INHERITANCE = "Custom repository inheritance"
    REPOSITORY_ANNOTATION = "Repository annotation"
    ROLE_ANALYSIS = "Role analysis"
    TYPE_NAME = "Repository type name"
    IMPLEMENTATION_NAME = "Repository implementation name"


class QueryDslEvidenceKind(StrEnum):
    PREDICATE_EXECUTOR = "QuerydslPredicateExecutor inheritance"
    REPOSITORY_SUPPORT = "QuerydslRepositorySupport inheritance"
    Q_TYPE_IMPORT = "QueryDSL Q-type import"
    Q_TYPE_USAGE = "QueryDSL Q-type usage"
    JPA_QUERY_FACTORY_IMPORT = "JPAQueryFactory import"
    JPA_QUERY_FACTORY_USAGE = "JPAQueryFactory usage"


class QueryDslStatus(StrEnum):
    DETECTED = "Detected"
    NOT_DETECTED = "Not detected"
    UNKNOWN = "Unknown"


class RepositoryRelationKind(StrEnum):
    DIRECT_IMPLEMENTATION = "Direct implementation"
    NAMING_CONVENTION = "Implementation naming convention"


@dataclass(frozen=True)
class RepositoryEvidence:
    kind: RepositoryEvidenceKind
    value: str
    source_file: Path
    declaration_line: int


@dataclass(frozen=True)
class QueryDslEvidence:
    kind: QueryDslEvidenceKind
    value: str
    declaring_type_id: str
    source_file: Path
    declaration_line: int


@dataclass(frozen=True)
class RepositoryTypeInfo:
    type_id: str
    category: RepositoryCategory
    domain_type: str | None
    id_type: str | None
    source_file: Path
    declaration_line: int
    evidence: tuple[RepositoryEvidence, ...]
    role_evidence: tuple[RoleEvidence, ...]
    querydsl_evidence: tuple[QueryDslEvidence, ...]


@dataclass(frozen=True)
class RepositoryRelation:
    relation_id: str
    interface_type_id: str
    implementation_type_id: str
    kinds: tuple[RepositoryRelationKind, ...]
    source_file: Path
    declaration_line: int


@dataclass(frozen=True)
class QueryDslInfo:
    status: QueryDslStatus
    evidence: tuple[QueryDslEvidence, ...]


@dataclass(frozen=True)
class RepositoryAnalysis:
    repositories: tuple[RepositoryTypeInfo, ...]
    relations: tuple[RepositoryRelation, ...]
    querydsl: QueryDslInfo
    warnings: tuple[str, ...] = ()


class TypeDependencyKind(StrEnum):
    IMPORT = "Import"
    EXTENDS = "Extends"
    IMPLEMENTS = "Implements"


class TypeReferenceResolution(StrEnum):
    PROJECT = "Project"
    EXTERNAL = "External"
    UNRESOLVED = "Unresolved"


@dataclass(frozen=True)
class TypeDependencyEvidence:
    source_file: Path
    declaration_line: int
    reference_name: str


@dataclass(frozen=True)
class TypeDependency:
    dependency_id: str
    source_type_id: str
    target_type_id: str | None
    target_name: str
    kind: TypeDependencyKind
    resolution: TypeReferenceResolution
    evidence: tuple[TypeDependencyEvidence, ...]


@dataclass(frozen=True)
class TypeDependencyAnalysis:
    dependencies: tuple[TypeDependency, ...]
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
