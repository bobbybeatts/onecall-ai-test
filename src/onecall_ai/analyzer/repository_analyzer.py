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
    QueryDslEvidence,
    QueryDslEvidenceKind,
    QueryDslInfo,
    QueryDslStatus,
    RepositoryAnalysis,
    RepositoryCategory,
    RepositoryEvidence,
    RepositoryEvidenceKind,
    RepositoryRelation,
    RepositoryRelationKind,
    RepositoryTypeInfo,
    RoleAnalysis,
    RoleEvidence,
    SemanticRole,
)

_TOKEN_PATTERN = re.compile(
    r"[A-Za-z_$][A-Za-z0-9_$]*|[{}<>,.()\[\]?&;@=]"
)
_IDENTIFIER_PATTERN = re.compile(r"[A-Za-z_$][A-Za-z0-9_$]*\Z")
_Q_TYPE_PATTERN = re.compile(r"Q[A-Z_$][A-Za-z0-9_$]*\Z")

_SPRING_DATA_TYPES = {
    "org.springframework.data.repository.Repository": 3,
    "org.springframework.data.repository.CrudRepository": 2,
    "org.springframework.data.repository.PagingAndSortingRepository": 1,
    "org.springframework.data.jpa.repository.JpaRepository": 0,
    "org.springframework.data.jpa.repository.JpaSpecificationExecutor": 4,
    "org.springframework.data.querydsl.QuerydslPredicateExecutor": 5,
}
_DOMAIN_AND_ID_TYPES = frozenset(
    {
        "org.springframework.data.repository.Repository",
        "org.springframework.data.repository.CrudRepository",
        "org.springframework.data.repository.PagingAndSortingRepository",
        "org.springframework.data.jpa.repository.JpaRepository",
    }
)
_DOMAIN_ONLY_TYPES = frozenset(
    {
        "org.springframework.data.jpa.repository.JpaSpecificationExecutor",
        "org.springframework.data.querydsl.QuerydslPredicateExecutor",
    }
)
_QUERYDSL_PREDICATE_EXECUTOR = (
    "org.springframework.data.querydsl.QuerydslPredicateExecutor"
)
_QUERYDSL_REPOSITORY_SUPPORT = (
    "org.springframework.data.jpa.repository.support."
    "QuerydslRepositorySupport"
)
_JPA_QUERY_FACTORY = "com.querydsl.jpa.impl.JPAQueryFactory"
_REPOSITORY_ANNOTATION = "org.springframework.stereotype.Repository"
_FRAMEWORK_TYPES = frozenset(
    set(_SPRING_DATA_TYPES)
    | {_QUERYDSL_REPOSITORY_SUPPORT, _JPA_QUERY_FACTORY}
)
_SUPPORTED_SIMPLE_NAMES = {
    name.rsplit(".", maxsplit=1)[-1]: name for name in _FRAMEWORK_TYPES
}


@dataclass(frozen=True)
class _Token:
    value: str
    start: int
    line: int


@dataclass(frozen=True)
class _TypeExpression:
    name: str
    arguments: tuple[_TypeExpression, ...] = ()
    unresolved: bool = False


@dataclass(frozen=True)
class _TypeReference:
    expression: _TypeExpression
    declaration_line: int


@dataclass(frozen=True)
class _TypeHeader:
    type_info: JavaTopLevelTypeInfo
    file_facts: JavaFileFacts
    type_parameters: tuple[str, ...]
    extends: tuple[_TypeReference, ...]
    implements: tuple[_TypeReference, ...]
    body_tokens: tuple[_Token, ...]

    @property
    def key(self) -> tuple[str, Path, int]:
        return (
            self.type_info.qualified_name,
            self.type_info.source_file,
            self.type_info.declaration_line,
        )


@dataclass(frozen=True)
class _ResolvedBase:
    canonical_name: str
    arguments: tuple[_TypeExpression, ...]
    source_file: Path
    declaration_line: int


@dataclass(frozen=True)
class _TraversalResult:
    bases: tuple[_ResolvedBase, ...]


