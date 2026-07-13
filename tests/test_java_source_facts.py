from __future__ import annotations

from dataclasses import FrozenInstanceError
from pathlib import Path

import pytest

from onecall_ai.analyzer import (
    JavaAnnotationInfo,
    JavaFileAnalysisStatus,
    JavaImportInfo,
    JavaPackageInfo,
    JavaSourceFacts,
    JavaSourceInfo,
    JavaTypeKind,
    JavaTypeModifier,
    PackageAnalysis,
    analyze_java_source_facts,
)


def write_java(tmp_path: Path, relative_path: str, content: str) -> Path:
    source_file = tmp_path / "src/main/java" / relative_path
    source_file.parent.mkdir(parents=True, exist_ok=True)
    source_file.write_text(content, encoding="utf-8")
    return source_file


def inputs(
    tmp_path: Path,
    package_name: str | None,
    *source_files: Path,
) -> tuple[JavaSourceInfo, PackageAnalysis]:
    source_root = tmp_path / "src/main/java"
    return (
        JavaSourceInfo(
            source_roots=(source_root,),
            source_files=source_files,
        ),
        PackageAnalysis(
            packages=(
                JavaPackageInfo(
                    package_name=package_name,
                    source_files=source_files,
                ),
            )
        ),
    )


def test_extracts_all_supported_top_level_type_kinds_and_lines(
    tmp_path: Path,
) -> None:
    source_file = write_java(
        tmp_path,
        "com/example/Types.java",
        """package com.example;

class Zeta {}
interface Alpha {}
enum State { READY }
record Value(String value) {}
@interface Marker {}
""",
    )
    java_sources, packages = inputs(tmp_path, "com.example", source_file)

    result = analyze_java_source_facts(java_sources, packages)

    assert tuple(
        (item.name, item.kind, item.declaration_line)
        for item in result.files[0].top_level_types
    ) == (
        ("Alpha", JavaTypeKind.INTERFACE, 4),
        ("Marker", JavaTypeKind.ANNOTATION, 7),
        ("State", JavaTypeKind.ENUM, 5),
        ("Value", JavaTypeKind.RECORD, 6),
        ("Zeta", JavaTypeKind.CLASS, 3),
    )
    assert all(
        item.package_name == "com.example"
        and item.qualified_name == f"com.example.{item.name}"
        and item.source_file == source_file
        for item in result.files[0].top_level_types
    )
    assert result.files[0].status is JavaFileAnalysisStatus.ANALYZED
    assert result.warnings == ()


def test_preserves_import_annotation_and_declared_modifier_facts(
    tmp_path: Path,
) -> None:
    source_file = write_java(
        tmp_path,
        "com/example/Sample.java",
        """package com.example;
import com.example.Marker;
import static com.example.Constants.VALUE;
import com.external.*;

@Deprecated
@com.example.Marker(value = Sample.class)
public non-sealed strictfp class Sample {}
abstract sealed class AbstractSample {}
final class FinalSample {}
""",
    )
    java_sources, packages = inputs(tmp_path, "com.example", source_file)

    result = analyze_java_source_facts(java_sources, packages)

    file_facts = result.files[0]
    assert file_facts.imports == (
        JavaImportInfo(
            name="com.example.Marker",
            is_static=False,
            is_wildcard=False,
            declaration_line=2,
        ),
        JavaImportInfo(
            name="com.example.Constants.VALUE",
            is_static=True,
            is_wildcard=False,
            declaration_line=3,
        ),
        JavaImportInfo(
            name="com.external",
            is_static=False,
            is_wildcard=True,
            declaration_line=4,
        ),
    )
    types_by_name = {item.name: item for item in file_facts.top_level_types}
    type_info = types_by_name["Sample"]
    assert type_info.modifiers == (
        JavaTypeModifier.PUBLIC,
        JavaTypeModifier.NON_SEALED,
        JavaTypeModifier.STRICTFP,
    )
    assert type_info.annotations == (
        JavaAnnotationInfo(name="Deprecated", declaration_line=6),
        JavaAnnotationInfo(
            name="com.example.Marker",
            declaration_line=7,
        ),
    )
    assert types_by_name["AbstractSample"].modifiers == (
        JavaTypeModifier.ABSTRACT,
        JavaTypeModifier.SEALED,
    )
    assert types_by_name["FinalSample"].modifiers == (
        JavaTypeModifier.FINAL,
    )
    assert file_facts.status is JavaFileAnalysisStatus.ANALYZED


def test_ignores_type_text_and_braces_in_comments_and_literals(
    tmp_path: Path,
) -> None:
    source_file = write_java(
        tmp_path,
        "Actual.java",
        '''// class LineComment {}
/* interface BlockComment {} */
@Marker(values = {Fake.class})
class Actual {
    String text = "enum StringValue {}";
    char value = '}';
    String block = """
        record TextBlock() {}
        @interface TextAnnotation {}
        """;
}
''',
    )
    java_sources, packages = inputs(tmp_path, None, source_file)

    result = analyze_java_source_facts(java_sources, packages)

    assert tuple(
        item.name for item in result.files[0].top_level_types
    ) == ("Actual",)
    assert result.files[0].top_level_types[0].annotations == (
        JavaAnnotationInfo(name="Marker", declaration_line=3),
    )
    assert result.files[0].status is JavaFileAnalysisStatus.ANALYZED


