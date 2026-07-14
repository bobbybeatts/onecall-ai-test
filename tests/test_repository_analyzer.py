from __future__ import annotations

from dataclasses import FrozenInstanceError
from pathlib import Path

import pytest

from onecall_ai.analyzer import (
    JavaFileAnalysisStatus,
    JavaFileFacts,
    JavaSourceFacts,
    JavaSourceInfo,
    QueryDslEvidenceKind,
    QueryDslStatus,
    RepositoryAnalysis,
    RepositoryCategory,
    RepositoryEvidenceKind,
    RepositoryRelationKind,
    RoleAnalysis,
    analyze_java_source_facts,
    analyze_packages,
    analyze_repositories,
    classify_spring_roles,
)


def analyze_sources(
    tmp_path: Path,
    sources: dict[str, str],
) -> tuple[JavaSourceFacts, RoleAnalysis]:
    source_root = tmp_path / "src/main/java"
    source_files: list[Path] = []
    for relative_path, content in sources.items():
        source_file = source_root / relative_path
        source_file.parent.mkdir(parents=True, exist_ok=True)
        source_file.write_text(content, encoding="utf-8")
        source_files.append(source_file)
    java_sources = JavaSourceInfo(
        source_roots=(source_root,),
        source_files=tuple(reversed(source_files)),
    )
    packages = analyze_packages(java_sources)
    facts = analyze_java_source_facts(java_sources, packages)
    return facts, classify_spring_roles(facts)


@pytest.mark.parametrize(
    ("base_import", "base", "expected_domain", "expected_id"),
    (
        (
            "org.springframework.data.repository.Repository",
            "Repository<Order, Long>",
            "Order",
            "Long",
        ),
        (
            "org.springframework.data.repository.CrudRepository",
            "CrudRepository<Order, Long>",
            "Order",
            "Long",
        ),
        (
            "org.springframework.data.repository.PagingAndSortingRepository",
            "PagingAndSortingRepository<Order, Long>",
            "Order",
            "Long",
        ),
        (
            "org.springframework.data.jpa.repository.JpaRepository",
            "JpaRepository<Order, Long>",
            "Order",
            "Long",
        ),
        (
            "org.springframework.data.jpa.repository.JpaSpecificationExecutor",
            "JpaSpecificationExecutor<Order>",
            "Order",
            None,
        ),
    ),
)
def test_extracts_supported_spring_data_inheritance(
    tmp_path: Path,
    base_import: str,
    base: str,
    expected_domain: str,
    expected_id: str | None,
) -> None:
    facts, roles = analyze_sources(
        tmp_path,
        {
            "com/example/OrderRepository.java": f"""package com.example;
import {base_import};
interface OrderRepository extends {base} {{}}
"""
        },
    )

    result = analyze_repositories(facts, roles)

    assert len(result.repositories) == 1
    repository = result.repositories[0]
    assert repository.type_id == "com.example.OrderRepository"
    assert repository.category is RepositoryCategory.SPRING_DATA
    assert repository.domain_type == expected_domain
    assert repository.id_type == expected_id
    assert any(
        item.kind is RepositoryEvidenceKind.SPRING_DATA_INHERITANCE
        for item in repository.evidence
    )


def test_supports_fully_qualified_inheritance_and_multiple_bases(
    tmp_path: Path,
) -> None:
    facts, roles = analyze_sources(
        tmp_path,
        {
            "com/example/OrderRepository.java": """package com.example;
interface OrderRepository extends
    org.springframework.data.jpa.repository.JpaRepository<Order, Long>,
    org.springframework.data.querydsl.QuerydslPredicateExecutor<Order> {}
"""
        },
    )

    result = analyze_repositories(facts, roles)

    repository = result.repositories[0]
    assert repository.domain_type == "Order"
    assert repository.id_type == "Long"
    assert result.querydsl.status is QueryDslStatus.DETECTED
    assert tuple(item.kind for item in repository.querydsl_evidence) == (
        QueryDslEvidenceKind.PREDICATE_EXECUTOR,
    )


def test_propagates_generic_types_through_project_custom_base(
    tmp_path: Path,
) -> None:
    facts, roles = analyze_sources(
        tmp_path,
        {
            "com/example/BaseRepository.java": """package com.example;
import org.springframework.data.jpa.repository.JpaRepository;
interface BaseRepository<T, ID> extends JpaRepository<T, ID> {}
""",
            "com/example/OrderRepository.java": """package com.example;
interface OrderRepository extends BaseRepository<Order, Long> {}
""",
        },
    )

    result = analyze_repositories(facts, roles)

    order_repository = next(
        item
        for item in result.repositories
        if item.type_id == "com.example.OrderRepository"
    )
    assert order_repository.category is RepositoryCategory.SPRING_DATA
    assert order_repository.domain_type == "Order"
    assert order_repository.id_type == "Long"
    assert any(
        item.kind is RepositoryEvidenceKind.CUSTOM_INHERITANCE
        and item.value == "com.example.BaseRepository"
        for item in order_repository.evidence
    )


