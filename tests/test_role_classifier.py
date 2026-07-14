from __future__ import annotations

from dataclasses import FrozenInstanceError
from pathlib import Path

import pytest

from onecall_ai.analyzer import (
    EvidenceStrength,
    JavaAnnotationInfo,
    JavaFileAnalysisStatus,
    JavaFileFacts,
    JavaImportInfo,
    JavaSourceFacts,
    JavaTopLevelTypeInfo,
    JavaTypeKind,
    JavaTypeModifier,
    RoleAnalysis,
    RoleEvidenceKind,
    SemanticRole,
    classify_spring_roles,
)


def top_level_type(
    name: str,
    *,
    package_name: str | None = "com.example",
    source_file: Path | None = None,
    line: int = 10,
    kind: JavaTypeKind = JavaTypeKind.CLASS,
    annotations: tuple[JavaAnnotationInfo, ...] = (),
    modifiers: tuple[JavaTypeModifier, ...] = (),
) -> JavaTopLevelTypeInfo:
    source_file = source_file or Path(f"/project/src/main/java/{name}.java")
    qualified_name = f"{package_name}.{name}" if package_name else name
    return JavaTopLevelTypeInfo(
        name=name,
        qualified_name=qualified_name,
        kind=kind,
        package_name=package_name,
        source_file=source_file,
        declaration_line=line,
        modifiers=modifiers,
        annotations=annotations,
    )


def source_facts(
    *types: JavaTopLevelTypeInfo,
    imports: tuple[JavaImportInfo, ...] = (),
    status: JavaFileAnalysisStatus = JavaFileAnalysisStatus.ANALYZED,
    warnings: tuple[str, ...] = (),
) -> JavaSourceFacts:
    source_file = (
        types[0].source_file
        if types
        else Path("/project/src/main/java/Empty.java")
    )
    return JavaSourceFacts(
        files=(
            JavaFileFacts(
                source_file=source_file,
                package_name=types[0].package_name if types else "com.example",
                imports=imports,
                top_level_types=types,
                status=status,
                warnings=warnings,
            ),
        ),
        warnings=warnings,
    )


def exact_import(name: str, line: int = 2) -> JavaImportInfo:
    return JavaImportInfo(
        name=name,
        is_static=False,
        is_wildcard=False,
        declaration_line=line,
    )


@pytest.mark.parametrize(
    ("annotation_name", "role"),
    (
        (
            "org.springframework.web.bind.annotation.RestController",
            SemanticRole.CONTROLLER,
        ),
        ("org.springframework.stereotype.Controller", SemanticRole.CONTROLLER),
        ("org.springframework.stereotype.Service", SemanticRole.SERVICE),
        ("org.springframework.stereotype.Repository", SemanticRole.REPOSITORY),
        ("jakarta.persistence.Entity", SemanticRole.ENTITY),
        ("javax.persistence.Entity", SemanticRole.ENTITY),
        ("jakarta.persistence.Table", SemanticRole.ENTITY),
        ("javax.persistence.Table", SemanticRole.ENTITY),
        (
            "org.springframework.context.annotation.Configuration",
            SemanticRole.CONFIGURATION,
        ),
        ("org.springframework.stereotype.Component", SemanticRole.COMPONENT),
    ),
)
def test_classifies_exact_imported_annotations(
    annotation_name: str,
    role: SemanticRole,
) -> None:
    simple_name = annotation_name.rsplit(".", maxsplit=1)[-1]
    type_info = top_level_type(
        "Sample",
        annotations=(JavaAnnotationInfo(simple_name, 8),),
    )

    result = classify_spring_roles(
        source_facts(type_info, imports=(exact_import(annotation_name),))
    )

    assert result.types[0].roles == (role,)
    assert result.types[0].evidence[0].kind is RoleEvidenceKind.IMPORTED_ANNOTATION
    assert result.types[0].evidence[0].strength is EvidenceStrength.EXPLICIT
    assert result.types[0].evidence[0].value == annotation_name
    assert result.types[0].evidence[0].declaration_line == 8
    assert result.warnings == ()


def test_classifies_fully_qualified_annotation_without_import() -> None:
    annotation_name = (
        "org.springframework.web.bind.annotation.RestController"
    )
    type_info = top_level_type(
        "Sample",
        annotations=(JavaAnnotationInfo(annotation_name, 4),),
    )

    result = classify_spring_roles(source_facts(type_info))

    assert result.types[0].roles == (SemanticRole.CONTROLLER,)
    assert result.types[0].evidence[0].kind is RoleEvidenceKind.QUALIFIED_ANNOTATION
    assert result.types[0].evidence[0].source_file == type_info.source_file


def test_does_not_treat_custom_same_simple_name_as_spring_annotation() -> None:
    type_info = top_level_type(
        "Sample",
        annotations=(JavaAnnotationInfo("Service", 5),),
    )

    result = classify_spring_roles(
        source_facts(
            type_info,
            imports=(exact_import("com.example.annotations.Service"),),
        )
    )

    assert result.types[0].roles == (SemanticRole.UNKNOWN,)
    assert result.types[0].evidence == ()
    assert result.warnings == ()