def test_excludes_nested_types_but_keeps_multiple_top_level_types(
    tmp_path: Path,
) -> None:
    source_file = write_java(
        tmp_path,
        "Outer.java",
        """class Outer {
    class Inner {}
    interface NestedPort {}
}
interface Sibling {}
""",
    )
    java_sources, packages = inputs(tmp_path, None, source_file)

    result = analyze_java_source_facts(java_sources, packages)

    assert tuple(
        item.name for item in result.files[0].top_level_types
    ) == ("Outer", "Sibling")


def test_uses_package_analysis_without_reparsing_source_package(
    tmp_path: Path,
) -> None:
    source_file = write_java(
        tmp_path,
        "expected/Sample.java",
        "package source.disagrees; class Sample {}",
    )
    java_sources, packages = inputs(tmp_path, "expected", source_file)

    result = analyze_java_source_facts(java_sources, packages)

    type_info = result.files[0].top_level_types[0]
    assert result.files[0].package_name == "expected"
    assert type_info.package_name == "expected"
    assert type_info.qualified_name == "expected.Sample"


def test_does_not_copy_package_analyzer_warnings(tmp_path: Path) -> None:
    source_file = write_java(tmp_path, "Sample.java", "class Sample {}")
    java_sources, packages = inputs(tmp_path, None, source_file)
    packages = PackageAnalysis(
        packages=packages.packages,
        warnings=("upstream package warning",),
    )

    result = analyze_java_source_facts(java_sources, packages)

    assert result.files[0].status is JavaFileAnalysisStatus.ANALYZED
    assert result.warnings == ()


def test_supports_default_package_and_empty_type_result(tmp_path: Path) -> None:
    default_file = write_java(
        tmp_path,
        "DefaultType.java",
        "\ufeffclass DefaultType {}",
    )
    package_info_file = write_java(
        tmp_path,
        "package-info.java",
        "@Deprecated\npackage source.info;",
    )
    java_sources, packages = inputs(
        tmp_path,
        None,
        default_file,
        package_info_file,
    )

    result = analyze_java_source_facts(java_sources, packages)

    assert result.files[0].top_level_types[0].qualified_name == "DefaultType"
    assert result.files[1].top_level_types == ()
    assert all(
        file_facts.status is JavaFileAnalysisStatus.ANALYZED
        for file_facts in result.files
    )


def test_returns_empty_result_for_empty_inputs() -> None:
    result = analyze_java_source_facts(
        JavaSourceInfo(source_roots=(), source_files=()),
        PackageAnalysis(packages=()),
    )

    assert result == JavaSourceFacts(files=())


def test_public_filename_mismatch_warns_without_making_file_partial(
    tmp_path: Path,
) -> None:
    source_file = write_java(
        tmp_path,
        "Different.java",
        "public class Declared {}\nclass Different {}",
    )
    java_sources, packages = inputs(tmp_path, None, source_file)

    result = analyze_java_source_facts(java_sources, packages)

    assert result.files[0].status is JavaFileAnalysisStatus.ANALYZED
    assert result.files[0].warnings == (
        "Public top-level type name does not match its Java filename: "
        f"Declared in {source_file.as_posix()}.",
    )


@pytest.mark.parametrize(
    "content",
    (
        "class ;\nclass Valid {}",
        "@interface ;\nclass Valid {}",
    ),
)
def test_malformed_declaration_returns_partial_valid_facts(
    tmp_path: Path,
    content: str,
) -> None:
    source_file = write_java(tmp_path, "Valid.java", content)
    java_sources, packages = inputs(tmp_path, None, source_file)

    result = analyze_java_source_facts(java_sources, packages)

    assert tuple(
        item.name for item in result.files[0].top_level_types
    ) == ("Valid",)
    assert result.files[0].status is JavaFileAnalysisStatus.PARTIAL
    assert "Malformed top-level type declaration" in result.files[0].warnings[0]


@pytest.mark.parametrize(
    ("content", "warning_text"),
    (
        ("class Open {", "Unclosed brace"),
        ("}\nclass Later {}", "Unmatched closing brace"),
    ),
)
def test_unbalanced_brace_returns_partial_facts(
    tmp_path: Path,
    content: str,
    warning_text: str,
) -> None:
    source_file = write_java(tmp_path, "Sample.java", content)
    java_sources, packages = inputs(tmp_path, None, source_file)

    result = analyze_java_source_facts(java_sources, packages)

    assert result.files[0].top_level_types
    assert result.files[0].status is JavaFileAnalysisStatus.PARTIAL
    assert warning_text in result.files[0].warnings[0]


