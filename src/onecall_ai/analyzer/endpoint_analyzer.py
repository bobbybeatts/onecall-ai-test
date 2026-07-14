from __future__ import annotations

from bisect import bisect_right
from dataclasses import dataclass
from pathlib import Path

from onecall_ai.analyzer.models import (
    ApiEndpointInfo,
    EndpointAnalysis,
    EndpointAnnotationEvidence,
    EndpointAnnotationResolution,
    EndpointMappingScope,
    HttpMethod,
    JavaFileAnalysisStatus,
    JavaFileFacts,
    JavaImportInfo,
    JavaSourceFacts,
    JavaTopLevelTypeInfo,
    JavaTypeKind,
    RoleAnalysis,
    RoleEvidence,
    SemanticRole,
)

_MAPPING_PACKAGE = "org.springframework.web.bind.annotation"
_ANNOTATION_METHODS = {
    f"{_MAPPING_PACKAGE}.RequestMapping": None,
    f"{_MAPPING_PACKAGE}.GetMapping": HttpMethod.GET,
    f"{_MAPPING_PACKAGE}.PostMapping": HttpMethod.POST,
    f"{_MAPPING_PACKAGE}.PutMapping": HttpMethod.PUT,
    f"{_MAPPING_PACKAGE}.PatchMapping": HttpMethod.PATCH,
    f"{_MAPPING_PACKAGE}.DeleteMapping": HttpMethod.DELETE,
}
_REQUEST_MAPPING = f"{_MAPPING_PACKAGE}.RequestMapping"
_SUPPORTED_SIMPLE_ANNOTATIONS = frozenset(
    name.rsplit(".", maxsplit=1)[-1] for name in _ANNOTATION_METHODS
)
_TYPE_KEYWORDS = {
    JavaTypeKind.CLASS: "class",
    JavaTypeKind.INTERFACE: "interface",
    JavaTypeKind.ENUM: "enum",
    JavaTypeKind.RECORD: "record",
    JavaTypeKind.ANNOTATION: "interface",
}
_HTTP_METHOD_ORDER = {method: index for index, method in enumerate(HttpMethod)}


@dataclass(frozen=True)
class _Token:
    kind: str
    value: str
    start: int
    end: int


@dataclass(frozen=True)
class _Issue:
    position: int
    message: str


@dataclass(frozen=True)
class _AnnotationCall:
    name: str
    arguments: tuple[_Token, ...]
    declaration_line: int
    position: int
    start_index: int
    end_index: int


@dataclass(frozen=True)
class _ResolvedAnnotation:
    canonical_name: str
    resolution: EndpointAnnotationResolution
    call: _AnnotationCall


@dataclass(frozen=True)
class _Mapping:
    paths: tuple[str, ...]
    methods: tuple[HttpMethod, ...]
    evidence: EndpointAnnotationEvidence
    position: int


@dataclass(frozen=True)
class _Handler:
    method_name: str
    declaration_line: int
    mappings: tuple[_Mapping, ...]
    position: int


@dataclass(frozen=True)
class _TypeBody:
    type_info: JavaTopLevelTypeInfo
    opening_index: int
    closing_index: int
    type_annotations: tuple[_AnnotationCall, ...]


def analyze_api_endpoints(
    source_facts: JavaSourceFacts,
    roles: RoleAnalysis,
) -> EndpointAnalysis:
    endpoints: list[ApiEndpointInfo] = []
    warnings: list[str] = []
    partial_files = 0
    skipped_files = 0
    controller_evidence = _build_controller_evidence_index(roles)

    for file_facts in sorted(source_facts.files, key=_file_sort_key):
        if file_facts.status is JavaFileAnalysisStatus.PARTIAL:
            partial_files += 1
        elif file_facts.status is JavaFileAnalysisStatus.SKIPPED:
            skipped_files += 1
            continue

        if not file_facts.top_level_types:
            continue

        file_endpoints, file_warnings = _analyze_file(
            file_facts,
            controller_evidence,
        )
        endpoints.extend(file_endpoints)
        warnings.extend(file_warnings)

    endpoints, duplicate_warnings = _merge_duplicate_endpoints(endpoints)
    warnings.extend(duplicate_warnings)
    warnings.extend(_route_collision_warnings(endpoints))

    if partial_files or skipped_files:
        warnings.append(
            "API endpoint analysis coverage is incomplete: "
            f"{partial_files} partial file(s), {skipped_files} skipped file(s)."
        )

    return EndpointAnalysis(
        endpoints=tuple(sorted(endpoints, key=_endpoint_sort_key)),
        warnings=tuple(warnings),
    )


