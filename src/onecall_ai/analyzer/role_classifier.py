from __future__ import annotations

from collections import Counter

from onecall_ai.analyzer.models import (
    EvidenceStrength,
    JavaAnnotationInfo,
    JavaFileAnalysisStatus,
    JavaFileFacts,
    JavaImportInfo,
    JavaSourceFacts,
    JavaTopLevelTypeInfo,
    JavaTypeKind,
    RoleAnalysis,
    RoleEvidence,
    RoleEvidenceKind,
    SemanticRole,
    TypeRoleInfo,
)

_ANNOTATION_ROLES = {
    "org.springframework.web.bind.annotation.RestController": SemanticRole.CONTROLLER,
    "org.springframework.stereotype.Controller": SemanticRole.CONTROLLER,
    "org.springframework.stereotype.Service": SemanticRole.SERVICE,
    "org.springframework.stereotype.Repository": SemanticRole.REPOSITORY,
    "jakarta.persistence.Entity": SemanticRole.ENTITY,
    "javax.persistence.Entity": SemanticRole.ENTITY,
    "jakarta.persistence.Table": SemanticRole.ENTITY,
    "javax.persistence.Table": SemanticRole.ENTITY,
    "org.springframework.context.annotation.Configuration": SemanticRole.CONFIGURATION,
    "org.springframework.stereotype.Component": SemanticRole.COMPONENT,
}
_SUPPORTED_SIMPLE_ANNOTATIONS = frozenset(
    name.rsplit(".", maxsplit=1)[-1] for name in _ANNOTATION_ROLES
)
_PACKAGE_ROLES = {
    "controller": SemanticRole.CONTROLLER,
    "controllers": SemanticRole.CONTROLLER,
    "service": SemanticRole.SERVICE,
    "services": SemanticRole.SERVICE,
    "repository": SemanticRole.REPOSITORY,
    "repositories": SemanticRole.REPOSITORY,
    "entity": SemanticRole.ENTITY,
    "entities": SemanticRole.ENTITY,
    "dto": SemanticRole.DTO,
    "dtos": SemanticRole.DTO,
    "config": SemanticRole.CONFIGURATION,
    "configuration": SemanticRole.CONFIGURATION,
    "exception": SemanticRole.EXCEPTION,
    "exceptions": SemanticRole.EXCEPTION,
    "component": SemanticRole.COMPONENT,
    "components": SemanticRole.COMPONENT,
}
_TYPE_SUFFIX_ROLES = (
    ("Controller", SemanticRole.CONTROLLER),
    ("Service", SemanticRole.SERVICE),
    ("Repository", SemanticRole.REPOSITORY),
    ("Entity", SemanticRole.ENTITY),
    ("Dto", SemanticRole.DTO),
    ("DTO", SemanticRole.DTO),
    ("Request", SemanticRole.DTO),
    ("Response", SemanticRole.DTO),
    ("Configuration", SemanticRole.CONFIGURATION),
    ("Config", SemanticRole.CONFIGURATION),
    ("Exception", SemanticRole.EXCEPTION),
    ("Component", SemanticRole.COMPONENT),
)
_ROLE_ORDER = {role: index for index, role in enumerate(SemanticRole)}
_STRENGTH_ORDER = {
    EvidenceStrength.EXPLICIT: 0,
    EvidenceStrength.STRUCTURAL: 1,
    EvidenceStrength.CONVENTION: 2,
}
_KIND_ORDER = {
    RoleEvidenceKind.QUALIFIED_ANNOTATION: 0,
    RoleEvidenceKind.IMPORTED_ANNOTATION: 1,
    RoleEvidenceKind.TYPE_KIND: 2,
    RoleEvidenceKind.PACKAGE_NAME: 3,
    RoleEvidenceKind.TYPE_NAME: 4,
}


