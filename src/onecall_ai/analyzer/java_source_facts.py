from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from onecall_ai.analyzer.models import (
    JavaAnnotationInfo,
    JavaFileAnalysisStatus,
    JavaFileFacts,
    JavaImportInfo,
    JavaSourceFacts,
    JavaSourceInfo,
    JavaTopLevelTypeInfo,
    JavaTypeKind,
    JavaTypeModifier,
    PackageAnalysis,
)

_TOKEN_PATTERN = re.compile(
    r"non\s*-\s*sealed|[A-Za-z_$][A-Za-z0-9_$]*|[{}();,@.*]"
)
_IDENTIFIER_PATTERN = re.compile(r"[A-Za-z_$][A-Za-z0-9_$]*\Z")
_TYPE_KINDS = {
    "class": JavaTypeKind.CLASS,
    "interface": JavaTypeKind.INTERFACE,
    "enum": JavaTypeKind.ENUM,
    "record": JavaTypeKind.RECORD,
}
_MODIFIERS = {
    modifier.value: modifier
    for modifier in (
        JavaTypeModifier.PUBLIC,
        JavaTypeModifier.ABSTRACT,
        JavaTypeModifier.FINAL,
        JavaTypeModifier.SEALED,
        JavaTypeModifier.NON_SEALED,
        JavaTypeModifier.STRICTFP,
    )
}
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
class _Token:
    value: str
    start: int


@dataclass(frozen=True)
class _Issue:
    position: int
    message: str
    makes_partial: bool = True


@dataclass(frozen=True)
class _ParsedFile:
    imports: tuple[JavaImportInfo, ...]
    top_level_types: tuple[JavaTopLevelTypeInfo, ...]
    issues: tuple[_Issue, ...]


def analyze_java_source_facts(
    java_sources: JavaSourceInfo,
    packages: PackageAnalysis,
) -> JavaSourceFacts:
    source_files = tuple(
        sorted(set(java_sources.source_files), key=_path_sort_key)
    )
    source_file_set = set(source_files)
    package_mapping = _build_package_mapping(packages)
    files: list[JavaFileFacts] = []
    warnings: list[str] = []

    for source_file in source_files:
        package_names = package_mapping.get(source_file, set())
        if not package_names:
            warning = (
                "No package analysis result was found for Java source file: "
                f"{source_file.as_posix()}."
            )
            file_facts = _skipped_file(source_file, None, warning)
        elif len(package_names) > 1:
            warning = (
                "Conflicting package analysis results were found for Java "
                f"source file: {source_file.as_posix()}."
            )
            file_facts = _skipped_file(source_file, None, warning)
        else:
            package_name = next(iter(package_names))
            file_facts = _analyze_file(source_file, package_name)

        files.append(file_facts)
        warnings.extend(file_facts.warnings)

    extra_package_files = sorted(
        set(package_mapping) - source_file_set,
        key=_path_sort_key,
    )
    for source_file in extra_package_files:
        warnings.append(
            "Package analysis contains a source file that is not present in "
            f"JavaSourceInfo: {source_file.as_posix()}."
        )

    return JavaSourceFacts(files=tuple(files), warnings=tuple(warnings))


def _build_package_mapping(
    packages: PackageAnalysis,
) -> dict[Path, set[str | None]]:
    mapping: dict[Path, set[str | None]] = {}
    for package in packages.packages:
        for source_file in package.source_files:
            mapping.setdefault(source_file, set()).add(package.package_name)
    return mapping


def _skipped_file(
    source_file: Path,
    package_name: str | None,
    warning: str,
) -> JavaFileFacts:
    return JavaFileFacts(
        source_file=source_file,
        package_name=package_name,
        imports=(),
        top_level_types=(),
        status=JavaFileAnalysisStatus.SKIPPED,
        warnings=(warning,),
    )


def _analyze_file(
    source_file: Path,
    package_name: str | None,
) -> JavaFileFacts:
    try:
        content = source_file.read_text(encoding="utf-8-sig")
    except (OSError, UnicodeError):
        return _skipped_file(
            source_file,
            package_name,
            f"Could not read Java source file for source facts: "
            f"{source_file.as_posix()}.",
        )

    parsed = _parse_file(content, source_file, package_name)
    ordered_issues = tuple(
        sorted(parsed.issues, key=lambda issue: (issue.position, issue.message))
    )
    status = (
        JavaFileAnalysisStatus.PARTIAL
        if any(issue.makes_partial for issue in ordered_issues)
        else JavaFileAnalysisStatus.ANALYZED
    )
    return JavaFileFacts(
        source_file=source_file,
        package_name=package_name,
        imports=parsed.imports,
        top_level_types=parsed.top_level_types,
        status=status,
        warnings=tuple(issue.message for issue in ordered_issues),
    )