def _analyze_file(
    file_facts: JavaFileFacts,
    controller_evidence: dict[
        tuple[str, Path, int], tuple[RoleEvidence, ...]
    ],
) -> tuple[list[ApiEndpointInfo], tuple[str, ...]]:
    source_file = file_facts.source_file
    try:
        content = source_file.read_text(encoding="utf-8-sig")
    except (OSError, UnicodeError):
        return [], (
            "Could not read Java source file for API endpoint analysis: "
            f"{source_file.as_posix()}.",
        )

    tokens, lexical_issues, line_starts = _tokenize(content, source_file)
    depth_before, depth_issues = _code_brace_depths(tokens, source_file, line_starts)
    issues = list(lexical_issues) + list(depth_issues)
    type_bodies, type_issues = _find_type_bodies(
        tokens,
        depth_before,
        file_facts.top_level_types,
        source_file,
        line_starts,
    )
    issues.extend(type_issues)
    endpoints: list[ApiEndpointInfo] = []

    for type_body in type_bodies:
        type_mappings, mapping_issues = _resolve_mappings(
            type_body.type_annotations,
            file_facts.imports,
            EndpointMappingScope.TYPE,
            source_file,
        )
        issues.extend(mapping_issues)
        type_mappings = tuple(
            mapping
            for mapping in type_mappings
            if mapping.evidence.annotation_name == _REQUEST_MAPPING
        )
        handlers, handler_issues = _find_handlers(
            tokens,
            depth_before,
            type_body,
            file_facts.imports,
            source_file,
            line_starts,
        )
        issues.extend(handler_issues)
        endpoints.extend(
            _build_type_endpoints(
                type_body.type_info,
                type_mappings,
                handlers,
                controller_evidence.get(
                    (
                        type_body.type_info.qualified_name,
                        type_body.type_info.source_file,
                        type_body.type_info.declaration_line,
                    ),
                    (),
                ),
                issues,
            )
        )

    ordered_issues = sorted(issues, key=lambda item: (item.position, item.message))
    return endpoints, tuple(issue.message for issue in ordered_issues)


def _tokenize(
    content: str,
    source_file: Path,
) -> tuple[tuple[_Token, ...], tuple[_Issue, ...], tuple[int, ...]]:
    tokens: list[_Token] = []
    issues: list[_Issue] = []
    line_starts = tuple(
        [0] + [index + 1 for index, char in enumerate(content) if char == "\n"]
    )
    index = 0

    while index < len(content):
        char = content[index]
        if char.isspace():
            index += 1
            continue
        if content.startswith("//", index):
            newline = content.find("\n", index + 2)
            index = len(content) if newline < 0 else newline + 1
            continue
        if content.startswith("/*", index):
            closing = content.find("*/", index + 2)
            if closing < 0:
                issues.append(
                    _Issue(
                        index,
                        "Unterminated block comment during API endpoint analysis: "
                        f"{source_file.as_posix()}:{_line_number(line_starts, index)}.",
                    )
                )
                break
            index = closing + 2
            continue
        if content.startswith('\"\"\"', index):
            closing = content.find('\"\"\"', index + 3)
            if closing < 0:
                issues.append(
                    _Issue(
                        index,
                        "Unterminated text block during API endpoint analysis: "
                        f"{source_file.as_posix()}:{_line_number(line_starts, index)}.",
                    )
                )
                break
            tokens.append(_Token("text_block", "", index, closing + 3))
            index = closing + 3
            continue
        if char == '"':
            token, index, issue = _read_string(
                content,
                index,
                source_file,
                line_starts,
            )
            if token is not None:
                tokens.append(token)
            if issue is not None:
                issues.append(issue)
            continue
        if char == "'":
            index, issue = _skip_character_literal(
                content,
                index,
                source_file,
                line_starts,
            )
            if issue is not None:
                issues.append(issue)
            continue
        if char.isalpha() or char in "_$":
            end = index + 1
            while end < len(content) and (
                content[end].isalnum() or content[end] in "_$"
            ):
                end += 1
            tokens.append(_Token("identifier", content[index:end], index, end))
            index = end
            continue

        tokens.append(_Token("symbol", char, index, index + 1))
        index += 1

    return tuple(tokens), tuple(issues), line_starts


def _read_string(
    content: str,
    start: int,
    source_file: Path,
    line_starts: tuple[int, ...],
) -> tuple[_Token | None, int, _Issue | None]:
    index = start + 1
    escaped = False
    while index < len(content):
        char = content[index]
        if char == "\n" and not escaped:
            break
        if char == '"' and not escaped:
            raw_value = content[start + 1 : index]
            decoded = _decode_java_string(raw_value)
            kind = "string" if decoded is not None else "invalid_string"
            return _Token(kind, decoded or "", start, index + 1), index + 1, None
        if char == "\\" and not escaped:
            escaped = True
        else:
            escaped = False
        index += 1

    issue = _Issue(
        start,
        "Unterminated string literal during API endpoint analysis: "
        f"{source_file.as_posix()}:{_line_number(line_starts, start)}.",
    )
    return None, max(index, start + 1), issue