def classify_spring_roles(source_facts: JavaSourceFacts) -> RoleAnalysis:
    type_results: list[TypeRoleInfo] = []
    warnings: list[str] = []
    partial_files = 0
    skipped_files = 0

    for file_facts in sorted(source_facts.files, key=_file_sort_key):
        if file_facts.status is JavaFileAnalysisStatus.PARTIAL:
            partial_files += 1
        elif file_facts.status is JavaFileAnalysisStatus.SKIPPED:
            skipped_files += 1

        for type_info in sorted(file_facts.top_level_types, key=_type_sort_key):
            result, type_warnings = _classify_type(
                type_info,
                file_facts.imports,
            )
            type_results.append(result)
            warnings.extend(type_warnings)

    type_results.sort(
        key=lambda item: (
            item.type_id,
            item.source_file.as_posix(),
            item.declaration_line,
        )
    )
    warnings.extend(_duplicate_identity_warnings(type_results))

    if partial_files or skipped_files:
        warnings.append(
            "Role classification coverage is incomplete: "
            f"{partial_files} partial file(s), {skipped_files} skipped file(s)."
        )

    return RoleAnalysis(types=tuple(type_results), warnings=tuple(warnings))


def _classify_type(
    type_info: JavaTopLevelTypeInfo,
    imports: tuple[JavaImportInfo, ...],
) -> tuple[TypeRoleInfo, tuple[str, ...]]:
    evidence: set[RoleEvidence] = set()
    warnings: list[str] = []

    for annotation in sorted(
        type_info.annotations,
        key=lambda item: (item.declaration_line, item.name),
    ):
        annotation_evidence, warning = _annotation_evidence(
            type_info,
            annotation,
            imports,
        )
        if annotation_evidence is not None:
            evidence.add(annotation_evidence)
        if warning is not None:
            warnings.append(warning)

    _add_package_evidence(type_info, evidence)
    _add_type_name_evidence(type_info, evidence)
    _add_structural_evidence(type_info, evidence)

    explicit_roles = {
        item.role
        for item in evidence
        if item.strength is EvidenceStrength.EXPLICIT
        and item.role is not SemanticRole.COMPONENT
    }
    if len(explicit_roles) > 1:
        ordered_roles = sorted(explicit_roles, key=_role_sort_key)
        warnings.append(
            f"Conflicting explicit semantic roles were found for type "
            f"{type_info.qualified_name}: "
            f"{', '.join(role.value for role in ordered_roles)}."
        )

    ordered_evidence = tuple(sorted(evidence, key=_evidence_sort_key))
    roles = tuple(
        sorted({item.role for item in ordered_evidence}, key=_role_sort_key)
    )
    if not roles:
        roles = (SemanticRole.UNKNOWN,)

    return (
        TypeRoleInfo(
            type_id=type_info.qualified_name,
            source_file=type_info.source_file,
            declaration_line=type_info.declaration_line,
            roles=roles,
            evidence=ordered_evidence,
        ),
        tuple(warnings),
    )


def _annotation_evidence(
    type_info: JavaTopLevelTypeInfo,
    annotation: JavaAnnotationInfo,
    imports: tuple[JavaImportInfo, ...],
) -> tuple[RoleEvidence | None, str | None]:
    direct_role = _ANNOTATION_ROLES.get(annotation.name)
    if direct_role is not None:
        return (
            _evidence(
                type_info,
                direct_role,
                RoleEvidenceKind.QUALIFIED_ANNOTATION,
                annotation.name,
                EvidenceStrength.EXPLICIT,
                annotation.declaration_line,
            ),
            None,
        )

    if "." in annotation.name:
        return None, None

    matching_imports = sorted(
        {
            item.name
            for item in imports
            if not item.is_static
            and not item.is_wildcard
            and item.name.rsplit(".", maxsplit=1)[-1] == annotation.name
        }
    )
    if len(matching_imports) > 1:
        return (
            None,
            f"Ambiguous annotation imports for @{annotation.name} on type "
            f"{type_info.qualified_name}: {', '.join(matching_imports)}.",
        )

    if matching_imports:
        imported_name = matching_imports[0]
        imported_role = _ANNOTATION_ROLES.get(imported_name)
        if imported_role is None:
            return None, None
        return (
            _evidence(
                type_info,
                imported_role,
                RoleEvidenceKind.IMPORTED_ANNOTATION,
                imported_name,
                EvidenceStrength.EXPLICIT,
                annotation.declaration_line,
            ),
            None,
        )

    if annotation.name in _SUPPORTED_SIMPLE_ANNOTATIONS:
        return (
            None,
            f"Could not resolve supported role annotation @{annotation.name} "
            f"for type {type_info.qualified_name} without an exact import.",
        )

    return None, None


