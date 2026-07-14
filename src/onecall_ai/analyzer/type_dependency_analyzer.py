from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from onecall_ai.analyzer.models import (
    JavaFileAnalysisStatus,
    JavaFileFacts,
    JavaImportInfo,
    JavaSourceFacts,
    JavaTopLevelTypeInfo,
    JavaTypeKind,
    TypeDependency,
    TypeDependencyAnalysis,
    TypeDependencyEvidence,
    TypeDependencyKind,
    TypeReferenceResolution,
)

_TOKEN_PATTERN = re.compile(
    r"[A-Za-z_$][A-Za-z0-9_$]*|[{}<>,.()\[\]?&;@=]"
)
_IDENTIFIER_PATTERN = re.compile(r"[A-Za-z_$][A-Za-z0-9_$]*\Z")
_KIND_ORDER = {
    TypeDependencyKind.IMPORT: 0,
    TypeDependencyKind.EXTENDS: 1,
    TypeDependencyKind.IMPLEMENTS: 2,
}


@dataclass(frozen=True)
class _Token:
    value: str
    line: int


@dataclass(frozen=True)
class _HierarchyReference:
    name: str
    kind: TypeDependencyKind
    declaration_line: int


@dataclass(frozen=True)
class _Resolution:
    target_type_id: str | None
    target_name: str
    resolution: TypeReferenceResolution


@dataclass(frozen=True)
class _DependencyKey:
    source_type_id: str
    target_type_id: str | None
    target_name: str
    kind: TypeDependencyKind
    resolution: TypeReferenceResolution


def analyze_type_dependencies(
    source_facts: JavaSourceFacts,
) -> TypeDependencyAnalysis:
    """Collect import and direct hierarchy dependencies for known Java types."""
    type_index = _build_type_index(source_facts)
    warnings = _duplicate_type_warnings(type_index)
    evidence_by_dependency: dict[
        _DependencyKey, set[TypeDependencyEvidence]
    ] = {}
    partial_files = 0
    skipped_files = 0
    reread_failures = 0

    for file_facts in sorted(source_facts.files, key=_file_sort_key):
        source_types = tuple(
            sorted(file_facts.top_level_types, key=_type_sort_key)
        )
        for source_type in source_types:
            for imported in sorted(
                file_facts.imports,
                key=lambda item: (
                    item.declaration_line,
                    item.name,
                    item.is_static,
                    item.is_wildcard,
                ),
            ):
                resolution = _resolve_import(imported, type_index)
                _add_dependency(
                    evidence_by_dependency,
                    source_type,
                    TypeDependencyKind.IMPORT,
                    resolution,
                    imported.declaration_line,
                    _import_spelling(imported),
                )

        if file_facts.status is JavaFileAnalysisStatus.PARTIAL:
            partial_files += 1
        elif file_facts.status is JavaFileAnalysisStatus.SKIPPED:
            skipped_files += 1
            continue
        if not source_types:
            continue

        references, file_warnings, readable = _extract_hierarchy(file_facts)
        warnings.extend(file_warnings)
        if not readable:
            reread_failures += 1
            continue
        reference_by_type = {
            key: type_references for key, type_references in references
        }
        for source_type in source_types:
            key = _type_provenance_key(source_type)
            for reference in reference_by_type.get(key, ()):
                resolution = _resolve_hierarchy_reference(
                    reference.name,
                    source_type,
                    file_facts.imports,
                    type_index,
                )
                _add_dependency(
                    evidence_by_dependency,
                    source_type,
                    reference.kind,
                    resolution,
                    reference.declaration_line,
                    reference.name,
                )

    if partial_files or skipped_files or reread_failures:
        warnings.append(
            "Type dependency analysis coverage is incomplete: "
            f"{partial_files} partial file(s), {skipped_files} skipped file(s), "
            f"{reread_failures} reread failure(s)."
        )

    dependencies = tuple(
        sorted(
            (
                _build_dependency(key, evidence)
                for key, evidence in evidence_by_dependency.items()
            ),
            key=_dependency_sort_key,
        )
    )
    return TypeDependencyAnalysis(
        dependencies=dependencies,
        warnings=_stable_unique(warnings),
    )