def _parse_file(
    content: str,
    source_file: Path,
    package_name: str | None,
) -> _ParsedFile:
    masked_content, masking_issues = _mask_comments_and_literals(
        content,
        source_file,
    )
    tokens = _tokenize(masked_content)
    imports: list[JavaImportInfo] = []
    top_level_types: list[JavaTopLevelTypeInfo] = []
    issues = list(masking_issues)
    pending_modifiers: list[JavaTypeModifier] = []
    pending_annotations: list[JavaAnnotationInfo] = []
    brace_stack: list[int] = []
    index = 0

    while index < len(tokens):
        token = tokens[index]

        if token.value == "{":
            brace_stack.append(token.start)
            pending_modifiers.clear()
            pending_annotations.clear()
            index += 1
            continue

        if token.value == "}":
            if brace_stack:
                brace_stack.pop()
            else:
                issues.append(
                    _Issue(
                        token.start,
                        "Unmatched closing brace in Java source file: "
                        f"{source_file.as_posix()}:{_line_number(content, token.start)}.",
                    )
                )
            index += 1
            continue

        if brace_stack:
            index += 1
            continue

        if token.value == "package":
            index = _skip_package_statement(tokens, index)
            pending_modifiers.clear()
            pending_annotations.clear()
            continue

        if token.value == "import":
            import_info, index, issue = _parse_import(
                tokens,
                index,
                source_file,
                content,
            )
            if import_info is not None:
                imports.append(import_info)
            if issue is not None:
                issues.append(issue)
            pending_modifiers.clear()
            pending_annotations.clear()
            continue

        if token.value == "@":
            if _is_annotation_type_start(tokens, index):
                type_info, index, issue = _parse_type_declaration(
                    tokens,
                    index,
                    JavaTypeKind.ANNOTATION,
                    pending_modifiers,
                    pending_annotations,
                    source_file,
                    package_name,
                    content,
                    name_offset=2,
                )
                if type_info is not None:
                    top_level_types.append(type_info)
                    _add_filename_issue(
                        type_info,
                        source_file,
                        token.start,
                        issues,
                    )
                if issue is not None:
                    issues.append(issue)
                pending_modifiers.clear()
                pending_annotations.clear()
                continue

            annotation, index, issue = _parse_annotation(
                tokens,
                index,
                source_file,
                content,
            )
            if annotation is not None:
                pending_annotations.append(annotation)
            if issue is not None:
                issues.append(issue)
            continue

        modifier = _MODIFIERS.get(token.value)
        if modifier is not None:
            pending_modifiers.append(modifier)
            index += 1
            continue

        kind = _TYPE_KINDS.get(token.value)
        if kind is not None:
            type_info, index, issue = _parse_type_declaration(
                tokens,
                index,
                kind,
                pending_modifiers,
                pending_annotations,
                source_file,
                package_name,
                content,
                name_offset=1,
            )
            if type_info is not None:
                top_level_types.append(type_info)
                _add_filename_issue(
                    type_info,
                    source_file,
                    token.start,
                    issues,
                )
            if issue is not None:
                issues.append(issue)
            pending_modifiers.clear()
            pending_annotations.clear()
            continue

        if token.value == ";":
            pending_modifiers.clear()
            pending_annotations.clear()
        elif pending_modifiers or pending_annotations:
            pending_modifiers.clear()
            pending_annotations.clear()
        index += 1

    if brace_stack:
        opening_position = brace_stack[0]
        issues.append(
            _Issue(
                opening_position,
                "Unclosed brace in Java source file: "
                f"{source_file.as_posix()}:{_line_number(content, opening_position)}.",
            )
        )

    return _ParsedFile(
        imports=tuple(
            sorted(
                imports,
                key=lambda item: (
                    item.declaration_line,
                    item.name,
                    item.is_static,
                    item.is_wildcard,
                ),
            )
        ),
        top_level_types=tuple(
            sorted(
                top_level_types,
                key=lambda item: (
                    item.qualified_name,
                    item.declaration_line,
                    item.kind.value,
                ),
            )
        ),
        issues=tuple(issues),
    )


