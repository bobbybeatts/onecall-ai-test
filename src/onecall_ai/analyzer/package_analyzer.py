from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from onecall_ai.analyzer.models import (
    JavaPackageInfo,
    JavaSourceInfo,
    PackageAnalysis,
)

_IDENTIFIER = r"[A-Za-z_$][A-Za-z0-9_$]*"
_PACKAGE_NAME = rf"{_IDENTIFIER}(?:\s*\.\s*{_IDENTIFIER})*"
_PACKAGE_DECLARATION = re.compile(
    rf"\Apackage\s+(?P<package_name>{_PACKAGE_NAME})\s*;"
)
_PACKAGE_KEYWORD = re.compile(r"\bpackage\b")
_JAVA_RESERVED_WORDS = frozenset(
    {
        "_",
        "abstract",
        "assert",
        "boolean",
        "break",
        "byte",
        "case",
        "catch",
        "char",
        "class",
        "const",
        "continue",
        "default",
        "do",
        "double",
        "else",
        "enum",
        "extends",
        "false",
        "final",
        "finally",
        "float",
        "for",
        "goto",
        "if",
        "implements",
        "import",
        "instanceof",
        "int",
        "interface",
        "long",
        "native",
        "new",
        "null",
        "package",
        "private",
        "protected",
        "public",
        "return",
        "short",
        "static",
        "strictfp",
        "super",
        "switch",
        "synchronized",
        "this",
        "throw",
        "throws",
        "transient",
        "true",
        "try",
        "void",
        "volatile",
        "while",
    }
)


@dataclass(frozen=True)
class _ParsedPackage:
    package_name: str | None
    declaration_invalid: bool = False
    warnings: tuple[str, ...] = ()


def analyze_packages(java_sources: JavaSourceInfo) -> PackageAnalysis:
    grouped_files: dict[str | None, list[Path]] = {}
    warnings: list[str] = []
    source_roots = tuple(
        sorted(set(java_sources.source_roots), key=_path_sort_key)
    )

    for source_file in sorted(set(java_sources.source_files), key=_path_sort_key):
        try:
            content = source_file.read_text(encoding="utf-8-sig")
        except (OSError, UnicodeError):
            warnings.append(
                f"Could not read Java source file: {source_file.as_posix()}."
            )
            continue

        parsed = _parse_package(content, source_file)
        warnings.extend(parsed.warnings)
        grouped_files.setdefault(parsed.package_name, []).append(source_file)

        if not parsed.declaration_invalid:
            _check_package_path(
                source_file,
                parsed.package_name,
                source_roots,
                warnings,
            )

    packages = tuple(
        JavaPackageInfo(
            package_name=package_name,
            source_files=tuple(sorted(source_files, key=_path_sort_key)),
        )
        for package_name, source_files in sorted(
            grouped_files.items(),
            key=lambda item: (item[0] is not None, item[0] or ""),
        )
    )
    return PackageAnalysis(packages=packages, warnings=tuple(warnings))


def _parse_package(content: str, source_file: Path) -> _ParsedPackage:
    masked_content = _mask_comments_and_literals(content)
    meaningful_content = masked_content.lstrip()
    declaration = _PACKAGE_DECLARATION.match(meaningful_content)

    if declaration is None:
        package_keyword = _PACKAGE_KEYWORD.search(meaningful_content)
        if package_keyword is None:
            return _ParsedPackage(package_name=None)

        if package_keyword.start() == 0:
            message = "Malformed package declaration in Java source file"
        else:
            message = "Package declaration is not the first Java declaration"
        return _ParsedPackage(
            package_name=None,
            declaration_invalid=True,
            warnings=(f"{message}: {source_file.as_posix()}.",),
        )

    package_name = re.sub(r"\s", "", declaration.group("package_name"))
    if any(
        segment in _JAVA_RESERVED_WORDS for segment in package_name.split(".")
    ):
        return _ParsedPackage(
            package_name=None,
            declaration_invalid=True,
            warnings=(
                "Malformed package declaration in Java source file: "
                f"{source_file.as_posix()}.",
            ),
        )

    remaining_content = meaningful_content[declaration.end() :]
    if _PACKAGE_KEYWORD.search(remaining_content) is None:
        return _ParsedPackage(package_name=package_name)

    return _ParsedPackage(
        package_name=package_name,
        warnings=(
            "Multiple package declarations were found; using "
            f"'{package_name}': {source_file.as_posix()}.",
        ),
    )


def _check_package_path(
    source_file: Path,
    package_name: str | None,
    source_roots: tuple[Path, ...],
    warnings: list[str],
) -> None:
    source_root = _most_specific_source_root(source_file, source_roots)
    if source_root is None:
        warnings.append(
            "Java source file is outside known source roots: "
            f"{source_file.as_posix()}."
        )
        return

    relative_file = source_file.relative_to(source_root)
    directory_parts = relative_file.parent.parts
    display_path = relative_file.as_posix()

    if package_name is None:
        if directory_parts:
            warnings.append(
                "Default-package source file is not directly under its source "
                f"root: {display_path}."
            )
        return

    if directory_parts != tuple(package_name.split(".")):
        warnings.append(
            f"Package path does not match declaration '{package_name}': "
            f"{display_path}."
        )


def _most_specific_source_root(
    source_file: Path,
    source_roots: tuple[Path, ...],
) -> Path | None:
    matching_roots: list[Path] = []
    for source_root in source_roots:
        try:
            source_file.relative_to(source_root)
        except ValueError:
            continue
        matching_roots.append(source_root)

    if not matching_roots:
        return None
    return max(matching_roots, key=lambda path: len(path.parts))


def _mask_comments_and_literals(content: str) -> str:
    masked = list(content)
    index = 0
    length = len(content)

    while index < length:
        if content.startswith("//", index):
            index = _mask_until_line_end(content, masked, index)
        elif content.startswith("/*", index):
            index = _mask_delimited(content, masked, index, "*/")
        elif content.startswith('"""', index):
            index = _mask_delimited(content, masked, index, '"""')
        elif content[index] == '"':
            index = _mask_quoted(content, masked, index, '"')
        elif content[index] == "'":
            index = _mask_quoted(content, masked, index, "'")
        else:
            index += 1

    return "".join(masked)


def _mask_until_line_end(
    content: str,
    masked: list[str],
    start: int,
) -> int:
    index = start
    while index < len(content) and content[index] not in "\r\n":
        masked[index] = " "
        index += 1
    return index


def _mask_delimited(
    content: str,
    masked: list[str],
    start: int,
    delimiter: str,
) -> int:
    opening_length = 2 if delimiter == "*/" else len(delimiter)
    index = start
    end = content.find(delimiter, start + opening_length)
    stop = len(content) if end == -1 else end + len(delimiter)
    while index < stop:
        if content[index] not in "\r\n":
            masked[index] = " "
        index += 1
    return index


def _mask_quoted(
    content: str,
    masked: list[str],
    start: int,
    quote: str,
) -> int:
    index = start
    escaped = False
    while index < len(content):
        character = content[index]
        if character not in "\r\n":
            masked[index] = " "
        index += 1

        if escaped:
            escaped = False
        elif character == "\\":
            escaped = True
        elif character == quote and index > start + 1:
            break
    return index


def _path_sort_key(path: Path) -> str:
    return path.as_posix()