def _build_type_index(
    source_facts: JavaSourceFacts,
) -> dict[str, tuple[JavaTopLevelTypeInfo, ...]]:
    index: dict[str, list[JavaTopLevelTypeInfo]] = {}
    for file_facts in source_facts.files:
        for type_info in file_facts.top_level_types:
            index.setdefault(type_info.qualified_name, []).append(type_info)
    return {
        type_id: tuple(sorted(declarations, key=_type_sort_key))
        for type_id, declarations in sorted(index.items())
    }


def _duplicate_type_warnings(
    type_index: dict[str, tuple[JavaTopLevelTypeInfo, ...]],
) -> list[str]:
    return [
        "Duplicate project type ID cannot be resolved uniquely for dependency "
        f"analysis: {type_id}."
        for type_id, declarations in type_index.items()
        if len(declarations) > 1
    ]


def _resolve_import(
    imported: JavaImportInfo,
    type_index: dict[str, tuple[JavaTopLevelTypeInfo, ...]],
) -> _Resolution:
    if not imported.is_static:
        if imported.is_wildcard:
            return _Resolution(
                target_type_id=None,
                target_name=f"{imported.name}.*",
                resolution=TypeReferenceResolution.UNRESOLVED,
            )
        return _resolve_exact_name(imported.name, type_index)

    if imported.is_wildcard:
        return _resolve_exact_name(imported.name, type_index)

    owner_candidates = tuple(
        type_id
        for type_id in type_index
        if imported.name == type_id or imported.name.startswith(f"{type_id}.")
    )
    if not owner_candidates:
        return _Resolution(
            target_type_id=None,
            target_name=imported.name,
            resolution=TypeReferenceResolution.UNRESOLVED,
        )
    longest_length = max(len(candidate) for candidate in owner_candidates)
    longest = tuple(
        candidate
        for candidate in owner_candidates
        if len(candidate) == longest_length
    )
    if len(longest) != 1 or len(type_index[longest[0]]) != 1:
        return _Resolution(
            target_type_id=None,
            target_name=imported.name,
            resolution=TypeReferenceResolution.UNRESOLVED,
        )
    return _Resolution(
        target_type_id=longest[0],
        target_name=longest[0],
        resolution=TypeReferenceResolution.PROJECT,
    )


def _resolve_hierarchy_reference(
    name: str,
    source_type: JavaTopLevelTypeInfo,
    imports: tuple[JavaImportInfo, ...],
    type_index: dict[str, tuple[JavaTopLevelTypeInfo, ...]],
) -> _Resolution:
    if "." in name:
        return _resolve_exact_name(name, type_index)

    exact_imports = tuple(
        sorted(
            {
                imported.name
                for imported in imports
                if not imported.is_static
                and not imported.is_wildcard
                and imported.name.rsplit(".", maxsplit=1)[-1] == name
            }
        )
    )
    if len(exact_imports) == 1:
        return _resolve_exact_name(exact_imports[0], type_index)
    if len(exact_imports) > 1:
        return _Resolution(
            target_type_id=None,
            target_name=name,
            resolution=TypeReferenceResolution.UNRESOLVED,
        )

    same_package_name = (
        f"{source_type.package_name}.{name}"
        if source_type.package_name
        else name
    )
    declarations = type_index.get(same_package_name, ())
    if len(declarations) == 1:
        return _Resolution(
            target_type_id=same_package_name,
            target_name=same_package_name,
            resolution=TypeReferenceResolution.PROJECT,
        )
    return _Resolution(
        target_type_id=None,
        target_name=name,
        resolution=TypeReferenceResolution.UNRESOLVED,
    )


def _resolve_exact_name(
    name: str,
    type_index: dict[str, tuple[JavaTopLevelTypeInfo, ...]],
) -> _Resolution:
    declarations = type_index.get(name, ())
    if len(declarations) == 1:
        return _Resolution(
            target_type_id=name,
            target_name=name,
            resolution=TypeReferenceResolution.PROJECT,
        )
    if len(declarations) > 1:
        return _Resolution(
            target_type_id=None,
            target_name=name,
            resolution=TypeReferenceResolution.UNRESOLVED,
        )
    return _Resolution(
        target_type_id=None,
        target_name=name,
        resolution=TypeReferenceResolution.EXTERNAL,
    )