@pytest.mark.parametrize("with_wildcard", (False, True))
def test_unresolved_simple_annotation_is_unknown_and_warns(
    with_wildcard: bool,
) -> None:
    type_info = top_level_type(
        "Sample",
        annotations=(JavaAnnotationInfo("Service", 5),),
    )
    imports = (
        JavaImportInfo(
            name="org.springframework.stereotype",
            is_static=False,
            is_wildcard=True,
            declaration_line=2,
        ),
    ) if with_wildcard else ()

    result = classify_spring_roles(
        source_facts(type_info, imports=imports)
    )

    assert result.types[0].roles == (SemanticRole.UNKNOWN,)
    assert result.warnings == (
        "Could not resolve supported role annotation @Service for type "
        "com.example.Sample without an exact import.",
    )


def test_ambiguous_exact_imports_are_not_resolved() -> None:
    type_info = top_level_type(
        "Sample",
        annotations=(JavaAnnotationInfo("Service", 5),),
    )

    result = classify_spring_roles(
        source_facts(
            type_info,
            imports=(
                exact_import("com.custom.Service"),
                exact_import("org.springframework.stereotype.Service", line=3),
            ),
        )
    )

    assert result.types[0].roles == (SemanticRole.UNKNOWN,)
    assert result.warnings == (
        "Ambiguous annotation imports for @Service on type "
        "com.example.Sample: com.custom.Service, "
        "org.springframework.stereotype.Service.",
    )


def test_orders_annotation_warnings_by_source_position() -> None:
    type_info = top_level_type(
        "Sample",
        annotations=(
            JavaAnnotationInfo("Service", 10),
            JavaAnnotationInfo("Controller", 4),
        ),
    )

    result = classify_spring_roles(source_facts(type_info))

    assert result.warnings == (
        "Could not resolve supported role annotation @Controller for type "
        "com.example.Sample without an exact import.",
        "Could not resolve supported role annotation @Service for type "
        "com.example.Sample without an exact import.",
    )


@pytest.mark.parametrize(
    ("segment", "role"),
    (
        ("controllers", SemanticRole.CONTROLLER),
        ("services", SemanticRole.SERVICE),
        ("repositories", SemanticRole.REPOSITORY),
        ("entities", SemanticRole.ENTITY),
        ("dtos", SemanticRole.DTO),
        ("configuration", SemanticRole.CONFIGURATION),
        ("exceptions", SemanticRole.EXCEPTION),
        ("components", SemanticRole.COMPONENT),
    ),
)
def test_classifies_exact_package_segments(
    segment: str,
    role: SemanticRole,
) -> None:
    type_info = top_level_type(
        "Sample",
        package_name=f"com.example.{segment}",
    )

    result = classify_spring_roles(source_facts(type_info))

    assert result.types[0].roles == (role,)
    assert result.types[0].evidence[0].kind is RoleEvidenceKind.PACKAGE_NAME
    assert result.types[0].evidence[0].value == segment
    assert result.types[0].evidence[0].strength is EvidenceStrength.CONVENTION


@pytest.mark.parametrize(
    ("type_name", "role"),
    (
        ("OrderController", SemanticRole.CONTROLLER),
        ("OrderService", SemanticRole.SERVICE),
        ("OrderRepository", SemanticRole.REPOSITORY),
        ("OrderEntity", SemanticRole.ENTITY),
        ("OrderDto", SemanticRole.DTO),
        ("CreateOrderRequest", SemanticRole.DTO),
        ("OrderResponse", SemanticRole.DTO),
        ("OrderConfiguration", SemanticRole.CONFIGURATION),
        ("OrderException", SemanticRole.EXCEPTION),
        ("OrderComponent", SemanticRole.COMPONENT),
    ),
)
def test_classifies_type_name_suffixes(
    type_name: str,
    role: SemanticRole,
) -> None:
    result = classify_spring_roles(source_facts(top_level_type(type_name)))

    assert result.types[0].roles == (role,)
    assert any(
        item.kind is RoleEvidenceKind.TYPE_NAME
        and item.role is role
        and item.strength is EvidenceStrength.CONVENTION
        for item in result.types[0].evidence
    )


def test_adds_only_limited_structural_support() -> None:
    repository = top_level_type(
        "OrderRepository",
        kind=JavaTypeKind.INTERFACE,
    )
    dto = top_level_type(
        "OrderDto",
        kind=JavaTypeKind.RECORD,
        source_file=repository.source_file,
        line=20,
    )

    result = classify_spring_roles(source_facts(repository, dto))

    by_id = {item.type_id: item for item in result.types}
    repository_evidence = by_id[repository.qualified_name].evidence
    dto_evidence = by_id[dto.qualified_name].evidence
    assert repository_evidence[0].kind is RoleEvidenceKind.TYPE_KIND
    assert repository_evidence[0].value == JavaTypeKind.INTERFACE.value
    assert dto_evidence[0].kind is RoleEvidenceKind.TYPE_KIND
    assert dto_evidence[0].value == JavaTypeKind.RECORD.value