def analyze_repositories(
    source_facts: JavaSourceFacts,
    roles: RoleAnalysis,
) -> RepositoryAnalysis:
    """Collect deterministic Spring Data repository and QueryDSL facts."""
    warnings: list[str] = []
    headers: list[_TypeHeader] = []
    partial_files = 0
    skipped_files = 0
    read_failures = 0

    for file_facts in sorted(source_facts.files, key=_file_sort_key):
        if file_facts.status is JavaFileAnalysisStatus.PARTIAL:
            partial_files += 1
        elif file_facts.status is JavaFileAnalysisStatus.SKIPPED:
            skipped_files += 1
            continue
        if not file_facts.top_level_types:
            continue

        file_headers, file_warnings, readable = _extract_file_headers(file_facts)
        headers.extend(file_headers)
        warnings.extend(file_warnings)
        if not readable:
            read_failures += 1

    headers.sort(key=_header_sort_key)
    indexes = _build_header_indexes(headers)
    role_index = _build_repository_role_index(roles)
    repository_results: list[RepositoryTypeInfo] = []
    all_querydsl_evidence: list[QueryDslEvidence] = []
    traversals: dict[tuple[str, Path, int], _TraversalResult] = {}

    for header in headers:
        traversal, traversal_warnings = _resolve_inheritance(header, indexes)
        traversals[header.key] = traversal
        warnings.extend(traversal_warnings)

    for header in headers:
        traversal = traversals[header.key]
        querydsl_evidence = _querydsl_evidence(header, traversal)
        all_querydsl_evidence.extend(querydsl_evidence)
        repository, repository_warnings = _repository_info(
            header,
            traversal,
            indexes,
            traversals,
            role_index,
            querydsl_evidence,
        )
        warnings.extend(repository_warnings)
        if repository is not None:
            repository_results.append(repository)

    repository_results, duplicate_warnings = _preserve_repository_duplicates(
        repository_results
    )
    warnings.extend(duplicate_warnings)
    relations, relation_warnings = _build_relations(
        repository_results,
        headers,
        indexes,
    )
    warnings.extend(relation_warnings)

    querydsl_evidence = tuple(
        sorted(set(all_querydsl_evidence), key=_querydsl_evidence_sort_key)
    )
    incomplete = bool(partial_files or skipped_files or read_failures)
    if querydsl_evidence:
        querydsl_status = QueryDslStatus.DETECTED
    elif incomplete:
        querydsl_status = QueryDslStatus.UNKNOWN
    else:
        querydsl_status = QueryDslStatus.NOT_DETECTED

    if incomplete:
        warnings.append(
            "Repository analysis coverage is incomplete: "
            f"{partial_files} partial file(s), {skipped_files} skipped file(s), "
            f"{read_failures} reread failure(s)."
        )

    return RepositoryAnalysis(
        repositories=tuple(
            sorted(repository_results, key=_repository_sort_key)
        ),
        relations=relations,
        querydsl=QueryDslInfo(
            status=querydsl_status,
            evidence=querydsl_evidence,
        ),
        warnings=_stable_unique(warnings),
    )


def _extract_file_headers(
    file_facts: JavaFileFacts,
) -> tuple[list[_TypeHeader], tuple[str, ...], bool]:
    try:
        content = file_facts.source_file.read_text(encoding="utf-8-sig")
    except (OSError, UnicodeError):
        return [], (
            "Could not read Java source file for repository analysis: "
            f"{file_facts.source_file.as_posix()}.",
        ), False

    masked, mask_warnings = _mask_comments_and_literals(
        content,
        file_facts.source_file,
    )
    tokens = tuple(
        _Token(
            value=match.group(),
            start=match.start(),
            line=content.count("\n", 0, match.start()) + 1,
        )
        for match in _TOKEN_PATTERN.finditer(masked)
    )
    warnings = list(mask_warnings)
    headers: list[_TypeHeader] = []
    occupied_names: set[int] = set()

    for type_info in sorted(
        file_facts.top_level_types,
        key=lambda item: (item.declaration_line, item.qualified_name),
    ):
        located = _locate_type(tokens, type_info, occupied_names)
        if located is None:
            warnings.append(
                "Could not locate known top-level declaration for repository "
                f"analysis: {type_info.qualified_name} at "
                f"{type_info.source_file.as_posix()}:{type_info.declaration_line}."
            )
            continue
        name_index, opening_index, closing_index = located
        occupied_names.add(name_index)
        type_parameters, after_parameters = _parse_type_parameters(
            tokens,
            name_index + 1,
            opening_index,
        )
        extends, implements = _parse_inheritance_sections(
            tokens,
            after_parameters,
            opening_index,
        )
        headers.append(
            _TypeHeader(
                type_info=type_info,
                file_facts=file_facts,
                type_parameters=type_parameters,
                extends=extends,
                implements=implements,
                body_tokens=tokens[opening_index + 1 : closing_index],
            )
        )

    return headers, tuple(warnings), True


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
                    "Unterminated block comment while analyzing repositories: "
                    f"{source_file.as_posix()}."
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
                    "Unterminated text block while analyzing repositories: "
                    f"{source_file.as_posix()}."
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
) -> tuple[int, int, int] | None:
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
        previous_values = {
            item.value for item in tokens[max(0, index - 4) : index]
        }
        if kind_keyword in previous_values:
            candidates.append(index)
    if len(candidates) != 1:
        return None
    name_index = candidates[0]
    opening_index = _find_declaration_opening(tokens, name_index + 1)
    if opening_index is None:
        return None
    closing_index = _find_matching_symbol(tokens, opening_index, "{", "}")
    if closing_index is None:
        return None
    return name_index, opening_index, closing_index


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


def _parse_type_parameters(
    tokens: tuple[_Token, ...],
    start: int,
    limit: int,
) -> tuple[tuple[str, ...], int]:
    if start >= limit or tokens[start].value != "<":
        return (), start
    closing = _find_matching_symbol(tokens, start, "<", ">", limit)
    if closing is None:
        return (), start
    parameters: list[str] = []
    for segment in _split_top_level(tokens[start + 1 : closing], ","):
        name = next(
            (token.value for token in segment if _is_identifier(token.value)),
            None,
        )
        if name is not None:
            parameters.append(name)
    return tuple(parameters), closing + 1