def _add_dependency(
    evidence_by_dependency: dict[
        _DependencyKey, set[TypeDependencyEvidence]
    ],
    source_type: JavaTopLevelTypeInfo,
    kind: TypeDependencyKind,
    resolution: _Resolution,
    declaration_line: int,
    reference_name: str,
) -> None:
    key = _DependencyKey(
        source_type_id=source_type.qualified_name,
        target_type_id=resolution.target_type_id,
        target_name=resolution.target_name,
        kind=kind,
        resolution=resolution.resolution,
    )
    evidence_by_dependency.setdefault(key, set()).add(
        TypeDependencyEvidence(
            source_file=source_type.source_file,
            declaration_line=declaration_line,
            reference_name=reference_name,
        )
    )


def _build_dependency(
    key: _DependencyKey,
    evidence: set[TypeDependencyEvidence],
) -> TypeDependency:
    target_identity = key.target_type_id or key.target_name
    dependency_id = (
        f"{key.kind.value}:{key.source_type_id}->"
        f"{key.resolution.value}:{target_identity}"
    )
    return TypeDependency(
        dependency_id=dependency_id,
        source_type_id=key.source_type_id,
        target_type_id=key.target_type_id,
        target_name=key.target_name,
        kind=key.kind,
        resolution=key.resolution,
        evidence=tuple(sorted(evidence, key=_evidence_sort_key)),
    )


def _extract_hierarchy(
    file_facts: JavaFileFacts,
) -> tuple[
    tuple[
        tuple[
            tuple[str, Path, int],
            tuple[_HierarchyReference, ...],
        ],
        ...,
    ],
    tuple[str, ...],
    bool,
]:
    try:
        content = file_facts.source_file.read_text(encoding="utf-8-sig")
    except (OSError, UnicodeError):
        return (), (
            "Could not read Java source file for type dependency analysis: "
            f"{file_facts.source_file.as_posix()}.",
        ), False

    masked, mask_warnings = _mask_comments_and_literals(
        content,
        file_facts.source_file,
    )
    tokens = tuple(
        _Token(
            value=match.group(),
            line=content.count("\n", 0, match.start()) + 1,
        )
        for match in _TOKEN_PATTERN.finditer(masked)
    )
    warnings = list(mask_warnings)
    references: list[
        tuple[tuple[str, Path, int], tuple[_HierarchyReference, ...]]
    ] = []
    occupied_names: set[int] = set()

    for type_info in sorted(file_facts.top_level_types, key=_type_sort_key):
        located = _locate_type(tokens, type_info, occupied_names)
        if located is None:
            warnings.append(
                "Could not locate known top-level declaration for type "
                f"dependency analysis: {type_info.qualified_name} at "
                f"{type_info.source_file.as_posix()}:"
                f"{type_info.declaration_line}."
            )
            continue
        name_index, opening_index = located
        occupied_names.add(name_index)
        references.append(
            (
                _type_provenance_key(type_info),
                _parse_hierarchy_sections(
                    tokens,
                    name_index + 1,
                    opening_index,
                ),
            )
        )

    return tuple(references), tuple(warnings), True