def _skip_package_statement(
    tokens: tuple[_Token, ...],
    index: int,
) -> int:
    index += 1
    while index < len(tokens):
        if tokens[index].value == ";":
            return index + 1
        if tokens[index].value in _TYPE_KINDS or tokens[index].value == "{":
            break
        index += 1
    return index


def _parse_import(
    tokens: tuple[_Token, ...],
    index: int,
    source_file: Path,
    content: str,
) -> tuple[JavaImportInfo | None, int, _Issue | None]:
    start = tokens[index].start
    end = index + 1
    while end < len(tokens) and tokens[end].value != ";":
        if tokens[end].value in {"{", "}"}:
            break
        end += 1

    if end >= len(tokens) or tokens[end].value != ";":
        return None, end, _malformed_import_issue(source_file, content, start)

    values = [token.value for token in tokens[index + 1 : end]]
    is_static = bool(values and values[0] == "static")
    if is_static:
        values = values[1:]

    is_wildcard = len(values) >= 2 and values[-2:] == [".", "*"]
    if is_wildcard:
        values = values[:-2]

    if not _is_qualified_name_tokens(values):
        return None, end + 1, _malformed_import_issue(
            source_file,
            content,
            start,
        )

    name = ".".join(values[::2])
    return (
        JavaImportInfo(
            name=name,
            is_static=is_static,
            is_wildcard=is_wildcard,
            declaration_line=_line_number(content, start),
        ),
        end + 1,
        None,
    )


def _malformed_import_issue(
    source_file: Path,
    content: str,
    position: int,
) -> _Issue:
    return _Issue(
        position,
        "Malformed import declaration in Java source file: "
        f"{source_file.as_posix()}:{_line_number(content, position)}.",
    )


def _parse_annotation(
    tokens: tuple[_Token, ...],
    index: int,
    source_file: Path,
    content: str,
) -> tuple[JavaAnnotationInfo | None, int, _Issue | None]:
    start = tokens[index].start
    cursor = index + 1
    name_tokens: list[str] = []

    while cursor < len(tokens):
        value = tokens[cursor].value
        if _is_identifier(value):
            name_tokens.append(value)
            cursor += 1
            if cursor < len(tokens) and tokens[cursor].value == ".":
                name_tokens.append(".")
                cursor += 1
                continue
            break
        break

    if not _is_qualified_name_tokens(name_tokens):
        return (
            None,
            max(cursor, index + 1),
            _Issue(
                start,
                "Malformed top-level annotation in Java source file: "
                f"{source_file.as_posix()}:{_line_number(content, start)}.",
            ),
        )

    annotation = JavaAnnotationInfo(
        name=".".join(name_tokens[::2]),
        declaration_line=_line_number(content, start),
    )
    if cursor >= len(tokens) or tokens[cursor].value != "(":
        return annotation, cursor, None

    parenthesis_depth = 0
    while cursor < len(tokens):
        value = tokens[cursor].value
        if value == "(":
            parenthesis_depth += 1
        elif value == ")":
            parenthesis_depth -= 1
            if parenthesis_depth == 0:
                return annotation, cursor + 1, None
        cursor += 1

    return (
        annotation,
        cursor,
        _Issue(
            start,
            "Unclosed top-level annotation arguments in Java source file: "
            f"{source_file.as_posix()}:{_line_number(content, start)}.",
        ),
    )


def _is_annotation_type_start(
    tokens: tuple[_Token, ...],
    index: int,
) -> bool:
    return index + 1 < len(tokens) and tokens[index + 1].value == "interface"


def _parse_type_declaration(
    tokens: tuple[_Token, ...],
    index: int,
    kind: JavaTypeKind,
    modifiers: list[JavaTypeModifier],
    annotations: list[JavaAnnotationInfo],
    source_file: Path,
    package_name: str | None,
    content: str,
    *,
    name_offset: int,
) -> tuple[JavaTopLevelTypeInfo | None, int, _Issue | None]:
    start = tokens[index].start
    name_index = index + name_offset
    if name_index >= len(tokens) or not _is_type_name(tokens[name_index].value):
        return (
            None,
            name_index,
            _Issue(
                start,
                "Malformed top-level type declaration in Java source file: "
                f"{source_file.as_posix()}:{_line_number(content, start)}.",
            ),
        )

    name = tokens[name_index].value
    qualified_name = name if package_name is None else f"{package_name}.{name}"
    return (
        JavaTopLevelTypeInfo(
            name=name,
            qualified_name=qualified_name,
            kind=kind,
            package_name=package_name,
            source_file=source_file,
            declaration_line=_line_number(content, start),
            modifiers=tuple(modifiers),
            annotations=tuple(
                sorted(
                    annotations,
                    key=lambda item: (item.declaration_line, item.name),
                )
            ),
        ),
        name_index + 1,
        None,
    )