def _add_package_evidence(
    type_info: JavaTopLevelTypeInfo,
    evidence: set[RoleEvidence],
) -> None:
    if type_info.package_name is None:
        return

    for segment in type_info.package_name.split("."):
        normalized_segment = segment.lower()
        role = _PACKAGE_ROLES.get(normalized_segment)
        if role is not None:
            evidence.add(
                _evidence(
                    type_info,
                    role,
                    RoleEvidenceKind.PACKAGE_NAME,
                    normalized_segment,
                    EvidenceStrength.CONVENTION,
                    type_info.declaration_line,
                )
            )


def _add_type_name_evidence(
    type_info: JavaTopLevelTypeInfo,
    evidence: set[RoleEvidence],
) -> None:
    for suffix, role in _TYPE_SUFFIX_ROLES:
        if type_info.name.endswith(suffix):
            evidence.add(
                _evidence(
                    type_info,
                    role,
                    RoleEvidenceKind.TYPE_NAME,
                    suffix,
                    EvidenceStrength.CONVENTION,
                    type_info.declaration_line,
                )
            )


def _add_structural_evidence(
    type_info: JavaTopLevelTypeInfo,
    evidence: set[RoleEvidence],
) -> None:
    roles = {item.role for item in evidence}
    if (
        SemanticRole.REPOSITORY in roles
        and type_info.kind is JavaTypeKind.INTERFACE
    ):
        evidence.add(
            _evidence(
                type_info,
                SemanticRole.REPOSITORY,
                RoleEvidenceKind.TYPE_KIND,
                type_info.kind.value,
                EvidenceStrength.STRUCTURAL,
                type_info.declaration_line,
            )
        )
    if SemanticRole.DTO in roles and type_info.kind is JavaTypeKind.RECORD:
        evidence.add(
            _evidence(
                type_info,
                SemanticRole.DTO,
                RoleEvidenceKind.TYPE_KIND,
                type_info.kind.value,
                EvidenceStrength.STRUCTURAL,
                type_info.declaration_line,
            )
        )


def _evidence(
    type_info: JavaTopLevelTypeInfo,
    role: SemanticRole,
    kind: RoleEvidenceKind,
    value: str,
    strength: EvidenceStrength,
    declaration_line: int,
) -> RoleEvidence:
    return RoleEvidence(
        role=role,
        kind=kind,
        value=value,
        strength=strength,
        source_file=type_info.source_file,
        declaration_line=declaration_line,
    )


def _duplicate_identity_warnings(
    types: list[TypeRoleInfo],
) -> tuple[str, ...]:
    counts = Counter(item.type_id for item in types)
    return tuple(
        "Duplicate semantic type identity was found in JavaSourceFacts: "
        f"{type_id} ({counts[type_id]} declarations)."
        for type_id in sorted(counts)
        if counts[type_id] > 1
    )


def _file_sort_key(file_facts: JavaFileFacts) -> tuple[str, str]:
    return (file_facts.source_file.as_posix(), file_facts.status.value)


def _type_sort_key(type_info: JavaTopLevelTypeInfo) -> tuple[str, str, int]:
    return (
        type_info.qualified_name,
        type_info.source_file.as_posix(),
        type_info.declaration_line,
    )


def _role_sort_key(role: SemanticRole) -> int:
    return _ROLE_ORDER[role]


def _evidence_sort_key(
    evidence: RoleEvidence,
) -> tuple[int, int, int, int, str]:
    return (
        _STRENGTH_ORDER[evidence.strength],
        _KIND_ORDER[evidence.kind],
        _ROLE_ORDER[evidence.role],
        evidence.declaration_line,
        evidence.value,
    )