def _mask_comments_and_literals(
    content: str,
    source_file: Path,
) -> tuple[str, tuple[str, ...]]:
    characters = list(content)
    warnings: list[str] = []
    index = 0
    length = len(content)

    def mask(start: int, end: int) -> None:
        for position in range(start, end):
            if characters[position] not in {"\n", "\r"}:
                characters[position] = " "

    while index < length:
        if content.startswith("//", index):
            end = content.find("\n", index + 2)
            end = length if end < 0 else end
            mask(index, end)
            index = end
            continue
        if content.startswith("/*", index):
            end = content.find("*/", index + 2)
            if end < 0:
                mask(index, length)
                warnings.append(
                    "Unterminated block comment while analyzing type "
                    f"dependencies: {source_file.as_posix()}."
                )
                break
            mask(index, end + 2)
            index = end + 2
            continue
        if content.startswith('\"\"\"', index):
            end = content.find('\"\"\"', index + 3)
            if end < 0:
                mask(index, length)
                warnings.append(
                    "Unterminated text block while analyzing type "
                    f"dependencies: {source_file.as_posix()}."
                )
                break
            mask(index, end + 3)
            index = end + 3
            continue
        if content[index] in {'"', "'"}:
            quote = content[index]
            end = index + 1
            escaped = False
            while end < length:
                character = content[end]
                if character in "\r\n" and not escaped:
                    break
                if character == quote and not escaped:
                    end += 1
                    break
                if character == "\\" and not escaped:
                    escaped = True
                else:
                    escaped = False
                end += 1
            mask(index, end)
            index = end
            continue
        index += 1

    return "".join(characters), tuple(warnings)


def _locate_type(
    tokens: tuple[_Token, ...],
    type_info: JavaTopLevelTypeInfo,
    occupied_names: set[int],
) -> tuple[int, int] | None:
    kind_keyword = {
        JavaTypeKind.CLASS: "class",
        JavaTypeKind.INTERFACE: "interface",
        JavaTypeKind.ENUM: "enum",
        JavaTypeKind.RECORD: "record",
        JavaTypeKind.ANNOTATION: "interface",
    }[type_info.kind]
    candidates: list[int] = []
    for index, token in enumerate(tokens):
        if (
            index in occupied_names
            or token.value != type_info.name
            or token.line != type_info.declaration_line
        ):
            continue
        preceding_values = {
            item.value for item in tokens[max(0, index - 4) : index]
        }
        if kind_keyword in preceding_values:
            candidates.append(index)
    if len(candidates) != 1:
        return None
    opening_index = _find_declaration_opening(tokens, candidates[0] + 1)
    if opening_index is None:
        return None
    return candidates[0], opening_index


def _find_declaration_opening(
    tokens: tuple[_Token, ...],
    start: int,
) -> int | None:
    angle_depth = 0
    parenthesis_depth = 0
    for index in range(start, len(tokens)):
        value = tokens[index].value
        if value == "<":
            angle_depth += 1
        elif value == ">" and angle_depth:
            angle_depth -= 1
        elif value == "(":
            parenthesis_depth += 1
        elif value == ")" and parenthesis_depth:
            parenthesis_depth -= 1
        elif value == "{" and angle_depth == 0 and parenthesis_depth == 0:
            return index
        elif value == ";" and angle_depth == 0 and parenthesis_depth == 0:
            return None
    return None


def _parse_hierarchy_sections(
    tokens: tuple[_Token, ...],
    start: int,
    limit: int,
) -> tuple[_HierarchyReference, ...]:
    sections: dict[TypeDependencyKind, list[_Token]] = {
        TypeDependencyKind.EXTENDS: [],
        TypeDependencyKind.IMPLEMENTS: [],
    }
    current: TypeDependencyKind | None = None
    angle_depth = 0
    parenthesis_depth = 0
    for token in tokens[start:limit]:
        if angle_depth == 0 and parenthesis_depth == 0:
            if token.value == "extends":
                current = TypeDependencyKind.EXTENDS
                continue
            if token.value == "implements":
                current = TypeDependencyKind.IMPLEMENTS
                continue
            if token.value == "permits":
                current = None
                continue
        if current is not None:
            sections[current].append(token)
        if token.value == "<":
            angle_depth += 1
        elif token.value == ">" and angle_depth:
            angle_depth -= 1
        elif token.value == "(":
            parenthesis_depth += 1
        elif token.value == ")" and parenthesis_depth:
            parenthesis_depth -= 1

    references: list[_HierarchyReference] = []
    for kind in (
        TypeDependencyKind.EXTENDS,
        TypeDependencyKind.IMPLEMENTS,
    ):
        for segment in _split_top_level(tuple(sections[kind]), ","):
            parsed = _parse_outer_type_name(segment)
            if parsed is None:
                continue
            name, line = parsed
            references.append(
                _HierarchyReference(
                    name=name,
                    kind=kind,
                    declaration_line=line,
                )
            )
    return tuple(references)