def _parse_inheritance_sections(
    tokens: tuple[_Token, ...],
    start: int,
    limit: int,
) -> tuple[tuple[_TypeReference, ...], tuple[_TypeReference, ...]]:
    sections: dict[str, list[_Token]] = {"extends": [], "implements": []}
    current: str | None = None
    angle_depth = 0
    parenthesis_depth = 0
    for token in tokens[start:limit]:
        if (
            angle_depth == 0
            and parenthesis_depth == 0
            and token.value in sections
        ):
            current = token.value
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

    return (
        _parse_type_references(tuple(sections["extends"])),
        _parse_type_references(tuple(sections["implements"])),
    )


def _parse_type_references(
    tokens: tuple[_Token, ...],
) -> tuple[_TypeReference, ...]:
    references: list[_TypeReference] = []
    for segment in _split_top_level(tokens, ","):
        if not segment:
            continue
        expression = _parse_type_expression(segment)
        if expression is None:
            continue
        references.append(
            _TypeReference(
                expression=expression,
                declaration_line=segment[0].line,
            )
        )
    return tuple(references)


def _parse_type_expression(
    tokens: tuple[_Token, ...],
) -> _TypeExpression | None:
    if not tokens:
        return None
    if tokens[0].value == "?":
        return _TypeExpression(
            name="?",
            unresolved=True,
        )
    name_parts: list[str] = []
    index = 0
    while index < len(tokens):
        value = tokens[index].value
        if _is_identifier(value):
            name_parts.append(value)
            index += 1
            if index < len(tokens) and tokens[index].value == ".":
                name_parts.append(".")
                index += 1
                continue
            break
        return None
    while index < len(tokens) and tokens[index].value == ".":
        if index + 1 >= len(tokens) or not _is_identifier(tokens[index + 1].value):
            break
        name_parts.extend((".", tokens[index + 1].value))
        index += 2
    name = "".join(name_parts).rstrip(".")
    arguments: tuple[_TypeExpression, ...] = ()
    if index < len(tokens) and tokens[index].value == "<":
        closing = _find_matching_symbol(tokens, index, "<", ">")
        if closing is None:
            return _TypeExpression(name=name, unresolved=True)
        parsed_arguments: list[_TypeExpression] = []
        for segment in _split_top_level(tokens[index + 1 : closing], ","):
            argument = _parse_type_expression(segment)
            if argument is None:
                argument = _TypeExpression(name="?", unresolved=True)
            parsed_arguments.append(argument)
        arguments = tuple(parsed_arguments)
    return _TypeExpression(name=name, arguments=arguments)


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


def _build_header_indexes(
    headers: list[_TypeHeader],
) -> tuple[
    dict[str, tuple[_TypeHeader, ...]],
    dict[tuple[str | None, str], tuple[_TypeHeader, ...]],
]:
    by_id: dict[str, list[_TypeHeader]] = {}
    by_package_name: dict[tuple[str | None, str], list[_TypeHeader]] = {}
    for header in headers:
        by_id.setdefault(header.type_info.qualified_name, []).append(header)
        by_package_name.setdefault(
            (header.type_info.package_name, header.type_info.name), []
        ).append(header)
    return (
        {key: tuple(value) for key, value in by_id.items()},
        {key: tuple(value) for key, value in by_package_name.items()},
    )


def _resolve_inheritance(
    root: _TypeHeader,
    indexes: tuple[
        dict[str, tuple[_TypeHeader, ...]],
        dict[tuple[str | None, str], tuple[_TypeHeader, ...]],
    ],
) -> tuple[_TraversalResult, tuple[str, ...]]:
    bases: list[_ResolvedBase] = []
    warnings: list[str] = []
    def walk(
        header: _TypeHeader,
        substitutions: dict[str, _TypeExpression],
        stack: tuple[tuple[str, Path, int], ...],
    ) -> None:
        for reference in header.extends + header.implements:
            expression = _substitute_expression(reference.expression, substitutions)
            canonical, framework_warning = _resolve_framework_type(
                expression.name,
                header.file_facts.imports,
            )
            if framework_warning is not None:
                warnings.append(
                    f"{framework_warning} on type "
                    f"{root.type_info.qualified_name}."
                )
            if canonical in _SPRING_DATA_TYPES or canonical == _QUERYDSL_REPOSITORY_SUPPORT:
                bases.append(
                    _ResolvedBase(
                        canonical_name=canonical,
                        arguments=expression.arguments,
                        source_file=header.type_info.source_file,
                        declaration_line=reference.declaration_line,
                    )
                )
                continue

            target, target_warning = _resolve_project_type(
                expression.name,
                header,
                indexes,
            )
            if target_warning is not None:
                warnings.append(
                    f"{target_warning} while resolving inheritance for "
                    f"{root.type_info.qualified_name}."
                )
            if target is None:
                continue
            if target.key in stack:
                warnings.append(
                    "Cyclic project-local repository inheritance was stopped "
                    f"for {root.type_info.qualified_name} at "
                    f"{target.type_info.qualified_name}."
                )
                continue
            target_substitutions = {
                parameter: argument
                for parameter, argument in zip(
                    target.type_parameters,
                    expression.arguments,
                    strict=False,
                )
            }
            walk(target, target_substitutions, stack + (target.key,))

    walk(root, {}, (root.key,))
    return _TraversalResult(bases=tuple(bases)), _stable_unique(warnings)


