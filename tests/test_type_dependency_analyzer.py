from __future__ import annotations

from dataclasses import FrozenInstanceError
from pathlib import Path

import pytest

from onecall_ai.analyzer import (
    JavaFileAnalysisStatus,
    JavaFileFacts,
    JavaSourceFacts,
    JavaSourceInfo,
    TypeDependencyAnalysis,
    TypeDependencyKind,
    TypeReferenceResolution,
    analyze_java_source_facts,
    analyze_packages,
    analyze_type_dependencies,
)


def source_facts(tmp_path: Path, sources: dict[str, str]) -> JavaSourceFacts:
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
    return analyze_java_source_facts(
        java_sources,
        analyze_packages(java_sources),
    )


def test_collects_same_package_extends_and_implements_dependencies(
    tmp_path: Path,
) -> None:
    facts = source_facts(
        tmp_path,
        {
            "com/example/Base.java": """package com.example;
class Base {}
""",
            "com/example/Port.java": """package com.example;
interface Port {}
""",
            "com/example/Sample.java": """package com.example;
class Sample extends Base implements Port {}
""",
        },
    )

    result = analyze_type_dependencies(facts)

    sample_dependencies = tuple(
        item
        for item in result.dependencies
        if item.source_type_id == "com.example.Sample"
    )
    assert tuple(
        (item.kind, item.target_type_id, item.resolution)
        for item in sample_dependencies
    ) == (
        (
            TypeDependencyKind.EXTENDS,
            "com.example.Base",
            TypeReferenceResolution.PROJECT,
        ),
        (
            TypeDependencyKind.IMPLEMENTS,
            "com.example.Port",
            TypeReferenceResolution.PROJECT,
        ),
    )
    assert sample_dependencies[0].evidence[0].declaration_line == 2


def test_exact_import_creates_import_and_hierarchy_project_facts(
    tmp_path: Path,
) -> None:
    facts = source_facts(
        tmp_path,
        {
            "com/example/base/Base.java": """package com.example.base;
public class Base {}
""",
            "com/example/app/Sample.java": """package com.example.app;
import com.example.base.Base;
class Sample extends Base {}
""",
        },
    )

    result = analyze_type_dependencies(facts)

    sample_dependencies = tuple(
        item
        for item in result.dependencies
        if item.source_type_id == "com.example.app.Sample"
    )
    assert tuple(item.kind for item in sample_dependencies) == (
        TypeDependencyKind.IMPORT,
        TypeDependencyKind.EXTENDS,
    )
    assert all(
        item.target_type_id == "com.example.base.Base"
        for item in sample_dependencies
    )
    assert sample_dependencies[0].evidence[0].declaration_line == 2
    assert sample_dependencies[1].evidence[0].reference_name == "Base"


def test_resolves_fully_qualified_project_hierarchy_reference(
    tmp_path: Path,
) -> None:
    facts = source_facts(
        tmp_path,
        {
            "com/example/base/Base.java": """package com.example.base;
class Base {}
""",
            "com/example/app/Sample.java": """package com.example.app;
class Sample extends com.example.base.Base {}
""",
        },
    )

    result = analyze_type_dependencies(facts)

    dependency = next(
        item
        for item in result.dependencies
        if item.source_type_id == "com.example.app.Sample"
    )
    assert dependency.kind is TypeDependencyKind.EXTENDS
    assert dependency.target_type_id == "com.example.base.Base"
    assert dependency.target_name == "com.example.base.Base"


def test_preserves_external_exact_import_and_extends_reference(
    tmp_path: Path,
) -> None:
    facts = source_facts(
        tmp_path,
        {
            "com/example/Sample.java": """package com.example;
import external.framework.Base;
class Sample extends Base {}
"""
        },
    )

    result = analyze_type_dependencies(facts)

    assert tuple(
        (item.kind, item.target_name, item.resolution)
        for item in result.dependencies
    ) == (
        (
            TypeDependencyKind.IMPORT,
            "external.framework.Base",
            TypeReferenceResolution.EXTERNAL,
        ),
        (
            TypeDependencyKind.EXTENDS,
            "external.framework.Base",
            TypeReferenceResolution.EXTERNAL,
        ),
    )
    assert all(item.target_type_id is None for item in result.dependencies)
    assert result.warnings == ()


def test_preserves_external_fully_qualified_implements_reference(
    tmp_path: Path,
) -> None:
    facts = source_facts(
        tmp_path,
        {
            "com/example/Sample.java": """package com.example;
class Sample implements external.framework.Port {}
"""
        },
    )

    dependency = analyze_type_dependencies(facts).dependencies[0]

    assert dependency.kind is TypeDependencyKind.IMPLEMENTS
    assert dependency.resolution is TypeReferenceResolution.EXTERNAL
    assert dependency.target_name == "external.framework.Port"