def _decode_java_string(raw_value: str) -> str | None:
    escapes = {
        "b": "\b",
        "t": "\t",
        "n": "\n",
        "f": "\f",
        "r": "\r",
        '"': '"',
        "'": "'",
        "\\": "\\",
    }
    result: list[str] = []
    index = 0
    while index < len(raw_value):
        if raw_value[index] != "\\":
            result.append(raw_value[index])
            index += 1
            continue
        if index + 1 >= len(raw_value):
            return None
        escaped = raw_value[index + 1]
        replacement = escapes.get(escaped)
        if replacement is None:
            return None
        result.append(replacement)
        index += 2
    return "".join(result)


def _skip_character_literal(
    content: str,
    start: int,
    source_file: Path,
    line_starts: tuple[int, ...],
) -> tuple[int, _Issue | None]:
    index = start + 1
    escaped = False
    while index < len(content):
        char = content[index]
        if char == "'" and not escaped:
            return index + 1, None
        if char == "\n" and not escaped:
            break
        if char == "\\" and not escaped:
            escaped = True
        else:
            escaped = False
        index += 1
    return max(index, start + 1), _Issue(
        start,
        "Unterminated character literal during API endpoint analysis: "
        f"{source_file.as_posix()}:{_line_number(line_starts, start)}.",
    )


def _code_brace_depths(
    tokens: tuple[_Token, ...],
    source_file: Path,
    line_starts: tuple[int, ...],
) -> tuple[tuple[int, ...], tuple[_Issue, ...]]:
    depths: list[int] = []
    issues: list[_Issue] = []
    brace_stack: list[_Token] = []
    parenthesis_depth = 0
    bracket_depth = 0

    for token in tokens:
        depths.append(len(brace_stack))
        if token.value == "(":
            parenthesis_depth += 1
        elif token.value == ")":
            parenthesis_depth = max(0, parenthesis_depth - 1)
        elif token.value == "[":
            bracket_depth += 1
        elif token.value == "]":
            bracket_depth = max(0, bracket_depth - 1)
        elif token.value == "{" and parenthesis_depth == 0 and bracket_depth == 0:
            brace_stack.append(token)
        elif token.value == "}" and parenthesis_depth == 0 and bracket_depth == 0:
            if brace_stack:
                brace_stack.pop()
            else:
                issues.append(
                    _Issue(
                        token.start,
                        "Unmatched closing brace during API endpoint analysis: "
                        f"{source_file.as_posix()}:"
                        f"{_line_number(line_starts, token.start)}.",
                    )
                )

    if brace_stack:
        opening = brace_stack[0]
        issues.append(
            _Issue(
                opening.start,
                "Unclosed brace during API endpoint analysis: "
                f"{source_file.as_posix()}:"
                f"{_line_number(line_starts, opening.start)}.",
            )
        )
    return tuple(depths), tuple(issues)


def _find_type_bodies(
    tokens: tuple[_Token, ...],
    depth_before: tuple[int, ...],
    type_infos: tuple[JavaTopLevelTypeInfo, ...],
    source_file: Path,
    line_starts: tuple[int, ...],
) -> tuple[tuple[_TypeBody, ...], tuple[_Issue, ...]]:
    bodies: list[_TypeBody] = []
    issues: list[_Issue] = []
    top_level_annotations = _collect_annotations_at_depth(
        tokens,
        depth_before,
        0,
        source_file,
        line_starts,
        issues,
    )

    for type_info in sorted(type_infos, key=_type_sort_key):
        declaration_index = _find_type_declaration(
            tokens,
            depth_before,
            type_info,
            line_starts,
        )
        if declaration_index is None:
            issues.append(
                _Issue(
                    0,
                    "Could not locate known top-level type for API endpoint "
                    f"analysis: {type_info.qualified_name} in "
                    f"{source_file.as_posix()}:{type_info.declaration_line}.",
                )
            )
            continue
        opening_index = _find_type_opening_brace(
            tokens,
            depth_before,
            declaration_index,
        )
        if opening_index is None:
            issues.append(
                _Issue(
                    tokens[declaration_index].start,
                    "Could not locate body for top-level type during API "
                    f"endpoint analysis: {type_info.qualified_name}.",
                )
            )
            continue
        closing_index = _find_code_closing_brace(
            tokens,
            depth_before,
            opening_index,
        )
        if closing_index is None:
            issues.append(
                _Issue(
                    tokens[opening_index].start,
                    "Could not locate closing body brace during API endpoint "
                    f"analysis: {type_info.qualified_name}.",
                )
            )
            continue

        annotation_keys = {
            (annotation.name, annotation.declaration_line)
            for annotation in type_info.annotations
        }
        matched_annotations = tuple(
            annotation
            for annotation in top_level_annotations
            if (annotation.name, annotation.declaration_line) in annotation_keys
            and annotation.end_index <= declaration_index
        )
        bodies.append(
            _TypeBody(
                type_info=type_info,
                opening_index=opening_index,
                closing_index=closing_index,
                type_annotations=matched_annotations,
            )
        )

    return tuple(bodies), tuple(issues)