def _resolve_framework_type(
    name: str,
    imports: tuple[JavaImportInfo, ...],
) -> tuple[str | None, str | None]:
    if name in _FRAMEWORK_TYPES:
        return name, None
    canonical = _SUPPORTED_SIMPLE_NAMES.get(name)
    if canonical is None:
        return None, None
    exact_imports = sorted(
        {
            item.name
            for item in imports
            if not item.is_static
            and not item.is_wildcard
            and item.name.rsplit(".", maxsplit=1)[-1] == name
        }
    )
    if exact_imports == [canonical]:
        return canonical, None
    if len(exact_imports) > 1:
        return None, (
            f"Ambiguous exact imports for supported type {name}: "
            f"{', '.join(exact_imports)}"
        )
    return None, (
        f"Could not resolve supported type {name} without its exact import"
    )


def _resolve_project_type(
    name: str,
    current: _TypeHeader,
    indexes: tuple[
        dict[str, tuple[_TypeHeader, ...]],
        dict[tuple[str | None, str], tuple[_TypeHeader, ...]],
    ],
) -> tuple[_TypeHeader | None, str | None]:
    by_id, by_package_name = indexes
    candidate_ids: set[str] = set()
    if "." in name:
        candidate_ids.add(name)
    else:
        for imported in current.file_facts.imports:
            if (
                not imported.is_static
                and not imported.is_wildcard
                and imported.name.rsplit(".", maxsplit=1)[-1] == name
            ):
                candidate_ids.add(imported.name)
        same_package = by_package_name.get(
            (current.type_info.package_name, name), ()
        )
        candidate_ids.update(
            item.type_info.qualified_name for item in same_package
        )
    candidates = {
        candidate
        for candidate_id in candidate_ids
        for candidate in by_id.get(candidate_id, ())
    }
    if len(candidates) == 1:
        return next(iter(candidates)), None
    if len(candidates) > 1:
        identities = ", ".join(
            f"{item.type_info.qualified_name}@"
            f"{item.type_info.source_file.as_posix()}:"
            f"{item.type_info.declaration_line}"
            for item in sorted(candidates, key=_header_sort_key)
        )
        return None, f"Ambiguous project type {name}: {identities}"
    return None, None