def test_wildcard_import_and_simple_supertype_remain_unresolved(
    tmp_path: Path,
) -> None:
    facts = source_facts(
        tmp_path,
        {
            "com/example/Sample.java": """package com.example;
import external.framework.*;
class Sample extends Base {}
"""
        },
    )

    result = analyze_type_dependencies(facts)

    assert tuple(
        (item.kind, item.target_name, item.resolution)
        for item in result.dependencies
    ) == (
        (
            TypeDependencyKind.EXTENDS,
            "Base",
            TypeReferenceResolution.UNRESOLVED,
        ),
        (
            TypeDependencyKind.IMPORT,
            "external.framework.*",
            TypeReferenceResolution.UNRESOLVED,
        ),
    )
    assert result.warnings == ()


def test_collects_multiple_interface_extends_in_source_order_provenance(
    tmp_path: Path,
) -> None:
    facts = source_facts(
        tmp_path,
        {
            "com/example/First.java": """package com.example;
interface First {}
""",
            "com/example/Second.java": """package com.example;
interface Second {}
""",
            "com/example/Combined.java": """package com.example;
interface Combined extends First,
    Second {}
""",
        },
    )

    result = analyze_type_dependencies(facts)

    combined = tuple(
        item
        for item in result.dependencies
        if item.source_type_id == "com.example.Combined"
    )
    assert {item.target_type_id for item in combined} == {
        "com.example.First",
        "com.example.Second",
    }
    lines = {
        item.target_type_id: item.evidence[0].declaration_line
        for item in combined
    }
    assert lines == {
        "com.example.First": 2,
        "com.example.Second": 3,
    }


def test_record_implements_and_generic_outer_type_only(
    tmp_path: Path,
) -> None:
    facts = source_facts(
        tmp_path,
        {
            "com/example/Marker.java": """package com.example;
interface Marker<T> {}
""",
            "com/example/Value.java": """package com.example;
record Value(String value) implements Marker<String> {}
""",
        },
    )

    result = analyze_type_dependencies(facts)

    value_dependencies = tuple(
        item
        for item in result.dependencies
        if item.source_type_id == "com.example.Value"
    )
    assert len(value_dependencies) == 1
    assert value_dependencies[0].target_type_id == "com.example.Marker"
    assert all(item.target_name != "String" for item in result.dependencies)


def test_applies_compilation_unit_import_to_each_top_level_type(
    tmp_path: Path,
) -> None:
    facts = source_facts(
        tmp_path,
        {
            "com/example/Multi.java": """package com.example;
import external.shared.Value;
class First {}
class Second {}
"""
        },
    )

    result = analyze_type_dependencies(facts)

    assert tuple(item.source_type_id for item in result.dependencies) == (
        "com.example.First",
        "com.example.Second",
    )
    assert all(
        item.kind is TypeDependencyKind.IMPORT
        for item in result.dependencies
    )


def test_resolves_static_exact_and_wildcard_import_owner(
    tmp_path: Path,
) -> None:
    facts = source_facts(
        tmp_path,
        {
            "com/example/Constants.java": """package com.example;
class Constants {}
""",
            "com/example/Sample.java": """package com.example;
import static com.example.Constants.VALUE;
import static com.example.Constants.*;
class Sample {}
""",
        },
    )

    result = analyze_type_dependencies(facts)

    dependency = next(
        item
        for item in result.dependencies
        if item.source_type_id == "com.example.Sample"
    )
    assert dependency.target_type_id == "com.example.Constants"
    assert dependency.resolution is TypeReferenceResolution.PROJECT
    assert tuple(item.declaration_line for item in dependency.evidence) == (2, 3)
    assert tuple(item.reference_name for item in dependency.evidence) == (
        "com.example.Constants.VALUE",
        "com.example.Constants.*",
    )


def test_external_static_member_import_remains_unresolved(
    tmp_path: Path,
) -> None:
    facts = source_facts(
        tmp_path,
        {
            "com/example/Sample.java": """package com.example;
import static external.Constants.VALUE;
class Sample {}
"""
        },
    )

    dependency = analyze_type_dependencies(facts).dependencies[0]

    assert dependency.target_name == "external.Constants.VALUE"
    assert dependency.resolution is TypeReferenceResolution.UNRESOLVED