def test_selects_priority_value_and_warns_on_generic_conflict(
    tmp_path: Path,
) -> None:
    facts, roles = analyze_sources(
        tmp_path,
        {
            "com/example/OrderRepository.java": """package com.example;
import org.springframework.data.jpa.repository.JpaRepository;
import org.springframework.data.jpa.repository.JpaSpecificationExecutor;
interface OrderRepository extends
    JpaSpecificationExecutor<OtherOrder>,
    JpaRepository<Order, Long> {}
"""
        },
    )

    result = analyze_repositories(facts, roles)

    assert result.repositories[0].domain_type == "Order"
    assert result.repositories[0].id_type == "Long"
    assert any(
        "Conflicting repository domain types" in warning
        for warning in result.warnings
    )


def test_preserves_raw_repository_with_unresolved_types(
    tmp_path: Path,
) -> None:
    facts, roles = analyze_sources(
        tmp_path,
        {
            "com/example/OrderRepository.java": """package com.example;
import org.springframework.data.repository.CrudRepository;
interface OrderRepository extends CrudRepository {}
"""
        },
    )

    result = analyze_repositories(facts, roles)

    assert result.repositories[0].domain_type is None
    assert result.repositories[0].id_type is None
    assert any("domain type" in warning for warning in result.warnings)
    assert any("ID type" in warning for warning in result.warnings)


def test_does_not_accept_wildcard_or_same_simple_name_import(
    tmp_path: Path,
) -> None:
    facts, roles = analyze_sources(
        tmp_path,
        {
            "com/example/OrderStore.java": """package com.example;
import org.springframework.data.jpa.repository.*;
import com.example.fake.JpaRepository;
interface OrderStore extends JpaRepository<Order, Long> {}
"""
        },
    )

    result = analyze_repositories(facts, roles)

    assert result.repositories == ()
    assert any(
        "Could not resolve supported type JpaRepository" in warning
        for warning in result.warnings
    )


def test_repository_annotation_is_evidence_but_not_a_structural_category(
    tmp_path: Path,
) -> None:
    facts, roles = analyze_sources(
        tmp_path,
        {
            "com/example/OrderStore.java": """package com.example;
import org.springframework.stereotype.Repository;
@Repository
class OrderStore {}
"""
        },
    )

    result = analyze_repositories(facts, roles)

    assert result.repositories[0].category is RepositoryCategory.UNKNOWN
    assert any(
        item.kind is RepositoryEvidenceKind.REPOSITORY_ANNOTATION
        for item in result.repositories[0].evidence
    )
    assert result.repositories[0].role_evidence


def test_role_analysis_is_not_required_for_clear_inheritance(
    tmp_path: Path,
) -> None:
    facts, _ = analyze_sources(
        tmp_path,
        {
            "com/example/DataPort.java": """package com.example;
import org.springframework.data.repository.CrudRepository;
interface DataPort extends CrudRepository<Order, Long> {}
"""
        },
    )

    result = analyze_repositories(facts, RoleAnalysis(types=()))

    assert result.repositories[0].type_id == "com.example.DataPort"
    assert result.repositories[0].category is RepositoryCategory.SPRING_DATA
    assert result.repositories[0].role_evidence == ()


def test_classifies_custom_interface_and_connects_implementation(
    tmp_path: Path,
) -> None:
    facts, roles = analyze_sources(
        tmp_path,
        {
            "com/example/OrderRepositoryCustom.java": """package com.example;
interface OrderRepositoryCustom {}
""",
            "com/example/OrderRepositoryCustomImpl.java": """package com.example;
class OrderRepositoryCustomImpl implements OrderRepositoryCustom {}
""",
        },
    )

    result = analyze_repositories(facts, roles)

    categories = {item.type_id: item.category for item in result.repositories}
    assert categories == {
        "com.example.OrderRepositoryCustom": (
            RepositoryCategory.CUSTOM_INTERFACE
        ),
        "com.example.OrderRepositoryCustomImpl": (
            RepositoryCategory.IMPLEMENTATION
        ),
    }
    assert len(result.relations) == 1
    relation = result.relations[0]
    assert relation.relation_id == (
        "com.example.OrderRepositoryCustom -> "
        "com.example.OrderRepositoryCustomImpl"
    )
    assert relation.kinds == (
        RepositoryRelationKind.DIRECT_IMPLEMENTATION,
        RepositoryRelationKind.NAMING_CONVENTION,
    )
    assert relation.source_file.name == "OrderRepositoryCustomImpl.java"
    assert relation.declaration_line == 2