def _repository_info(
    header: _TypeHeader,
    traversal: _TraversalResult,
    indexes: tuple[
        dict[str, tuple[_TypeHeader, ...]],
        dict[tuple[str | None, str], tuple[_TypeHeader, ...]],
    ],
    traversals: dict[tuple[str, Path, int], _TraversalResult],
    role_index: dict[tuple[str, Path, int], tuple[RoleEvidence, ...]],
    querydsl_evidence: tuple[QueryDslEvidence, ...],
) -> tuple[RepositoryTypeInfo | None, tuple[str, ...]]:
    warnings: list[str] = []
    evidence: list[RepositoryEvidence] = []
    type_info = header.type_info
    role_evidence = role_index.get(header.key, ())
    annotation_evidence, annotation_warnings = _repository_annotation_evidence(
        header
    )
    evidence.extend(annotation_evidence)
    warnings.extend(annotation_warnings)
    if role_evidence:
        evidence.append(
            RepositoryEvidence(
                kind=RepositoryEvidenceKind.ROLE_ANALYSIS,
                value=SemanticRole.REPOSITORY.value,
                source_file=type_info.source_file,
                declaration_line=type_info.declaration_line,
            )
        )

    name_is_repository = _is_repository_name(type_info.name)
    name_is_implementation = _is_repository_implementation_name(type_info.name)
    if name_is_repository:
        evidence.append(
            RepositoryEvidence(
                kind=RepositoryEvidenceKind.TYPE_NAME,
                value=type_info.name,
                source_file=type_info.source_file,
                declaration_line=type_info.declaration_line,
            )
        )
    if name_is_implementation:
        evidence.append(
            RepositoryEvidence(
                kind=RepositoryEvidenceKind.IMPLEMENTATION_NAME,
                value=type_info.name,
                source_file=type_info.source_file,
                declaration_line=type_info.declaration_line,
            )
        )

    spring_bases = tuple(
        base for base in traversal.bases if base.canonical_name in _SPRING_DATA_TYPES
    )
    support_bases = tuple(
        base
        for base in traversal.bases
        if base.canonical_name == _QUERYDSL_REPOSITORY_SUPPORT
    )
    for base in spring_bases:
        evidence.append(
            RepositoryEvidence(
                kind=RepositoryEvidenceKind.SPRING_DATA_INHERITANCE,
                value=_resolved_base_value(base),
                source_file=base.source_file,
                declaration_line=base.declaration_line,
            )
        )

    direct_custom_targets = _direct_project_targets(header, indexes)
    repository_custom_targets = tuple(
        target
        for target in direct_custom_targets
        if _target_is_repository_like(target, traversals, role_index)
    )
    for target in repository_custom_targets:
        evidence.append(
            RepositoryEvidence(
                kind=RepositoryEvidenceKind.CUSTOM_INHERITANCE,
                value=target.type_info.qualified_name,
                source_file=type_info.source_file,
                declaration_line=type_info.declaration_line,
            )
        )

    candidate = bool(
        spring_bases
        or support_bases
        or repository_custom_targets
        or evidence
        or (
            querydsl_evidence
            and (
                type_info.kind is JavaTypeKind.INTERFACE
                and name_is_repository
            )
        )
    )
    if not candidate:
        return None, tuple(warnings)

    if type_info.kind is JavaTypeKind.CLASS and (
        support_bases or repository_custom_targets or name_is_implementation
    ):
        category = RepositoryCategory.IMPLEMENTATION
    elif spring_bases:
        category = RepositoryCategory.SPRING_DATA
    elif type_info.kind is JavaTypeKind.INTERFACE:
        category = RepositoryCategory.CUSTOM_INTERFACE
    else:
        category = RepositoryCategory.UNKNOWN

    if annotation_evidence and type_info.kind not in {
        JavaTypeKind.CLASS,
        JavaTypeKind.INTERFACE,
    }:
        warnings.append(
            "Repository annotation is present on unsupported top-level type "
            f"kind {type_info.kind.value}: {type_info.qualified_name}."
        )

    domain_type, id_type, type_warnings = _select_repository_types(
        type_info,
        spring_bases,
        header.type_parameters,
    )
    warnings.extend(type_warnings)
    return RepositoryTypeInfo(
        type_id=type_info.qualified_name,
        category=category,
        domain_type=domain_type,
        id_type=id_type,
        source_file=type_info.source_file,
        declaration_line=type_info.declaration_line,
        evidence=tuple(sorted(set(evidence), key=_repository_evidence_sort_key)),
        role_evidence=tuple(
            sorted(set(role_evidence), key=_role_evidence_sort_key)
        ),
        querydsl_evidence=tuple(
            sorted(set(querydsl_evidence), key=_querydsl_evidence_sort_key)
        ),
    ), tuple(warnings)


def _target_is_repository_like(
    target: _TypeHeader,
    traversals: dict[tuple[str, Path, int], _TraversalResult],
    role_index: dict[tuple[str, Path, int], tuple[RoleEvidence, ...]],
) -> bool:
    traversal = traversals.get(target.key)
    return bool(
        _is_repository_name(target.type_info.name)
        or target.key in role_index
        or (traversal and traversal.bases)
        or _has_repository_annotation(target)[0]
    )


def _direct_project_targets(
    header: _TypeHeader,
    indexes: tuple[
        dict[str, tuple[_TypeHeader, ...]],
        dict[tuple[str | None, str], tuple[_TypeHeader, ...]],
    ],
) -> tuple[_TypeHeader, ...]:
    targets: set[_TypeHeader] = set()
    for reference in header.extends + header.implements:
        target, _ = _resolve_project_type(
            reference.expression.name,
            header,
            indexes,
        )
        if target is not None:
            targets.add(target)
    return tuple(sorted(targets, key=_header_sort_key))


def _select_repository_types(
    type_info: JavaTopLevelTypeInfo,
    bases: tuple[_ResolvedBase, ...],
    type_parameters: tuple[str, ...],
) -> tuple[str | None, str | None, tuple[str, ...]]:
    warnings: list[str] = []
    domain_candidates: list[tuple[int, str, str]] = []
    id_candidates: list[tuple[int, str, str]] = []
    missing_domain_base = False
    missing_id_base = False

    for base in bases:
        priority = _SPRING_DATA_TYPES[base.canonical_name]
        if base.canonical_name in _DOMAIN_AND_ID_TYPES:
            if len(base.arguments) >= 1:
                domain = _render_resolved_argument(
                    base.arguments[0], type_parameters
                )
                if domain is not None:
                    domain_candidates.append(
                        (priority, domain, base.canonical_name)
                    )
                else:
                    missing_domain_base = True
            else:
                missing_domain_base = True
            if len(base.arguments) >= 2:
                id_type = _render_resolved_argument(
                    base.arguments[1], type_parameters
                )
                if id_type is not None:
                    id_candidates.append(
                        (priority, id_type, base.canonical_name)
                    )
                else:
                    missing_id_base = True
            else:
                missing_id_base = True
        elif base.canonical_name in _DOMAIN_ONLY_TYPES:
            if base.arguments:
                domain = _render_resolved_argument(
                    base.arguments[0], type_parameters
                )
                if domain is not None:
                    domain_candidates.append(
                        (priority, domain, base.canonical_name)
                    )
                else:
                    missing_domain_base = True
            else:
                missing_domain_base = True

    domain_type, domain_conflict = _select_type_candidate(domain_candidates)
    id_type, id_conflict = _select_type_candidate(id_candidates)
    if domain_conflict:
        warnings.append(
            "Conflicting repository domain types were found for "
            f"{type_info.qualified_name}; selected {domain_type}: "
            f"{', '.join(sorted({item[1] for item in domain_candidates}))}."
        )
    if id_conflict:
        warnings.append(
            "Conflicting repository ID types were found for "
            f"{type_info.qualified_name}; selected {id_type}: "
            f"{', '.join(sorted({item[1] for item in id_candidates}))}."
        )
    if domain_type is None and missing_domain_base:
        warnings.append(
            "Could not resolve a repository domain type for "
            f"{type_info.qualified_name}."
        )
    if id_type is None and missing_id_base:
        warnings.append(
            "Could not resolve a repository ID type for "
            f"{type_info.qualified_name}."
        )
    return domain_type, id_type, tuple(warnings)