def test_merges_duplicate_import_evidence(
    tmp_path: Path,
) -> None:
    facts = source_facts(
        tmp_path,
        {
            "com/example/Sample.java": """package com.example;
import external.Value;
import external.Value;
class Sample {}
"""
        },
    )

    result = analyze_type_dependencies(facts)

    assert len(result.dependencies) == 1
    assert tuple(
        item.declaration_line for item in result.dependencies[0].evidence
    ) == (2, 3)


def test_comments_literals_and_method_body_do_not_create_dependencies(
    tmp_path: Path,
) -> None:
    facts = source_facts(
        tmp_path,
        {
            "com/example/Hidden.java": """package com.example;
class Hidden {}
""",
            "com/example/Sample.java": '''package com.example;
// class Fake extends Hidden {}
class Sample {
    String text = "implements Hidden";
    String block = """
        extends Hidden
        """;
    Hidden method(Hidden value) { return value; }
}
''',
        },
    )

    result = analyze_type_dependencies(facts)

    assert result.dependencies == ()


def test_duplicate_project_target_is_unresolved_and_warns(
    tmp_path: Path,
) -> None:
    facts = source_facts(
        tmp_path,
        {
            "com/shared/First.java": """package com.shared;
class Base {}
""",
            "com/shared/Second.java": """package com.shared;
class Base {}
""",
            "com/example/Sample.java": """package com.example;
import com.shared.Base;
class Sample extends Base {}
""",
        },
    )

    result = analyze_type_dependencies(facts)

    sample_dependencies = tuple(
        item
        for item in result.dependencies
        if item.source_type_id == "com.example.Sample"
    )
    assert len(sample_dependencies) == 2
    assert all(
        item.resolution is TypeReferenceResolution.UNRESOLVED
        for item in sample_dependencies
    )
    assert any("Duplicate project type ID" in item for item in result.warnings)


def test_malformed_known_header_warns_and_keeps_import_dependency(
    tmp_path: Path,
) -> None:
    facts = source_facts(
        tmp_path,
        {
            "com/example/Sample.java": """package com.example;
import external.Value;
class Sample extends Value {}
"""
        },
    )
    facts.files[0].source_file.write_text(
        """package com.example;
import external.Value;
class Sample extends Value;
""",
        encoding="utf-8",
    )

    result = analyze_type_dependencies(facts)

    assert tuple(item.kind for item in result.dependencies) == (
        TypeDependencyKind.IMPORT,
    )
    assert any(
        "Could not locate known top-level declaration" in item
        for item in result.warnings
    )


def test_invalid_utf8_reread_keeps_import_and_marks_coverage(
    tmp_path: Path,
) -> None:
    facts = source_facts(
        tmp_path,
        {
            "com/example/Sample.java": """package com.example;
import external.Value;
class Sample extends Value {}
"""
        },
    )
    facts.files[0].source_file.write_bytes(b"\xff\xfe")

    result = analyze_type_dependencies(facts)

    assert tuple(item.kind for item in result.dependencies) == (
        TypeDependencyKind.IMPORT,
    )
    assert any("reread failure" in item for item in result.warnings)


def test_skipped_and_empty_inputs_return_partial_or_empty_results(
    tmp_path: Path,
) -> None:
    skipped = JavaSourceFacts(
        files=(
            JavaFileFacts(
                source_file=tmp_path / "Missing.java",
                package_name=None,
                imports=(),
                top_level_types=(),
                status=JavaFileAnalysisStatus.SKIPPED,
            ),
        )
    )

    skipped_result = analyze_type_dependencies(skipped)
    empty_result = analyze_type_dependencies(JavaSourceFacts(files=()))

    assert skipped_result.dependencies == ()
    assert "1 skipped file(s)" in skipped_result.warnings[-1]
    assert empty_result == TypeDependencyAnalysis(dependencies=())


def test_result_is_deterministic_and_immutable(tmp_path: Path) -> None:
    facts = source_facts(
        tmp_path,
        {
            "com/example/B.java": """package com.example;
import z.External;
class B {}
""",
            "com/example/A.java": """package com.example;
import a.External;
class A {}
""",
        },
    )
    reversed_facts = JavaSourceFacts(files=tuple(reversed(facts.files)))

    result = analyze_type_dependencies(reversed_facts)

    assert tuple(item.source_type_id for item in result.dependencies) == (
        "com.example.A",
        "com.example.B",
    )
    assert result == analyze_type_dependencies(facts)
    with pytest.raises(FrozenInstanceError):
        result.dependencies[0].target_name = "changed"  # type: ignore[misc]