def test_detects_querydsl_repository_support(
    tmp_path: Path,
) -> None:
    facts, roles = analyze_sources(
        tmp_path,
        {
            "com/example/OrderQueryRepository.java": """package com.example;
import org.springframework.data.jpa.repository.support.QuerydslRepositorySupport;
class OrderQueryRepository extends QuerydslRepositorySupport {}
"""
        },
    )

    result = analyze_repositories(facts, roles)

    assert result.repositories[0].category is RepositoryCategory.IMPLEMENTATION
    assert tuple(item.kind for item in result.querydsl.evidence) == (
        QueryDslEvidenceKind.REPOSITORY_SUPPORT,
    )


def test_collects_q_type_and_jpa_query_factory_import_and_usage(
    tmp_path: Path,
) -> None:
    facts, roles = analyze_sources(
        tmp_path,
        {
            "com/example/OrderQueryRepository.java": """package com.example;
import com.example.domain.QOrder;
import com.querydsl.jpa.impl.JPAQueryFactory;
interface OrderQueryRepository {
    QOrder order();
    JPAQueryFactory factory();
}
"""
        },
    )

    result = analyze_repositories(facts, roles)

    kinds = {item.kind for item in result.querydsl.evidence}
    assert kinds == {
        QueryDslEvidenceKind.Q_TYPE_IMPORT,
        QueryDslEvidenceKind.Q_TYPE_USAGE,
        QueryDslEvidenceKind.JPA_QUERY_FACTORY_IMPORT,
        QueryDslEvidenceKind.JPA_QUERY_FACTORY_USAGE,
    }
    assert result.repositories[0].querydsl_evidence == result.querydsl.evidence


def test_querydsl_evidence_is_preserved_without_creating_repository(
    tmp_path: Path,
) -> None:
    facts, roles = analyze_sources(
        tmp_path,
        {
            "com/example/QueryConfiguration.java": """package com.example;
import com.querydsl.jpa.impl.JPAQueryFactory;
class QueryConfiguration {
    JPAQueryFactory factory;
}
"""
        },
    )

    result = analyze_repositories(facts, roles)

    assert result.repositories == ()
    assert result.querydsl.status is QueryDslStatus.DETECTED
    assert result.querydsl.evidence


def test_detects_fully_qualified_jpa_query_factory_usage(
    tmp_path: Path,
) -> None:
    facts, roles = analyze_sources(
        tmp_path,
        {
            "com/example/QueryConfiguration.java": """package com.example;
class QueryConfiguration {
    com.querydsl.jpa.impl.JPAQueryFactory factory;
}
"""
        },
    )

    result = analyze_repositories(facts, roles)

    assert result.repositories == ()
    assert tuple(item.kind for item in result.querydsl.evidence) == (
        QueryDslEvidenceKind.JPA_QUERY_FACTORY_USAGE,
    )


def test_ignores_querydsl_markers_in_comments_strings_and_text_blocks(
    tmp_path: Path,
) -> None:
    facts, roles = analyze_sources(
        tmp_path,
        {
            "com/example/Sample.java": '''package com.example;
class Sample {
    // QOrder JPAQueryFactory
    String first = "QCustomer";
    String second = """
        QProduct JPAQueryFactory
        """;
}
'''
        },
    )

    result = analyze_repositories(facts, roles)

    assert result.repositories == ()
    assert result.querydsl.status is QueryDslStatus.NOT_DETECTED
    assert result.querydsl.evidence == ()


def test_generated_q_type_name_is_not_repository_or_usage_evidence(
    tmp_path: Path,
) -> None:
    facts, roles = analyze_sources(
        tmp_path,
        {
            "com/example/QOrder.java": """package com.example;
class QOrder {
    QOrder self;
}
"""
        },
    )

    result = analyze_repositories(facts, roles)

    assert result.repositories == ()
    assert result.querydsl.status is QueryDslStatus.NOT_DETECTED


def test_custom_repository_annotation_simple_name_is_not_spring_evidence(
    tmp_path: Path,
) -> None:
    facts, roles = analyze_sources(
        tmp_path,
        {
            "com/example/OrderStore.java": """package com.example;
import com.example.annotations.Repository;
@Repository
class OrderStore {}
"""
        },
    )

    result = analyze_repositories(facts, roles)

    assert result.repositories == ()
    assert any(
        "Could not resolve Repository annotation" in warning
        for warning in result.warnings
    )