def _add_filename_issue(
    type_info: JavaTopLevelTypeInfo,
    source_file: Path,
    position: int,
    issues: list[_Issue],
) -> None:
    if (
        JavaTypeModifier.PUBLIC not in type_info.modifiers
        or source_file.name == f"{type_info.name}.java"
    ):
        return
    issues.append(
        _Issue(
            position,
            "Public top-level type name does not match its Java filename: "
            f"{type_info.qualified_name} in {source_file.as_posix()}.",
            makes_partial=False,
        )
    )


def _mask_comments_and_literals(
    content: str,
    source_file: Path,
) -> tuple[str, tuple[_Issue, ...]]:
    masked = list(content)
    issues: list[_Issue] = []
    index = 0

    while index < len(content):
        if content.startswith("//", index):
            index = _mask_line_comment(content, masked, index)
        elif content.startswith("/*", index):
            start = index
            index, closed = _mask_delimited(content, masked, index, "*/", 2)
            if not closed:
                issues.append(
                    _unterminated_lexical_issue(
                        source_file,
                        content,
                        index=index,
                        start=start,
                        kind="block comment",
                    )
                )
        elif content.startswith('"""', index):
            start = index
            index, closed = _mask_delimited(
                content,
                masked,
                index,
                '"""',
                3,
            )
            if not closed:
                issues.append(
                    _unterminated_lexical_issue(
                        source_file,
                        content,
                        index=index,
                        start=start,
                        kind="text block",
                    )
                )
        elif content[index] == '"':
            start = index
            index, closed = _mask_quoted(content, masked, index, '"')
            if not closed:
                issues.append(
                    _unterminated_lexical_issue(
                        source_file,
                        content,
                        index=index,
                        start=start,
                        kind="string literal",
                    )
                )
        elif content[index] == "'":
            start = index
            index, closed = _mask_quoted(content, masked, index, "'")
            if not closed:
                issues.append(
                    _unterminated_lexical_issue(
                        source_file,
                        content,
                        index=index,
                        start=start,
                        kind="character literal",
                    )
                )
        else:
            index += 1

    return "".join(masked), tuple(issues)


def _mask_line_comment(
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
    opening_length: int,
) -> tuple[int, bool]:
    end = content.find(delimiter, start + opening_length)
    stop = len(content) if end == -1 else end + len(delimiter)
    index = start
    while index < stop:
        if content[index] not in "\r\n":
            masked[index] = " "
        index += 1
    return index, end != -1


def _mask_quoted(
    content: str,
    masked: list[str],
    start: int,
    quote: str,
) -> tuple[int, bool]:
    index = start
    escaped = False
    while index < len(content):
        character = content[index]
        if character in "\r\n":
            return index, False
        masked[index] = " "
        index += 1

        if escaped:
            escaped = False
        elif character == "\\":
            escaped = True
        elif character == quote and index > start + 1:
            return index, True
    return index, False


def _unterminated_lexical_issue(
    source_file: Path,
    content: str,
    index: int,
    start: int,
    kind: str,
) -> _Issue:
    return _Issue(
        min(start, index),
        f"Unterminated Java {kind}: {source_file.as_posix()}:"
        f"{_line_number(content, start)}.",
    )


def _tokenize(content: str) -> tuple[_Token, ...]:
    return tuple(
        _Token(
            value=(
                "non-sealed"
                if re.sub(r"\s", "", match.group()) == "non-sealed"
                else match.group()
            ),
            start=match.start(),
        )
        for match in _TOKEN_PATTERN.finditer(content)
    )


def _is_qualified_name_tokens(values: list[str]) -> bool:
    if not values or len(values) % 2 == 0:
        return False
    return all(
        _is_identifier(value) if index % 2 == 0 else value == "."
        for index, value in enumerate(values)
    )


def _is_identifier(value: str) -> bool:
    return _IDENTIFIER_PATTERN.fullmatch(value) is not None


def _is_type_name(value: str) -> bool:
    return _is_identifier(value) and value not in _JAVA_RESERVED_WORDS


def _line_number(content: str, position: int) -> int:
    return content.count("\n", 0, position) + 1


def _path_sort_key(path: Path) -> str:
    return path.as_posix()
