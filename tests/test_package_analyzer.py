from __future__ import annotations

from dataclasses import FrozenInstanceError
from pathlib import Path

import pytest

from onecall_ai.analyzer import (
    JavaPackageInfo,
    JavaSourceInfo,
    PackageAnalysis,
    analyze_packages,
)


def java_sources(source_root: Path, *source_files: Path) -> JavaSourceInfo:
    return JavaSourceInfo(
        source_roots=(source_root,),
        source_files=source_files,
    )


def write_java(source_root: Path, relative_path: str, content: str) -> Path:
    source_file = source_root / relative_path
    source_file.parent.mkdir(parents=True, exist_ok=True)
    source_file.write_text(content, encoding="utf-8")
    return source_file


def test_groups_named_package_files_and_sorts_results(tmp_path: Path) -> None:
    source_root = tmp_path / "src/main/java"
    zulu = write_java(
        source_root,
        "com/example/Zulu.java",
        "package com.example; class Zulu {}",
    )
    alpha = write_java(
        source_root,
        "com/example/Alpha.java",
        "package com.example; class Alpha {}",
    )
    other = write_java(
        source_root,
        "org/sample/Other.java",
        "package org.sample; class Other {}",
    )
    default = write_java(source_root, "Default.java", "class Default {}")

    result = analyze_packages(
        java_sources(source_root, other, zulu, default, alpha, alpha)
    )

    assert result.packages == (
        JavaPackageInfo(package_name=None, source_files=(default,)),
        JavaPackageInfo(
            package_name="com.example",
            source_files=(alpha, zulu),
        ),
        JavaPackageInfo(package_name="org.sample", source_files=(other,)),
    )
    assert result.warnings == ()


def test_accepts_utf8_bom_and_whitespace_around_dots(tmp_path: Path) -> None:
    source_root = tmp_path / "src/main/java"
    source_file = source_root / "com/example/Sample.java"
    source_file.parent.mkdir(parents=True)
    source_file.write_text(
        "\ufeff/* leading package comment */\n"
        "package com . example ; class Sample {}",
        encoding="utf-8",
    )

    result = analyze_packages(java_sources(source_root, source_file))

    assert result.packages == (
        JavaPackageInfo(
            package_name="com.example",
            source_files=(source_file,),
        ),
    )
    assert result.warnings == ()


def test_returns_empty_result_for_empty_java_source_info() -> None:
    result = analyze_packages(JavaSourceInfo(source_roots=(), source_files=()))

    assert result == PackageAnalysis(packages=())


def test_ignores_package_text_in_comments_and_literals(tmp_path: Path) -> None:
    source_root = tmp_path / "src/main/java"
    source_file = write_java(
        source_root,
        "Sample.java",
        '''
// package comment.line;
/* package comment.block; */
class Sample {
    String value = "package string.value;";
    char marker = 'p';
    String block = """
        package text.block;
        """;
}
''',
    )

    result = analyze_packages(java_sources(source_root, source_file))

    assert result.packages == (
        JavaPackageInfo(package_name=None, source_files=(source_file,)),
    )
    assert result.warnings == ()


@pytest.mark.parametrize(
    "content",
    (
        "package com..example; class Sample {}",
        "package com.example class Sample {}",
        "package class.example; class Sample {}",
    ),
)
def test_warns_and_uses_default_for_malformed_declaration(
    tmp_path: Path,
    content: str,
) -> None:
    source_root = tmp_path / "src/main/java"
    source_file = write_java(source_root, "nested/Sample.java", content)

    result = analyze_packages(java_sources(source_root, source_file))

    assert result.packages == (
        JavaPackageInfo(package_name=None, source_files=(source_file,)),
    )
    assert result.warnings == (
        f"Malformed package declaration in Java source file: "
        f"{source_file.as_posix()}.",
    )


def test_warns_and_uses_default_for_misplaced_declaration(
    tmp_path: Path,
) -> None:
    source_root = tmp_path / "src/main/java"
    source_file = write_java(
        source_root,
        "Sample.java",
        "class Before {} package com.example;",
    )

    result = analyze_packages(java_sources(source_root, source_file))

    assert result.packages[0].package_name is None
    assert result.warnings == (
        "Package declaration is not the first Java declaration: "
        f"{source_file.as_posix()}.",
    )