@pytest.mark.parametrize(
    "kind",
    tuple(JavaTypeKind),
)
def test_type_kind_and_modifier_alone_do_not_create_role(
    kind: JavaTypeKind,
) -> None:
    type_info = top_level_type(
        "Sample",
        package_name=None,
        kind=kind,
        modifiers=(JavaTypeModifier.PUBLIC, JavaTypeModifier.FINAL),
    )

    result = classify_spring_roles(source_facts(type_info))

    assert result.types[0].roles == (SemanticRole.UNKNOWN,)
    assert result.types[0].evidence == ()


def test_preserves_multiple_roles_and_warns_for_explicit_conflict() -> None:
    type_info = top_level_type(
        "Mixed",
        annotations=(
            JavaAnnotationInfo("Service", 4),
            JavaAnnotationInfo("Repository", 5),
            JavaAnnotationInfo("Component", 6),
        ),
    )
    imports = (
        exact_import("org.springframework.stereotype.Service"),
        exact_import("org.springframework.stereotype.Repository", line=3),
        exact_import("org.springframework.stereotype.Component", line=4),
    )

    result = classify_spring_roles(
        source_facts(type_info, imports=imports)
    )

    assert result.types[0].roles == (
        SemanticRole.SERVICE,
        SemanticRole.REPOSITORY,
        SemanticRole.COMPONENT,
    )
    assert result.warnings == (
        "Conflicting explicit semantic roles were found for type "
        "com.example.Mixed: Service, Repository.",
    )


def test_keeps_explicit_and_convention_candidates_without_selecting_primary() -> None:
    type_info = top_level_type(
        "OrderController",
        package_name="com.example.repository",
        annotations=(JavaAnnotationInfo("Service", 5),),
    )

    result = classify_spring_roles(
        source_facts(
            type_info,
            imports=(exact_import("org.springframework.stereotype.Service"),),
        )
    )

    assert result.types[0].roles == (
        SemanticRole.CONTROLLER,
        SemanticRole.SERVICE,
        SemanticRole.REPOSITORY,
    )
    assert tuple(item.strength for item in result.types[0].evidence) == (
        EvidenceStrength.EXPLICIT,
        EvidenceStrength.CONVENTION,
        EvidenceStrength.CONVENTION,
    )
    assert result.warnings == ()


def test_reports_partial_and_skipped_coverage_without_copying_warnings() -> None:
    partial_type = top_level_type("Sample")
    partial = source_facts(
        partial_type,
        status=JavaFileAnalysisStatus.PARTIAL,
        warnings=("upstream partial warning",),
    ).files[0]
    skipped = JavaFileFacts(
        source_file=Path("/project/src/main/java/Skipped.java"),
        package_name="com.example",
        imports=(),
        top_level_types=(),
        status=JavaFileAnalysisStatus.SKIPPED,
        warnings=("upstream skipped warning",),
    )

    result = classify_spring_roles(
        JavaSourceFacts(
            files=(skipped, partial),
            warnings=("aggregate upstream warning",),
        )
    )

    assert len(result.types) == 1
    assert result.warnings == (
        "Role classification coverage is incomplete: "
        "1 partial file(s), 1 skipped file(s).",
    )


def test_sorts_types_and_warns_for_duplicate_stable_identity() -> None:
    zulu_file = Path("/project/src/main/java/z/Zulu.java")
    alpha_file = Path("/project/src/main/java/a/Alpha.java")
    duplicate_one = top_level_type(
        "Duplicate",
        source_file=zulu_file,
        line=20,
    )
    duplicate_two = top_level_type(
        "Duplicate",
        source_file=alpha_file,
        line=5,
    )
    alpha = top_level_type("Alpha", source_file=zulu_file)
    files = (
        source_facts(duplicate_one, alpha).files[0],
        source_facts(duplicate_two).files[0],
    )

    result = classify_spring_roles(JavaSourceFacts(files=files))

    assert tuple(item.type_id for item in result.types) == (
        "com.example.Alpha",
        "com.example.Duplicate",
        "com.example.Duplicate",
    )
    assert tuple(
        item.source_file for item in result.types[1:]
    ) == (alpha_file, zulu_file)
    assert result.warnings == (
        "Duplicate semantic type identity was found in JavaSourceFacts: "
        "com.example.Duplicate (2 declarations).",
    )


def test_does_not_read_source_files(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    type_info = top_level_type(
        "OrderService",
        source_file=Path("/path/that/does/not/exist/OrderService.java"),
    )

    def fail_read(*args: object, **kwargs: object) -> str:
        raise AssertionError("role classifier must not read source files")

    monkeypatch.setattr(Path, "read_text", fail_read)

    result = classify_spring_roles(source_facts(type_info))

    assert result.types[0].roles == (SemanticRole.SERVICE,)


def test_returns_empty_result_and_immutable_models() -> None:
    empty_result = classify_spring_roles(JavaSourceFacts(files=()))
    classified_result = classify_spring_roles(
        source_facts(top_level_type("Sample"))
    )

    assert empty_result == RoleAnalysis(types=())
    with pytest.raises(FrozenInstanceError):
        classified_result.types = ()
    with pytest.raises(FrozenInstanceError):
        classified_result.types[0].roles = ()