def _parse_outer_type_name(
    tokens: tuple[_Token, ...],
) -> tuple[str, int] | None:
    index = _skip_type_annotations(tokens, 0)
    if index >= len(tokens) or not _is_identifier(tokens[index].value):
        return None
    line = tokens[index].line
    name_parts = [tokens[index].value]
    index += 1
    while (
        index + 1 < len(tokens)
        and tokens[index].value == "."
        and _is_identifier(tokens[index + 1].value)
    ):
        name_parts.extend((".", tokens[index + 1].value))
        index += 2
    return "".join(name_parts), line


def _skip_type_annotations(
    tokens: tuple[_Token, ...],
    start: int,
) -> int:
    index = start
    while index < len(tokens) and tokens[index].value == "@":
        index += 1
        if index >= len(tokens) or not _is_identifier(tokens[index].value):
            return index
        index += 1
        while (
            index + 1 < len(tokens)
            and tokens[index].value == "."
            and _is_identifier(tokens[index + 1].value)
        ):
            index += 2
        if index < len(tokens) and tokens[index].value == "(":
            closing = _find_matching_symbol(tokens, index, "(", ")")
            if closing is None:
                return len(tokens)
            index = closing + 1
    return index


def _split_top_level(
    tokens: tuple[_Token, ...],
    delimiter: str,
) -> tuple[tuple[_Token, ...], ...]:
    segments: list[tuple[_Token, ...]] = []
    start = 0
    angle_depth = 0
    parenthesis_depth = 0
    for index, token in enumerate(tokens):
        if token.value == "<":
            angle_depth += 1
        elif token.value == ">" and angle_depth:
            angle_depth -= 1
        elif token.value == "(":
            parenthesis_depth += 1
        elif token.value == ")" and parenthesis_depth:
            parenthesis_depth -= 1
        elif (
            token.value == delimiter
            and angle_depth == 0
            and parenthesis_depth == 0
        ):
            segments.append(tokens[start:index])
            start = index + 1
    segments.append(tokens[start:])
    return tuple(segments)


def _find_matching_symbol(
    tokens: tuple[_Token, ...],
    opening_index: int,
    opening: str,
    closing: str,
) -> int | None:
    depth = 0
    for index in range(opening_index, len(tokens)):
        if tokens[index].value == opening:
            depth += 1
        elif tokens[index].value == closing:
            depth -= 1
            if depth == 0:
                return index
    return None


def _import_spelling(imported: JavaImportInfo) -> str:
    return f"{imported.name}.*" if imported.is_wildcard else imported.name


def _is_identifier(value: str) -> bool:
    return _IDENTIFIER_PATTERN.fullmatch(value) is not None


def _stable_unique(values: list[str]) -> tuple[str, ...]:
    return tuple(dict.fromkeys(values))


def _type_provenance_key(
    type_info: JavaTopLevelTypeInfo,
) -> tuple[str, Path, int]:
    return (
        type_info.qualified_name,
        type_info.source_file,
        type_info.declaration_line,
    )


def _file_sort_key(file_facts: JavaFileFacts) -> str:
    return file_facts.source_file.as_posix()


def _type_sort_key(
    type_info: JavaTopLevelTypeInfo,
) -> tuple[str, str, int]:
    return (
        type_info.qualified_name,
        type_info.source_file.as_posix(),
        type_info.declaration_line,
    )


def _evidence_sort_key(
    evidence: TypeDependencyEvidence,
) -> tuple[str, int, str]:
    return (
        evidence.source_file.as_posix(),
        evidence.declaration_line,
        evidence.reference_name,
    )


def _dependency_sort_key(
    dependency: TypeDependency,
) -> tuple[str, str, int, str, str]:
    return (
        dependency.source_type_id,
        dependency.target_type_id or dependency.target_name,
        _KIND_ORDER[dependency.kind],
        dependency.resolution.value,
        dependency.dependency_id,
    )