def test_uses_first_package_and_warns_for_duplicate_declaration(
    tmp_path: Path,
) -> None:
    source_root = tmp_path / "src/main/java"
    source_file = write_java(
        source_root,
        "com/example/Sample.java",
        "package com.example; package org.other; class Sample {}",
    )

    result = analyze_packages(java_sources(source_root, source_file))

    assert result.packages[0].package_name == "com.example"
    assert result.warnings == (
        "Multiple package declarations were found; using 'com.example': "
        f"{source_file.as_posix()}.",
    )


def test_warns_for_nested_default_package_file(tmp_path: Path) -> None:
    source_root = tmp_path / "src/main/java"
    source_file = write_java(source_root, "nested/Sample.java", "class Sample {}")

    result = analyze_packages(java_sources(source_root, source_file))

    assert result.packages[0].package_name is None
    assert result.warnings == (
        "Default-package source file is not directly under its source root: "
        "nested/Sample.java.",
    )


def test_warns_for_path_mismatch_but_keeps_declared_package(
    tmp_path: Path,
) -> None:
    source_root = tmp_path / "src/main/java"
    source_file = write_java(
        source_root,
        "wrong/path/Sample.java",
        "package com.example; class Sample {}",
    )

    result = analyze_packages(java_sources(source_root, source_file))

    assert result.packages[0].package_name == "com.example"
    assert result.warnings == (
        "Package path does not match declaration 'com.example': "
        "wrong/path/Sample.java.",
    )


def test_warns_but_analyzes_file_outside_known_source_roots(
    tmp_path: Path,
) -> None:
    source_root = tmp_path / "src/main/java"
    source_root.mkdir(parents=True)
    source_file = write_java(
        tmp_path,
        "external/Sample.java",
        "package external; class Sample {}",
    )

    result = analyze_packages(java_sources(source_root, source_file))

    assert result.packages[0].package_name == "external"
    assert result.warnings == (
        "Java source file is outside known source roots: "
        f"{source_file.as_posix()}.",
    )


def test_skips_unreadable_file_and_continues(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    source_root = tmp_path / "src/main/java"
    unreadable = write_java(
        source_root,
        "blocked/Blocked.java",
        "package blocked; class Blocked {}",
    )
    readable = write_java(
        source_root,
        "visible/Visible.java",
        "package visible; class Visible {}",
    )
    original_read_text = Path.read_text

    def read_text(path: Path, *args: object, **kwargs: object) -> str:
        if path == unreadable:
            raise OSError("permission denied")
        return original_read_text(path, *args, **kwargs)

    monkeypatch.setattr(Path, "read_text", read_text)

    result = analyze_packages(java_sources(source_root, unreadable, readable))

    assert result.packages == (
        JavaPackageInfo(package_name="visible", source_files=(readable,)),
    )
    assert result.warnings == (
        f"Could not read Java source file: {unreadable.as_posix()}.",
    )


def test_skips_file_with_invalid_utf8(tmp_path: Path) -> None:
    source_root = tmp_path / "src/main/java"
    source_file = source_root / "Invalid.java"
    source_file.parent.mkdir(parents=True)
    source_file.write_bytes(b"\xff\xfe")

    result = analyze_packages(java_sources(source_root, source_file))

    assert result.packages == ()
    assert result.warnings == (
        f"Could not read Java source file: {source_file.as_posix()}.",
    )


def test_does_not_discover_unlisted_java_files(tmp_path: Path) -> None:
    source_root = tmp_path / "src/main/java"
    included = write_java(
        source_root,
        "included/Included.java",
        "package included; class Included {}",
    )
    write_java(
        source_root,
        "ignored/Ignored.java",
        "package ignored; class Ignored {}",
    )

    result = analyze_packages(java_sources(source_root, included))

    assert tuple(info.package_name for info in result.packages) == ("included",)


def test_package_models_are_immutable() -> None:
    package = JavaPackageInfo(
        package_name="com.example",
        source_files=(Path("/src/com/example/Sample.java"),),
    )
    analysis = PackageAnalysis(packages=(package,))

    with pytest.raises(FrozenInstanceError):
        package.package_name = "changed"
    with pytest.raises(FrozenInstanceError):
        analysis.packages = ()