def _select_type_candidate(
    candidates: list[tuple[int, str, str]],
) -> tuple[str | None, bool]:
    if not candidates:
        return None, False
    ordered = sorted(candidates, key=lambda item: (item[0], item[1], item[2]))
    values = {item[1] for item in ordered}
    return ordered[0][1], len(values) > 1


def _querydsl_evidence(
    header: _TypeHeader,
    traversal: _TraversalResult,
) -> tuple[QueryDslEvidence, ...]:
    evidence: set[QueryDslEvidence] = set()
    type_id = header.type_info.qualified_name
    has_jpa_query_factory_import = False
    for base in traversal.bases:
        if base.canonical_name == _QUERYDSL_PREDICATE_EXECUTOR:
            evidence.add(
                QueryDslEvidence(
                    kind=QueryDslEvidenceKind.PREDICATE_EXECUTOR,
                    value=_resolved_base_value(base),
                    declaring_type_id=type_id,
                    source_file=base.source_file,
                    declaration_line=base.declaration_line,
                )
            )
        elif base.canonical_name == _QUERYDSL_REPOSITORY_SUPPORT:
            evidence.add(
                QueryDslEvidence(
                    kind=QueryDslEvidenceKind.REPOSITORY_SUPPORT,
                    value=base.canonical_name,
                    declaring_type_id=type_id,
                    source_file=base.source_file,
                    declaration_line=base.declaration_line,
                )
            )

    for imported in header.file_facts.imports:
        if imported.is_static or imported.is_wildcard:
            continue
        simple_name = imported.name.rsplit(".", maxsplit=1)[-1]
        if _Q_TYPE_PATTERN.fullmatch(simple_name):
            evidence.add(
                QueryDslEvidence(
                    kind=QueryDslEvidenceKind.Q_TYPE_IMPORT,
                    value=imported.name,
                    declaring_type_id=type_id,
                    source_file=header.type_info.source_file,
                    declaration_line=imported.declaration_line,
                )
            )
        if imported.name == _JPA_QUERY_FACTORY:
            has_jpa_query_factory_import = True
            evidence.add(
                QueryDslEvidence(
                    kind=QueryDslEvidenceKind.JPA_QUERY_FACTORY_IMPORT,
                    value=imported.name,
                    declaring_type_id=type_id,
                    source_file=header.type_info.source_file,
                    declaration_line=imported.declaration_line,
                )
            )

    for index, token in enumerate(header.body_tokens):
        identifier = token.value
        line = token.line
        if not _is_identifier(identifier):
            continue
        if (
            _Q_TYPE_PATTERN.fullmatch(identifier)
            and identifier != header.type_info.name
        ):
            evidence.add(
                QueryDslEvidence(
                    kind=QueryDslEvidenceKind.Q_TYPE_USAGE,
                    value=identifier,
                    declaring_type_id=type_id,
                    source_file=header.type_info.source_file,
                    declaration_line=line,
                )
            )
        elif identifier == "JPAQueryFactory" and (
            has_jpa_query_factory_import
            or _has_qualified_name_before(
                header.body_tokens,
                index,
                _JPA_QUERY_FACTORY,
            )
        ):
            evidence.add(
                QueryDslEvidence(
                    kind=QueryDslEvidenceKind.JPA_QUERY_FACTORY_USAGE,
                    value=identifier,
                    declaring_type_id=type_id,
                    source_file=header.type_info.source_file,
                    declaration_line=line,
                )
            )
    return tuple(sorted(evidence, key=_querydsl_evidence_sort_key))


def _repository_annotation_evidence(
    header: _TypeHeader,
) -> tuple[tuple[RepositoryEvidence, ...], tuple[str, ...]]:
    present, warnings = _has_repository_annotation(header)
    if not present:
        return (), warnings
    annotations = tuple(
        annotation
        for annotation in header.type_info.annotations
        if annotation.name == _REPOSITORY_ANNOTATION
        or annotation.name == "Repository"
    )
    return tuple(
        RepositoryEvidence(
            kind=RepositoryEvidenceKind.REPOSITORY_ANNOTATION,
            value=_REPOSITORY_ANNOTATION,
            source_file=header.type_info.source_file,
            declaration_line=annotation.declaration_line,
        )
        for annotation in annotations
    ), warnings