def _collect_annotations_at_depth(
    tokens: tuple[_Token, ...],
    depth_before: tuple[int, ...],
    depth: int,
    source_file: Path,
    line_starts: tuple[int, ...],
    issues: list[_Issue],
    start: int = 0,
    end: int | None = None,
) -> tuple[_AnnotationCall, ...]:
    annotations: list[_AnnotationCall] = []
    index = start
    limit = len(tokens) if end is None else end
    while index < limit:
        if depth_before[index] == depth and tokens[index].value == "@":
            annotation, issue = _parse_annotation(
                tokens,
                index,
                source_file,
                line_starts,
            )
            if annotation is not None:
                annotations.append(annotation)
                index = max(index + 1, annotation.end_index)
                continue
            if issue is not None:
                issues.append(issue)
        index += 1
    return tuple(annotations)


def _parse_annotation(
    tokens: tuple[_Token, ...],
    index: int,
    source_file: Path,
    line_starts: tuple[int, ...],
) -> tuple[_AnnotationCall | None, _Issue | None]:
    start_token = tokens[index]
    name_parts: list[str] = []
    cursor = index + 1
    expect_identifier = True
    while cursor < len(tokens):
        token = tokens[cursor]
        if expect_identifier and token.kind == "identifier":
            name_parts.append(token.value)
            expect_identifier = False
            cursor += 1
            continue
        if not expect_identifier and token.value == ".":
            expect_identifier = True
            cursor += 1
            continue
        break

    if not name_parts or expect_identifier:
        return None, _Issue(
            start_token.start,
            "Malformed annotation during API endpoint analysis: "
            f"{source_file.as_posix()}:"
            f"{_line_number(line_starts, start_token.start)}.",
        )

    arguments: tuple[_Token, ...] = ()
    end_index = cursor
    if cursor < len(tokens) and tokens[cursor].value == "(":
        closing = _find_matching_symbol(tokens, cursor, "(", ")")
        if closing is None:
            return None, _Issue(
                start_token.start,
                "Unclosed mapping annotation arguments during API endpoint "
                f"analysis: {source_file.as_posix()}:"
                f"{_line_number(line_starts, start_token.start)}.",
            )
        arguments = tokens[cursor + 1 : closing]
        end_index = closing + 1

    return (
        _AnnotationCall(
            name=".".join(name_parts),
            arguments=arguments,
            declaration_line=_line_number(line_starts, start_token.start),
            position=start_token.start,
            start_index=index,
            end_index=end_index,
        ),
        None,
    )


def _find_type_declaration(
    tokens: tuple[_Token, ...],
    depth_before: tuple[int, ...],
    type_info: JavaTopLevelTypeInfo,
    line_starts: tuple[int, ...],
) -> int | None:
    keyword = _TYPE_KEYWORDS[type_info.kind]
    for index, token in enumerate(tokens):
        if (
            depth_before[index] != 0
            or token.value != keyword
            or _line_number(line_starts, token.start)
            != type_info.declaration_line
        ):
            continue
        next_identifier = _next_identifier(tokens, index + 1)
        if next_identifier is not None and tokens[next_identifier].value == type_info.name:
            return index
    return None


def _find_type_opening_brace(
    tokens: tuple[_Token, ...],
    depth_before: tuple[int, ...],
    declaration_index: int,
) -> int | None:
    for index in range(declaration_index + 1, len(tokens)):
        if depth_before[index] != 0:
            continue
        if tokens[index].value == "{" and _is_code_opening_brace(
            depth_before,
            index,
        ):
            return index
        if tokens[index].value == ";":
            return None
    return None


def _find_code_closing_brace(
    tokens: tuple[_Token, ...],
    depth_before: tuple[int, ...],
    opening_index: int,
) -> int | None:
    opening_depth = depth_before[opening_index]
    for index in range(opening_index + 1, len(tokens)):
        if (
            tokens[index].value == "}"
            and depth_before[index] == opening_depth + 1
            and _is_code_closing_brace(depth_before, index)
        ):
            return index
    return None