def test_malformed_known_declaration_warns_without_aborting(
    tmp_path: Path,
) -> None:
    facts, roles = analyze_sources(
        tmp_path,
        {
            "com/example/OrderRepository.java": """package com.example;
import org.springframework.data.jpa.repository.JpaRepository;
interface OrderRepository extends JpaRepository<Order, Long> {}
"""
        },
    )
    source_file = facts.files[0].source_file
    source_file.write_text(
        """package com.example;
import org.springframework.data.jpa.repository.JpaRepository;
interface OrderRepository extends JpaRepository<Order, Long;
""",
        encoding="utf-8",
    )

    result = analyze_repositories(facts, roles)

    assert result.repositories == ()
    assert any(
        "Could not locate known top-level declaration" in warning
        for warning in result.warnings
    )


def test_preserves_duplicate_stable_type_ids_with_provenance(
    tmp_path: Path,
) -> None:
    facts, roles = analyze_sources(
        tmp_path,
        {
            "com/example/First.java": """package com.example;
interface SharedRepository {}
""",
            "com/example/Second.java": """package com.example;
interface SharedRepository {}
""",
        },
    )

    result = analyze_repositories(facts, roles)

    assert len(result.repositories) == 2
    assert len({item.source_file for item in result.repositories}) == 2
    assert any(
        "Duplicate repository stable type ID" in warning
        for warning in result.warnings
    )


def test_reports_cycle_and_keeps_repository_like_partial_result(
    tmp_path: Path,
) -> None:
    facts, roles = analyze_sources(
        tmp_path,
        {
            "com/example/FirstRepository.java": """package com.example;
interface FirstRepository extends SecondRepository {}
""",
            "com/example/SecondRepository.java": """package com.example;
interface SecondRepository extends FirstRepository {}
""",
        },
    )

    result = analyze_repositories(facts, roles)

    assert len(result.repositories) == 2
    assert all(
        item.category is RepositoryCategory.CUSTOM_INTERFACE
        for item in result.repositories
    )
    assert any("Cyclic" in warning for warning in result.warnings)


def test_unreadable_reread_returns_partial_result_and_unknown_querydsl(
    tmp_path: Path,
) -> None:
    facts, roles = analyze_sources(
        tmp_path,
        {
            "com/example/OrderRepository.java": """package com.example;
interface OrderRepository {}
""",
            "com/example/HealthyRepository.java": """package com.example;
interface HealthyRepository {}
""",
        },
    )
    unreadable = next(
        item.source_file
        for item in facts.files
        if item.source_file.name == "OrderRepository.java"
    )
    unreadable.write_bytes(b"\xff\xfe")

    result = analyze_repositories(facts, roles)

    assert tuple(item.type_id for item in result.repositories) == (
        "com.example.HealthyRepository",
    )
    assert result.querydsl.status is QueryDslStatus.UNKNOWN
    assert any("reread failure" in warning for warning in result.warnings)


def test_skipped_file_is_not_reread_and_marks_coverage_unknown(
    tmp_path: Path,
) -> None:
    source_file = tmp_path / "Missing.java"
    facts = JavaSourceFacts(
        files=(
            JavaFileFacts(
                source_file=source_file,
                package_name=None,
                imports=(),
                top_level_types=(),
                status=JavaFileAnalysisStatus.SKIPPED,
            ),
        )
    )

    result = analyze_repositories(facts, RoleAnalysis(types=()))

    assert result.repositories == ()
    assert result.querydsl.status is QueryDslStatus.UNKNOWN
    assert "1 skipped file(s)" in result.warnings[-1]


def test_result_models_are_immutable_and_order_is_deterministic(
    tmp_path: Path,
) -> None:
    facts, roles = analyze_sources(
        tmp_path,
        {
            "com/example/ZRepository.java": """package com.example;
interface ZRepository {}
""",
            "com/example/ARepository.java": """package com.example;
interface ARepository {}
""",
        },
    )

    result = analyze_repositories(
        JavaSourceFacts(files=tuple(reversed(facts.files))),
        RoleAnalysis(types=tuple(reversed(roles.types))),
    )

    assert isinstance(result, RepositoryAnalysis)
    assert tuple(item.type_id for item in result.repositories) == (
        "com.example.ARepository",
        "com.example.ZRepository",
    )
    with pytest.raises(FrozenInstanceError):
        result.repositories[0].domain_type = "Changed"  # type: ignore[misc]