def _has_repository_annotation(
    header: _TypeHeader,
) -> tuple[bool, tuple[str, ...]]:
    warnings: list[str] = []
    present = False
    for annotation in header.type_info.annotations:
        if annotation.name == _REPOSITORY_ANNOTATION:
            present = True
        elif annotation.name == "Repository":
            canonical, warning = _resolve_annotation_import(
                annotation.name,
                header.file_facts.imports,
            )
            if canonical == _REPOSITORY_ANNOTATION:
                present = True
            elif warning is not None:
                warnings.append(
                    f"{warning} on type {header.type_info.qualified_name}."
                )
    return present, tuple(warnings)


def _resolve_annotation_import(
    name: str,
    imports: tuple[JavaImportInfo, ...],
) -> tuple[str | None, str | None]:
    exact_imports = sorted(
        {
            item.name
            for item in imports
            if not item.is_static
            and not item.is_wildcard
            and item.name.rsplit(".", maxsplit=1)[-1] == name
        }
    )
    if exact_imports == [_REPOSITORY_ANNOTATION]:
        return _REPOSITORY_ANNOTATION, None
    if len(exact_imports) > 1:
        return None, (
            f"Ambiguous exact imports for Repository annotation: "
            f"{', '.join(exact_imports)}"
        )
    return None, (
        "Could not resolve Repository annotation without its exact import"
    )


def _build_relations(
    repositories: list[RepositoryTypeInfo],
    headers: list[_TypeHeader],
    indexes: tuple[
        dict[str, tuple[_TypeHeader, ...]],
        dict[tuple[str | None, str], tuple[_TypeHeader, ...]],
    ],
) -> tuple[tuple[RepositoryRelation, ...], tuple[str, ...]]:
    repository_keys = {
        (item.type_id, item.source_file, item.declaration_line): item
        for item in repositories
    }
    repository_ids = {item.type_id for item in repositories}
    relations: dict[tuple[str, str], set[RepositoryRelationKind]] = {}
    warnings: list[str] = []

    for header in headers:
        implementation_key = header.key
        implementation = repository_keys.get(implementation_key)
        if (
            implementation is None
            or implementation.category is not RepositoryCategory.IMPLEMENTATION
        ):
            continue
        for reference in header.implements:
            target, warning = _resolve_project_type(
                reference.expression.name,
                header,
                indexes,
            )
            if warning is not None:
                warnings.append(
                    f"{warning} while connecting repository implementation "
                    f"{implementation.type_id}."
                )
            if target is not None and target.type_info.qualified_name in repository_ids:
                relations.setdefault(
                    (target.type_info.qualified_name, implementation.type_id), set()
                ).add(RepositoryRelationKind.DIRECT_IMPLEMENTATION)

        if header.type_info.name.endswith("Impl"):
            interface_name = header.type_info.name.removesuffix("Impl")
            target, warning = _resolve_project_type(
                interface_name,
                header,
                indexes,
            )
            if warning is not None:
                warnings.append(
                    f"{warning} while applying repository implementation "
                    f"naming for {implementation.type_id}."
                )
            if (
                target is not None
                and target.type_info.kind is JavaTypeKind.INTERFACE
                and target.type_info.qualified_name in repository_ids
            ):
                relations.setdefault(
                    (target.type_info.qualified_name, implementation.type_id), set()
                ).add(RepositoryRelationKind.NAMING_CONVENTION)

    result: list[RepositoryRelation] = []
    for (interface_id, implementation_id), kinds in sorted(relations.items()):
        implementations = sorted(
            (
                item
                for item in repositories
                if item.type_id == implementation_id
            ),
            key=_repository_sort_key,
        )
        implementation = implementations[0]
        if len(implementations) > 1:
            warnings.append(
                "Repository relation provenance is ambiguous for duplicate "
                f"implementation type ID {implementation_id}; selected "
                f"{implementation.source_file.as_posix()}:"
                f"{implementation.declaration_line}."
            )
        result.append(
            RepositoryRelation(
                relation_id=f"{interface_id} -> {implementation_id}",
                interface_type_id=interface_id,
                implementation_type_id=implementation_id,
                kinds=tuple(sorted(kinds, key=lambda item: item.value)),
                source_file=implementation.source_file,
                declaration_line=implementation.declaration_line,
            )
        )
    return tuple(result), _stable_unique(warnings)


def _preserve_repository_duplicates(
    repositories: list[RepositoryTypeInfo],
) -> tuple[list[RepositoryTypeInfo], tuple[str, ...]]:
    locations: dict[str, set[tuple[Path, int]]] = {}
    for repository in repositories:
        locations.setdefault(repository.type_id, set()).add(
            (repository.source_file, repository.declaration_line)
        )
    warnings = tuple(
        "Duplicate repository stable type ID was preserved with separate "
        f"provenance: {type_id}."
        for type_id, declarations in sorted(locations.items())
        if len(declarations) > 1
    )
    return repositories, warnings