def _find_handlers(
    tokens: tuple[_Token, ...],
    depth_before: tuple[int, ...],
    type_body: _TypeBody,
    imports: tuple[JavaImportInfo, ...],
    source_file: Path,
    line_starts: tuple[int, ...],
) -> tuple[tuple[_Handler, ...], tuple[_Issue, ...]]:
    handlers: list[_Handler] = []
    issues: list[_Issue] = []
    annotations = _collect_annotations_at_depth(
        tokens,
        depth_before,
        1,
        source_file,
        line_starts,
        issues,
        type_body.opening_index + 1,
        type_body.closing_index,
    )
    groups = _group_adjacent_annotations(annotations)

    for group in groups:
        mappings, mapping_issues = _resolve_mappings(
            group,
            imports,
            EndpointMappingScope.METHOD,
            source_file,
        )
        issues.extend(mapping_issues)
        if not mappings:
            continue
        method = _find_method_after_annotations(
            tokens,
            depth_before,
            group[-1].end_index,
            type_body.closing_index,
            type_body.type_info.name,
            line_starts,
        )
        if method is None:
            issues.append(
                _Issue(
                    group[0].position,
                    "Could not identify handler method for mapping annotation "
                    f"in {type_body.type_info.qualified_name} at "
                    f"{source_file.as_posix()}:"
                    f"{group[0].declaration_line}.",
                )
            )
            continue
        method_name, method_line = method
        handlers.append(
            _Handler(
                method_name=method_name,
                declaration_line=method_line,
                mappings=mappings,
                position=group[0].position,
            )
        )

    return tuple(handlers), tuple(issues)


def _group_adjacent_annotations(
    annotations: tuple[_AnnotationCall, ...],
) -> tuple[tuple[_AnnotationCall, ...], ...]:
    groups: list[list[_AnnotationCall]] = []
    for annotation in annotations:
        if not groups:
            groups.append([annotation])
            continue
        previous = groups[-1][-1]
        if previous.end_index == annotation.start_index:
            groups[-1].append(annotation)
        else:
            groups.append([annotation])
    return tuple(tuple(group) for group in groups)


def _find_method_after_annotations(
    tokens: tuple[_Token, ...],
    depth_before: tuple[int, ...],
    start: int,
    end: int,
    type_name: str,
    line_starts: tuple[int, ...],
) -> tuple[str, int] | None:
    for index in range(start, end):
        if depth_before[index] != 1:
            continue
        token = tokens[index]
        if token.value in {"=", ";", "{"}:
            return None
        if token.value != "(":
            continue
        previous = index - 1
        if previous < start or tokens[previous].kind != "identifier":
            return None
        method_name = tokens[previous].value
        if method_name == type_name:
            return None
        closing = _find_matching_symbol(tokens, index, "(", ")")
        if closing is None:
            return None
        if not _has_method_terminator(tokens, depth_before, closing + 1, end):
            return None
        return method_name, _line_number(line_starts, tokens[previous].start)
    return None


def _has_method_terminator(
    tokens: tuple[_Token, ...],
    depth_before: tuple[int, ...],
    start: int,
    end: int,
) -> bool:
    for index in range(start, end):
        if depth_before[index] != 1:
            continue
        if tokens[index].value == ";":
            return True
        if tokens[index].value == "{" and _is_code_opening_brace(
            depth_before,
            index,
        ):
            return True
        if tokens[index].value == "=":
            return False
    return False


def _resolve_mappings(
    annotations: tuple[_AnnotationCall, ...],
    imports: tuple[JavaImportInfo, ...],
    scope: EndpointMappingScope,
    source_file: Path,
) -> tuple[tuple[_Mapping, ...], tuple[_Issue, ...]]:
    mappings: list[_Mapping] = []
    issues: list[_Issue] = []
    for annotation in sorted(
        annotations,
        key=lambda item: (item.declaration_line, item.name),
    ):
        resolved, resolution_issue = _resolve_annotation(annotation, imports)
        if resolution_issue is not None:
            issues.append(_Issue(annotation.position, resolution_issue))
        if resolved is None:
            continue
        mapping, mapping_issues = _parse_mapping(
            resolved,
            scope,
            source_file,
        )
        issues.extend(mapping_issues)
        if mapping is not None:
            mappings.append(mapping)
    return tuple(mappings), tuple(issues)