def test_malformed_import_and_annotation_arguments_are_partial(
    tmp_path: Path,
) -> None:
    malformed_import = write_java(
        tmp_path,
        "ImportSample.java",
        "import com..broken;\nclass ImportSample {}",
    )
    malformed_annotation = write_java(
        tmp_path,
        "AnnotationSample.java",
        "@Marker(value = Sample.class\nclass AnnotationSample {}",
    )
    java_sources, packages = inputs(
        tmp_path,
        None,
        malformed_annotation,
        malformed_import,
    )

    result = analyze_java_source_facts(java_sources, packages)

    assert all(
        file_facts.status is JavaFileAnalysisStatus.PARTIAL
        for file_facts in result.files
    )
    assert result.files[0].top_level_types == ()
    assert result.files[1].top_level_types[0].name == "ImportSample"
    assert result.files[1].imports == ()


def test_skips_unreadable_file_and_continues(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    unreadable = write_java(tmp_path, "Unreadable.java", "class Unreadable {}")
    readable = write_java(tmp_path, "Visible.java", "class Visible {}")
    java_sources, packages = inputs(tmp_path, None, unreadable, readable)
    original_read_text = Path.read_text

    def read_text(path: Path, *args: object, **kwargs: object) -> str:
        if path == unreadable:
            raise OSError("permission denied")
        return original_read_text(path, *args, **kwargs)

    monkeypatch.setattr(Path, "read_text", read_text)

    result = analyze_java_source_facts(java_sources, packages)

    by_name = {item.source_file.name: item for item in result.files}
    assert by_name["Unreadable.java"].status is JavaFileAnalysisStatus.SKIPPED
    assert by_name["Unreadable.java"].package_name is None
    assert by_name["Visible.java"].top_level_types[0].name == "Visible"


def test_skips_invalid_utf8_file(tmp_path: Path) -> None:
    source_file = tmp_path / "src/main/java/Invalid.java"
    source_file.parent.mkdir(parents=True)
    source_file.write_bytes(b"\xff\xfe")
    java_sources, packages = inputs(tmp_path, None, source_file)

    result = analyze_java_source_facts(java_sources, packages)

    assert result.files[0].status is JavaFileAnalysisStatus.SKIPPED
    assert result.files[0].top_level_types == ()
    assert "Could not read Java source file" in result.warnings[0]


def test_missing_package_mapping_skips_file_without_discovery(
    tmp_path: Path,
) -> None:
    included = write_java(tmp_path, "Included.java", "class Included {}")
    unlisted = write_java(tmp_path, "Unlisted.java", "class Unlisted {}")
    java_sources = JavaSourceInfo(
        source_roots=(tmp_path / "src/main/java",),
        source_files=(included,),
    )

    result = analyze_java_source_facts(
        java_sources,
        PackageAnalysis(packages=()),
    )

    assert len(result.files) == 1
    assert result.files[0].source_file == included
    assert result.files[0].status is JavaFileAnalysisStatus.SKIPPED
    assert "No package analysis result" in result.warnings[0]
    assert unlisted not in tuple(item.source_file for item in result.files)


def test_conflicting_and_extra_package_results_warn_deterministically(
    tmp_path: Path,
) -> None:
    source_file = write_java(tmp_path, "Sample.java", "class Sample {}")
    extra_file = write_java(tmp_path, "Extra.java", "class Extra {}")
    java_sources = JavaSourceInfo(
        source_roots=(tmp_path / "src/main/java",),
        source_files=(source_file,),
    )
    packages = PackageAnalysis(
        packages=(
            JavaPackageInfo("one", (source_file,)),
            JavaPackageInfo("two", (source_file,)),
            JavaPackageInfo("extra", (extra_file,)),
        )
    )

    result = analyze_java_source_facts(java_sources, packages)

    assert result.files[0].status is JavaFileAnalysisStatus.SKIPPED
    assert result.warnings == (
        "Conflicting package analysis results were found for Java source file: "
        f"{source_file.as_posix()}.",
        "Package analysis contains a source file that is not present in "
        f"JavaSourceInfo: {extra_file.as_posix()}.",
    )


def test_sorts_and_deduplicates_source_files(tmp_path: Path) -> None:
    zulu = write_java(tmp_path, "Zulu.java", "class Zulu {}")
    alpha = write_java(tmp_path, "Alpha.java", "class Alpha {}")
    java_sources, packages = inputs(tmp_path, None, zulu, alpha, alpha)

    result = analyze_java_source_facts(java_sources, packages)

    assert tuple(item.source_file for item in result.files) == (alpha, zulu)


def test_source_fact_models_are_immutable(tmp_path: Path) -> None:
    source_file = write_java(tmp_path, "Sample.java", "class Sample {}")
    java_sources, packages = inputs(tmp_path, None, source_file)
    result = analyze_java_source_facts(java_sources, packages)

    assert isinstance(result, JavaSourceFacts)
    with pytest.raises(FrozenInstanceError):
        result.files = ()
    with pytest.raises(FrozenInstanceError):
        result.files[0].status = JavaFileAnalysisStatus.SKIPPED