def _build_repository_role_index(
    roles: RoleAnalysis,
) -> dict[tuple[str, Path, int], tuple[RoleEvidence, ...]]:
    index: dict[tuple[str, Path, int], set[RoleEvidence]] = {}
    for type_role in roles.types:
        if SemanticRole.REPOSITORY not in type_role.roles:
            continue
        key = (
            type_role.type_id,
            type_role.source_file,
            type_role.declaration_line,
        )
        index.setdefault(key, set()).update(
            evidence
            for evidence in type_role.evidence
            if evidence.role is SemanticRole.REPOSITORY
        )
    return {
        key: tuple(sorted(value, key=_role_evidence_sort_key))
        for key, value in index.items()
    }


def _substitute_expression(
    expression: _TypeExpression,
    substitutions: dict[str, _TypeExpression],
) -> _TypeExpression:
    if expression.name in substitutions and not expression.arguments:
        return substitutions[expression.name]
    return _TypeExpression(
        name=expression.name,
        arguments=tuple(
            _substitute_expression(argument, substitutions)
            for argument in expression.arguments
        ),
        unresolved=expression.unresolved,
    )


def _render_resolved_argument(
    expression: _TypeExpression,
    unresolved_parameters: tuple[str, ...],
) -> str | None:
    if expression.unresolved or expression.name in unresolved_parameters:
        return None
    if not expression.name or expression.name == "?":
        return None
    if not expression.arguments:
        return expression.name
    rendered_arguments = tuple(
        _render_resolved_argument(argument, unresolved_parameters)
        for argument in expression.arguments
    )
    if any(argument is None for argument in rendered_arguments):
        return None
    return f"{expression.name}<{', '.join(rendered_arguments)}>"


def _resolved_base_value(base: _ResolvedBase) -> str:
    if not base.arguments:
        return base.canonical_name
    rendered = ", ".join(_render_expression(item) for item in base.arguments)
    return f"{base.canonical_name}<{rendered}>"


def _render_expression(expression: _TypeExpression) -> str:
    if not expression.arguments:
        return expression.name
    return (
        f"{expression.name}<"
        f"{', '.join(_render_expression(item) for item in expression.arguments)}>"
    )


def _is_repository_name(name: str) -> bool:
    return name.endswith(("Repository", "RepositoryCustom", "QueryRepository"))


def _is_repository_implementation_name(name: str) -> bool:
    return name.endswith("Impl") and (
        "Repository" in name or "QueryRepository" in name
    )


def _find_matching_symbol(
    tokens: tuple[_Token, ...],
    opening_index: int,
    opening: str,
    closing: str,
    limit: int | None = None,
) -> int | None:
    depth = 0
    end = len(tokens) if limit is None else min(limit, len(tokens))
    for index in range(opening_index, end):
        if tokens[index].value == opening:
            depth += 1
        elif tokens[index].value == closing:
            depth -= 1
            if depth == 0:
                return index
    return None


def _has_qualified_name_before(
    tokens: tuple[_Token, ...],
    identifier_index: int,
    qualified_name: str,
) -> bool:
    parts = qualified_name.split(".")
    expected: list[str] = []
    for index, part in enumerate(parts):
        if index:
            expected.append(".")
        expected.append(part)
    start = identifier_index - len(expected) + 1
    if start < 0:
        return False
    return [item.value for item in tokens[start : identifier_index + 1]] == expected


def _is_identifier(value: str) -> bool:
    return _IDENTIFIER_PATTERN.fullmatch(value) is not None


def _stable_unique(values: list[str]) -> tuple[str, ...]:
    return tuple(dict.fromkeys(values))


def _file_sort_key(file_facts: JavaFileFacts) -> str:
    return file_facts.source_file.as_posix()


def _header_sort_key(header: _TypeHeader) -> tuple[str, str, int]:
    return (
        header.type_info.qualified_name,
        header.type_info.source_file.as_posix(),
        header.type_info.declaration_line,
    )


def _repository_sort_key(
    repository: RepositoryTypeInfo,
) -> tuple[str, str, int, str]:
    return (
        repository.type_id,
        repository.source_file.as_posix(),
        repository.declaration_line,
        repository.category.value,
    )


def _repository_evidence_sort_key(
    evidence: RepositoryEvidence,
) -> tuple[str, str, str, int]:
    return (
        evidence.kind.value,
        evidence.value,
        evidence.source_file.as_posix(),
        evidence.declaration_line,
    )


def _querydsl_evidence_sort_key(
    evidence: QueryDslEvidence,
) -> tuple[str, str, str, int, str]:
    return (
        evidence.declaring_type_id,
        evidence.kind.value,
        evidence.source_file.as_posix(),
        evidence.declaration_line,
        evidence.value,
    )


def _role_evidence_sort_key(
    evidence: RoleEvidence,
) -> tuple[str, str, str, str, int]:
    return (
        evidence.role.value,
        evidence.strength.value,
        evidence.kind.value,
        evidence.source_file.as_posix(),
        evidence.declaration_line,
    )