def _resolve_annotation(
    annotation: _AnnotationCall,
    imports: tuple[JavaImportInfo, ...],
) -> tuple[_ResolvedAnnotation | None, str | None]:
    if annotation.name in _ANNOTATION_METHODS:
        return (
            _ResolvedAnnotation(
                annotation.name,
                EndpointAnnotationResolution.QUALIFIED,
                annotation,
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
        return None, (
            f"Ambiguous mapping annotation imports for @{annotation.name}: "
            f"{', '.join(matching_imports)}."
        )
    if matching_imports:
        canonical_name = matching_imports[0]
        if canonical_name not in _ANNOTATION_METHODS:
            return None, None
        return (
            _ResolvedAnnotation(
                canonical_name,
                EndpointAnnotationResolution.IMPORTED,
                annotation,
            ),
            None,
        )
    if annotation.name in _SUPPORTED_SIMPLE_ANNOTATIONS:
        return None, (
            f"Could not resolve supported mapping annotation "
            f"@{annotation.name} without an exact import."
        )
    return None, None


def _parse_mapping(
    annotation: _ResolvedAnnotation,
    scope: EndpointMappingScope,
    source_file: Path,
) -> tuple[_Mapping | None, tuple[_Issue, ...]]:
    issues: list[_Issue] = []
    attributes = _parse_annotation_attributes(annotation.call.arguments)
    path_declared = False
    paths: list[str] = []

    for name, value_tokens in attributes:
        if name not in {None, "value", "path"}:
            continue
        path_declared = True
        values, valid = _parse_path_values(value_tokens)
        paths.extend(values)
        if not valid:
            issues.append(
                _Issue(
                    annotation.call.position,
                    "Could not fully resolve literal path values for "
                    f"@{annotation.call.name} at {source_file.as_posix()}:"
                    f"{annotation.call.declaration_line}.",
                )
            )

    if not path_declared:
        paths = [""]
    normalized_paths = tuple(sorted({_normalize_path(path) for path in paths}))

    fixed_method = _ANNOTATION_METHODS[annotation.canonical_name]
    if fixed_method is not None:
        methods = (fixed_method,)
    else:
        method_attributes = [
            value_tokens
            for name, value_tokens in attributes
            if name == "method"
        ]
        if not method_attributes:
            methods = (HttpMethod.ANY,)
        else:
            resolved_methods: set[HttpMethod] = set()
            all_valid = True
            for value_tokens in method_attributes:
                values, valid = _parse_http_methods(value_tokens)
                resolved_methods.update(values)
                all_valid = all_valid and valid
            methods = tuple(sorted(resolved_methods, key=_http_method_sort_key))
            if not all_valid:
                issues.append(
                    _Issue(
                        annotation.call.position,
                        "Could not fully resolve HTTP methods for "
                        f"@{annotation.call.name} at {source_file.as_posix()}:"
                        f"{annotation.call.declaration_line}.",
                    )
                )

    if not normalized_paths or not methods:
        return None, tuple(issues)

    evidence = EndpointAnnotationEvidence(
        annotation_name=annotation.canonical_name,
        resolution=annotation.resolution,
        scope=scope,
        source_file=source_file,
        declaration_line=annotation.call.declaration_line,
    )
    return (
        _Mapping(
            paths=normalized_paths,
            methods=methods,
            evidence=evidence,
            position=annotation.call.position,
        ),
        tuple(issues),
    )


def _parse_annotation_attributes(
    tokens: tuple[_Token, ...],
) -> tuple[tuple[str | None, tuple[_Token, ...]], ...]:
    if not tokens:
        return ()
    attributes: list[tuple[str | None, tuple[_Token, ...]]] = []
    for segment in _split_top_level(tokens, ","):
        if not segment:
            continue
        equals_index = _find_top_level_value(segment, "=")
        if (
            equals_index is not None
            and equals_index == 1
            and segment[0].kind == "identifier"
        ):
            attributes.append(
                (segment[0].value, segment[equals_index + 1 :])
            )
        else:
            attributes.append((None, segment))
    return tuple(attributes)


def _parse_path_values(
    tokens: tuple[_Token, ...],
) -> tuple[tuple[str, ...], bool]:
    items = _expression_items(tokens)
    values: list[str] = []
    valid = True
    for item in items:
        if len(item) != 1 or item[0].kind != "string":
            valid = False
            continue
        value = item[0].value
        if "${" in value or "#{" in value:
            valid = False
            continue
        values.append(value)
    return tuple(values), valid


def _parse_http_methods(
    tokens: tuple[_Token, ...],
) -> tuple[tuple[HttpMethod, ...], bool]:
    methods: list[HttpMethod] = []
    valid = True
    for item in _expression_items(tokens):
        parts = _dotted_identifier_parts(item)
        if parts is None:
            valid = False
            continue
        if len(parts) < 2 or parts[-2] != "RequestMethod":
            valid = False
            continue
        try:
            method = HttpMethod(parts[-1])
        except ValueError:
            valid = False
            continue
        if method is HttpMethod.ANY:
            valid = False
            continue
        methods.append(method)
    return tuple(methods), valid


def _dotted_identifier_parts(
    tokens: tuple[_Token, ...],
) -> tuple[str, ...] | None:
    parts: list[str] = []
    expect_identifier = True
    for token in tokens:
        if expect_identifier:
            if token.kind != "identifier":
                return None
            parts.append(token.value)
        elif token.value != ".":
            return None
        expect_identifier = not expect_identifier
    if expect_identifier or not parts:
        return None
    return tuple(parts)


def _expression_items(
    tokens: tuple[_Token, ...],
) -> tuple[tuple[_Token, ...], ...]:
    if len(tokens) >= 2 and tokens[0].value == "{" and tokens[-1].value == "}":
        return _split_top_level(tokens[1:-1], ",")
    return (tokens,)


def _split_top_level(
    tokens: tuple[_Token, ...],
    separator: str,
) -> tuple[tuple[_Token, ...], ...]:
    parts: list[tuple[_Token, ...]] = []
    start = 0
    parentheses = braces = brackets = 0
    for index, token in enumerate(tokens):
        if token.value == "(":
            parentheses += 1
        elif token.value == ")":
            parentheses = max(0, parentheses - 1)
        elif token.value == "{":
            braces += 1
        elif token.value == "}":
            braces = max(0, braces - 1)
        elif token.value == "[":
            brackets += 1
        elif token.value == "]":
            brackets = max(0, brackets - 1)
        elif (
            token.value == separator
            and parentheses == 0
            and braces == 0
            and brackets == 0
        ):
            parts.append(tokens[start:index])
            start = index + 1
    parts.append(tokens[start:])
    return tuple(parts)


def _find_top_level_value(
    tokens: tuple[_Token, ...],
    value: str,
) -> int | None:
    parentheses = braces = brackets = 0
    for index, token in enumerate(tokens):
        if token.value == "(":
            parentheses += 1
        elif token.value == ")":
            parentheses = max(0, parentheses - 1)
        elif token.value == "{":
            braces += 1
        elif token.value == "}":
            braces = max(0, braces - 1)
        elif token.value == "[":
            brackets += 1
        elif token.value == "]":
            brackets = max(0, brackets - 1)
        elif (
            token.value == value
            and parentheses == 0
            and braces == 0
            and brackets == 0
        ):
            return index
    return None


def _build_type_endpoints(
    type_info: JavaTopLevelTypeInfo,
    type_mappings: tuple[_Mapping, ...],
    handlers: tuple[_Handler, ...],
    controller_evidence: tuple[RoleEvidence, ...],
    issues: list[_Issue],
) -> list[ApiEndpointInfo]:
    implicit_type_mapping = _Mapping(
        paths=("/",),
        methods=(HttpMethod.ANY,),
        evidence=EndpointAnnotationEvidence(
            annotation_name="",
            resolution=EndpointAnnotationResolution.IMPORTED,
            scope=EndpointMappingScope.TYPE,
            source_file=type_info.source_file,
            declaration_line=type_info.declaration_line,
        ),
        position=0,
    )
    bases = type_mappings or (implicit_type_mapping,)
    endpoints: list[ApiEndpointInfo] = []

    for handler in handlers:
        handler_method_id = (
            f"{type_info.qualified_name}#{handler.method_name}"
            f"@{handler.declaration_line}"
        )
        for base in bases:
            for method_mapping in handler.mappings:
                methods = _combine_http_methods(base.methods, method_mapping.methods)
                if not methods:
                    issues.append(
                        _Issue(
                            method_mapping.position,
                            "Type and method mapping HTTP methods do not "
                            f"overlap for {handler_method_id}.",
                        )
                    )
                    continue
                evidence = tuple(
                    sorted(
                        {
                            item
                            for item in (base.evidence, method_mapping.evidence)
                            if item.annotation_name
                        },
                        key=_mapping_evidence_sort_key,
                    )
                )
                for path in sorted(
                    {
                        _join_paths(base_path, method_path)
                        for base_path in base.paths
                        for method_path in method_mapping.paths
                    }
                ):
                    for http_method in methods:
                        endpoint_id = (
                            f"{http_method.value} {path} {handler_method_id}"
                        )
                        endpoints.append(
                            ApiEndpointInfo(
                                endpoint_id=endpoint_id,
                                http_method=http_method,
                                path=path,
                                declaring_type_id=type_info.qualified_name,
                                handler_method_id=handler_method_id,
                                method_name=handler.method_name,
                                source_file=type_info.source_file,
                                declaration_line=handler.declaration_line,
                                mapping_evidence=evidence,
                                controller_evidence=controller_evidence,
                            )
                        )
    return endpoints


def _combine_http_methods(
    type_methods: tuple[HttpMethod, ...],
    method_methods: tuple[HttpMethod, ...],
) -> tuple[HttpMethod, ...]:
    if HttpMethod.ANY in type_methods:
        return method_methods
    if HttpMethod.ANY in method_methods:
        return type_methods
    return tuple(
        sorted(set(type_methods) & set(method_methods), key=_http_method_sort_key)
    )


def _normalize_path(path: str) -> str:
    segments = [segment for segment in path.split("/") if segment]
    return "/" + "/".join(segments) if segments else "/"


def _join_paths(base_path: str, method_path: str) -> str:
    return _normalize_path(
        "/".join((base_path.strip("/"), method_path.strip("/")))
    )


def _merge_duplicate_endpoints(
    endpoints: list[ApiEndpointInfo],
) -> tuple[list[ApiEndpointInfo], tuple[str, ...]]:
    merged: dict[str, ApiEndpointInfo] = {}
    duplicate_ids: set[str] = set()
    for endpoint in sorted(endpoints, key=_endpoint_sort_key):
        existing = merged.get(endpoint.endpoint_id)
        if existing is None:
            merged[endpoint.endpoint_id] = endpoint
            continue
        duplicate_ids.add(endpoint.endpoint_id)
        merged[endpoint.endpoint_id] = ApiEndpointInfo(
            endpoint_id=existing.endpoint_id,
            http_method=existing.http_method,
            path=existing.path,
            declaring_type_id=existing.declaring_type_id,
            handler_method_id=existing.handler_method_id,
            method_name=existing.method_name,
            source_file=existing.source_file,
            declaration_line=existing.declaration_line,
            mapping_evidence=tuple(
                sorted(
                    set(existing.mapping_evidence + endpoint.mapping_evidence),
                    key=_mapping_evidence_sort_key,
                )
            ),
            controller_evidence=tuple(
                sorted(
                    set(existing.controller_evidence + endpoint.controller_evidence),
                    key=_role_evidence_sort_key,
                )
            ),
        )
    warnings = tuple(
        f"Duplicate endpoint declaration was merged: {endpoint_id}."
        for endpoint_id in sorted(duplicate_ids)
    )
    return list(merged.values()), warnings


def _route_collision_warnings(
    endpoints: list[ApiEndpointInfo],
) -> tuple[str, ...]:
    routes: dict[tuple[str, HttpMethod, str], set[str]] = {}
    for endpoint in endpoints:
        key = (
            endpoint.declaring_type_id,
            endpoint.http_method,
            endpoint.path,
        )
        routes.setdefault(key, set()).add(endpoint.handler_method_id)
    return tuple(
        "Multiple handler methods declare the same endpoint route in "
        f"{type_id}: {http_method.value} {path}."
        for (type_id, http_method, path), handler_ids in sorted(
            routes.items(),
            key=lambda item: (
                item[0][0],
                item[0][2],
                _http_method_sort_key(item[0][1]),
            ),
        )
        if len(handler_ids) > 1
    )


def _build_controller_evidence_index(
    roles: RoleAnalysis,
) -> dict[tuple[str, Path, int], tuple[RoleEvidence, ...]]:
    index: dict[tuple[str, Path, int], set[RoleEvidence]] = {}
    for type_role in roles.types:
        if SemanticRole.CONTROLLER not in type_role.roles:
            continue
        key = (
            type_role.type_id,
            type_role.source_file,
            type_role.declaration_line,
        )
        index.setdefault(key, set()).update(
            evidence
            for evidence in type_role.evidence
            if evidence.role is SemanticRole.CONTROLLER
        )
    return {
        key: tuple(sorted(value, key=_role_evidence_sort_key))
        for key, value in index.items()
    }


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


def _is_code_opening_brace(
    depth_before: tuple[int, ...],
    index: int,
) -> bool:
    return (
        index + 1 < len(depth_before)
        and depth_before[index + 1] == depth_before[index] + 1
    )


def _is_code_closing_brace(
    depth_before: tuple[int, ...],
    index: int,
) -> bool:
    return (
        index + 1 == len(depth_before)
        or depth_before[index + 1] == depth_before[index] - 1
    )


def _next_identifier(tokens: tuple[_Token, ...], start: int) -> int | None:
    for index in range(start, len(tokens)):
        if tokens[index].kind == "identifier":
            return index
        if tokens[index].value in {"{", ";"}:
            return None
    return None


def _line_number(line_starts: tuple[int, ...], position: int) -> int:
    return bisect_right(line_starts, position)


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


def _http_method_sort_key(method: HttpMethod) -> int:
    return _HTTP_METHOD_ORDER[method]


def _mapping_evidence_sort_key(
    evidence: EndpointAnnotationEvidence,
) -> tuple[int, int, str]:
    return (
        0 if evidence.scope is EndpointMappingScope.TYPE else 1,
        evidence.declaration_line,
        evidence.annotation_name,
    )


def _role_evidence_sort_key(
    evidence: RoleEvidence,
) -> tuple[int, str, str]:
    return (evidence.declaration_line, evidence.kind.value, evidence.value)


def _endpoint_sort_key(
    endpoint: ApiEndpointInfo,
) -> tuple[str, int, str, str]:
    return (
        endpoint.path,
        _http_method_sort_key(endpoint.http_method),
        endpoint.handler_method_id,
        endpoint.endpoint_id,
    )
