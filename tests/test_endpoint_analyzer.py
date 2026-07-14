from __future__ import annotations

from dataclasses import FrozenInstanceError
from pathlib import Path

import pytest

from onecall_ai.analyzer import (
    EndpointAnalysis,
    EndpointAnnotationResolution,
    EndpointMappingScope,
    HttpMethod,
    JavaFileAnalysisStatus,
    JavaFileFacts,
    JavaImportInfo,
    JavaPackageInfo,
    JavaSourceFacts,
    JavaSourceInfo,
    JavaTopLevelTypeInfo,
    JavaTypeKind,
    PackageAnalysis,
    RoleAnalysis,
    SemanticRole,
    analyze_api_endpoints,
    analyze_java_source_facts,
    classify_spring_roles,
)


def analyze_source(
    tmp_path: Path,
    content: str,
    relative_path: str = "com/example/Sample.java",
) -> tuple[JavaSourceFacts, RoleAnalysis]:
    source_file = tmp_path / "src/main/java" / relative_path
    source_file.parent.mkdir(parents=True, exist_ok=True)
    source_file.write_text(content, encoding="utf-8")
    java_sources = JavaSourceInfo(
        source_roots=(tmp_path / "src/main/java",),
        source_files=(source_file,),
    )
    packages = PackageAnalysis(
        packages=(
            JavaPackageInfo(
                package_name="com.example",
                source_files=(source_file,),
            ),
        )
    )
    source_facts = analyze_java_source_facts(java_sources, packages)
    return source_facts, classify_spring_roles(source_facts)


def test_combines_type_and_method_paths_with_controller_provenance(
    tmp_path: Path,
) -> None:
    source_facts, roles = analyze_source(
        tmp_path,
        """package com.example;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

@RestController
@RequestMapping("/api/")
class Sample {
    @GetMapping(path = {"/orders", "/purchases/"})
    public String list() { return "ok"; }
}
""",
    )

    result = analyze_api_endpoints(source_facts, roles)

    assert tuple(
        (endpoint.http_method, endpoint.path) for endpoint in result.endpoints
    ) == (
        (HttpMethod.GET, "/api/orders"),
        (HttpMethod.GET, "/api/purchases"),
    )
    endpoint = result.endpoints[0]
    assert endpoint.declaring_type_id == "com.example.Sample"
    assert endpoint.handler_method_id == "com.example.Sample#list@10"
    assert endpoint.endpoint_id == (
        "GET /api/orders com.example.Sample#list@10"
    )
    assert endpoint.method_name == "list"
    assert endpoint.declaration_line == 10
    assert tuple(item.scope for item in endpoint.mapping_evidence) == (
        EndpointMappingScope.TYPE,
        EndpointMappingScope.METHOD,
    )
    assert all(
        item.resolution is EndpointAnnotationResolution.IMPORTED
        for item in endpoint.mapping_evidence
    )
    assert endpoint.controller_evidence
    assert all(
        item.role is SemanticRole.CONTROLLER
        for item in endpoint.controller_evidence
    )
    assert result.warnings == ()


def test_preserves_endpoint_when_role_is_unknown(tmp_path: Path) -> None:
    source_facts, roles = analyze_source(
        tmp_path,
        """package com.example;
import org.springframework.web.bind.annotation.GetMapping;
class Sample {
    @GetMapping("/health")
    String health() { return "ok"; }
}
""",
    )

    assert roles.types[0].roles == (SemanticRole.UNKNOWN,)
    result = analyze_api_endpoints(source_facts, roles)

    assert tuple(
        (item.http_method, item.path) for item in result.endpoints
    ) == ((HttpMethod.GET, "/health"),)
    assert result.endpoints[0].controller_evidence == ()


@pytest.mark.parametrize(
    ("annotation", "method"),
    (
        ("GetMapping", HttpMethod.GET),
        ("PostMapping", HttpMethod.POST),
        ("PutMapping", HttpMethod.PUT),
        ("PatchMapping", HttpMethod.PATCH),
        ("DeleteMapping", HttpMethod.DELETE),
    ),
)
def test_supports_method_specific_mapping_annotations(
    tmp_path: Path,
    annotation: str,
    method: HttpMethod,
) -> None:
    source_facts, roles = analyze_source(
        tmp_path,
        f"""package com.example;
import org.springframework.web.bind.annotation.{annotation};
class Sample {{
    @{annotation}("items")
    void handle() {{}}
}}
""",
    )

    result = analyze_api_endpoints(source_facts, roles)

    assert tuple(
        (item.http_method, item.path) for item in result.endpoints
    ) == ((method, "/items"),)


def test_preserves_multiple_request_mapping_paths_and_methods(
    tmp_path: Path,
) -> None:
    source_facts, roles = analyze_source(
        tmp_path,
        """package com.example;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestMethod;
@RequestMapping(path = {"/api", "/v2"})
class Sample {
    @RequestMapping(
        value = {"/orders", "/purchases"},
        method = {RequestMethod.GET, RequestMethod.POST}
    )
    void find() {}
}
""",
    )

    result = analyze_api_endpoints(source_facts, roles)

    assert tuple(
        (item.http_method, item.path) for item in result.endpoints
    ) == (
        (HttpMethod.GET, "/api/orders"),
        (HttpMethod.POST, "/api/orders"),
        (HttpMethod.GET, "/api/purchases"),
        (HttpMethod.POST, "/api/purchases"),
        (HttpMethod.GET, "/v2/orders"),
        (HttpMethod.POST, "/v2/orders"),
        (HttpMethod.GET, "/v2/purchases"),
        (HttpMethod.POST, "/v2/purchases"),
    )
    assert result.warnings == ()


def test_request_mapping_without_method_is_any(tmp_path: Path) -> None:
    source_facts, roles = analyze_source(
        tmp_path,
        """package com.example;
import org.springframework.web.bind.annotation.RequestMapping;
class Sample {
    @RequestMapping
    void root() {}
}
""",
    )

    result = analyze_api_endpoints(source_facts, roles)

    assert result.endpoints[0].http_method is HttpMethod.ANY
    assert result.endpoints[0].path == "/"


def test_supports_fully_qualified_mapping_annotation(tmp_path: Path) -> None:
    source_facts, roles = analyze_source(
        tmp_path,
        """package com.example;
class Sample {
    @org.springframework.web.bind.annotation.GetMapping("/qualified")
    void qualified() {}
}
""",
    )

    result = analyze_api_endpoints(source_facts, roles)

    assert result.endpoints[0].path == "/qualified"
    assert result.endpoints[0].mapping_evidence[0].resolution is (
        EndpointAnnotationResolution.QUALIFIED
    )


def test_does_not_treat_custom_same_simple_name_as_mapping(
    tmp_path: Path,
) -> None:
    source_facts, roles = analyze_source(
        tmp_path,
        """package com.example;
import com.example.custom.GetMapping;
class Sample {
    @GetMapping("/false-positive")
    void custom() {}
}
""",
    )

    result = analyze_api_endpoints(source_facts, roles)

    assert result == EndpointAnalysis(endpoints=())


@pytest.mark.parametrize("wildcard", (False, True))
def test_unresolved_simple_mapping_is_not_an_endpoint(
    tmp_path: Path,
    wildcard: bool,
) -> None:
    import_line = (
        "import org.springframework.web.bind.annotation.*;\n" if wildcard else ""
    )
    source_facts, roles = analyze_source(
        tmp_path,
        f"""package com.example;
{import_line}class Sample {{
    @GetMapping("/unknown")
    void unknown() {{}}
}}
""",
    )

    result = analyze_api_endpoints(source_facts, roles)

    assert result.endpoints == ()
    assert result.warnings == (
        "Could not resolve supported mapping annotation "
        "@GetMapping without an exact import.",
    )


def test_type_level_mapping_without_method_mapping_is_not_endpoint(
    tmp_path: Path,
) -> None:
    source_facts, roles = analyze_source(
        tmp_path,
        """package com.example;
import org.springframework.web.bind.annotation.RequestMapping;
@RequestMapping("/api")
class Sample {
    void ordinary() {}
}
""",
    )

    result = analyze_api_endpoints(source_facts, roles)

    assert result == EndpointAnalysis(endpoints=())


def test_unions_value_and_path_and_normalizes_duplicates(
    tmp_path: Path,
) -> None:
    source_facts, roles = analyze_source(
        tmp_path,
        """package com.example;
import org.springframework.web.bind.annotation.GetMapping;
class Sample {
    @GetMapping(value = {"", "/"}, path = {"//items//", "/items/"})
    void values() {}
}
""",
    )

    result = analyze_api_endpoints(source_facts, roles)

    assert tuple(item.path for item in result.endpoints) == ("/", "/items")
    assert result.warnings == ()


def test_preserves_path_variable_without_resolving_it(tmp_path: Path) -> None:
    source_facts, roles = analyze_source(
        tmp_path,
        """package com.example;
import org.springframework.web.bind.annotation.GetMapping;
class Sample {
    @GetMapping("/orders/{id}")
    void find() {}
}
""",
    )

    result = analyze_api_endpoints(source_facts, roles)

    assert result.endpoints[0].path == "/orders/{id}"


def test_intersects_type_and_method_request_methods(tmp_path: Path) -> None:
    source_facts, roles = analyze_source(
        tmp_path,
        """package com.example;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestMethod;
@RequestMapping(method = {RequestMethod.GET, RequestMethod.POST})
class Sample {
    @RequestMapping(path = "/orders", method = {
        RequestMethod.POST, RequestMethod.PUT
    })
    void update() {}
}
""",
    )

    result = analyze_api_endpoints(source_facts, roles)

    assert tuple(item.http_method for item in result.endpoints) == (
        HttpMethod.POST,
    )
    assert result.warnings == ()


def test_warns_and_omits_non_overlapping_method_restrictions(
    tmp_path: Path,
) -> None:
    source_facts, roles = analyze_source(
        tmp_path,
        """package com.example;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestMethod;
@RequestMapping(method = RequestMethod.GET)
class Sample {
    @RequestMapping(path = "/orders", method = RequestMethod.POST)
    void update() {}
}
""",
    )

    result = analyze_api_endpoints(source_facts, roles)

    assert result.endpoints == ()
    assert result.warnings == (
        "Type and method mapping HTTP methods do not overlap for "
        "com.example.Sample#update@7.",
    )


def test_preserves_valid_literal_when_other_path_value_is_unsupported(
    tmp_path: Path,
) -> None:
    source_facts, roles = analyze_source(
        tmp_path,
        """package com.example;
import org.springframework.web.bind.annotation.GetMapping;
class Sample {
    @GetMapping(path = {"/valid", PATH_CONSTANT, "${dynamic}"})
    void partial() {}
}
""",
    )

    result = analyze_api_endpoints(source_facts, roles)

    assert tuple(item.path for item in result.endpoints) == ("/valid",)
    assert len(result.warnings) == 1
    assert "Could not fully resolve literal path values" in result.warnings[0]


def test_omits_mapping_when_all_path_values_are_unsupported(
    tmp_path: Path,
) -> None:
    source_facts, roles = analyze_source(
        tmp_path,
        """package com.example;
import org.springframework.web.bind.annotation.GetMapping;
class Sample {
    @GetMapping(path = PATH_CONSTANT)
    void unknown() {}
}
""",
    )

    result = analyze_api_endpoints(source_facts, roles)

    assert result.endpoints == ()
    assert len(result.warnings) == 1
    assert "Could not fully resolve literal path values" in result.warnings[0]


def test_preserves_valid_request_method_when_another_is_unknown(
    tmp_path: Path,
) -> None:
    source_facts, roles = analyze_source(
        tmp_path,
        """package com.example;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestMethod;
class Sample {
    @RequestMapping(path = "/items", method = {
        RequestMethod.GET, UNKNOWN_METHOD
    })
    void partial() {}
}
""",
    )

    result = analyze_api_endpoints(source_facts, roles)

    assert result.endpoints[0].http_method is HttpMethod.GET
    assert len(result.warnings) == 1
    assert "Could not fully resolve HTTP methods" in result.warnings[0]


def test_does_not_evaluate_request_method_expression(tmp_path: Path) -> None:
    source_facts, roles = analyze_source(
        tmp_path,
        """package com.example;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestMethod;
class Sample {
    @RequestMapping(
        path = "/items",
        method = RequestMethod.GET + RequestMethod.POST
    )
    void expression() {}
}
""",
    )

    result = analyze_api_endpoints(source_facts, roles)

    assert result.endpoints == ()
    assert len(result.warnings) == 1
    assert "Could not fully resolve HTTP methods" in result.warnings[0]


def test_malformed_mapping_keeps_previously_confirmed_endpoint(
    tmp_path: Path,
) -> None:
    source_facts, roles = analyze_source(
        tmp_path,
        """package com.example;
import org.springframework.web.bind.annotation.GetMapping;
class Sample {
    @GetMapping("/valid") void valid() {}
    @GetMapping(path == "/broken") void broken() {}
}
""",
    )

    result = analyze_api_endpoints(source_facts, roles)

    assert tuple(item.path for item in result.endpoints) == ("/valid",)
    assert len(result.warnings) == 1
    assert "Could not fully resolve literal path values" in result.warnings[0]


def test_ignores_mapping_text_in_comments_literals_and_nested_types(
    tmp_path: Path,
) -> None:
    source_facts, roles = analyze_source(
        tmp_path,
        '''package com.example;
import org.springframework.web.bind.annotation.GetMapping;
class Sample {
    String text = "@GetMapping(\\"/string\\") void fake() {}";
    String block = """
        @GetMapping("/text-block") void fake() {}
        """;
    // @GetMapping("/comment") void fake() {}
    class Nested {
        @GetMapping("/nested") void nested() {}
    }
    @GetMapping("/real")
    void real() {}
}
''',
    )

    result = analyze_api_endpoints(source_facts, roles)

    assert tuple(item.path for item in result.endpoints) == ("/real",)
    assert result.warnings == ()


def test_merges_exact_duplicate_endpoint_and_evidence(tmp_path: Path) -> None:
    source_facts, roles = analyze_source(
        tmp_path,
        """package com.example;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestMethod;
class Sample {
    @GetMapping("/items")
    @RequestMapping(path = "/items", method = RequestMethod.GET)
    void duplicate() {}
}
""",
    )

    result = analyze_api_endpoints(source_facts, roles)

    assert len(result.endpoints) == 1
    assert len(result.endpoints[0].mapping_evidence) == 2
    assert result.warnings == (
        "Duplicate endpoint declaration was merged: "
        "GET /items com.example.Sample#duplicate@8.",
    )


def test_preserves_same_route_handlers_and_warns(tmp_path: Path) -> None:
    source_facts, roles = analyze_source(
        tmp_path,
        """package com.example;
import org.springframework.web.bind.annotation.GetMapping;
class Sample {
    @GetMapping("/items") void first() {}
    @GetMapping("/items") void second() {}
}
""",
    )

    result = analyze_api_endpoints(source_facts, roles)

    assert tuple(item.method_name for item in result.endpoints) == (
        "first",
        "second",
    )
    assert result.warnings == (
        "Multiple handler methods declare the same endpoint route in "
        "com.example.Sample: GET /items.",
    )


def test_ambiguous_exact_mapping_imports_warn_without_endpoint(
    tmp_path: Path,
) -> None:
    source_file = tmp_path / "src/main/java/com/example/Sample.java"
    source_file.parent.mkdir(parents=True)
    source_file.write_text(
        "class Sample { @GetMapping(\"/items\") void find() {} }",
        encoding="utf-8",
    )
    type_info = JavaTopLevelTypeInfo(
        name="Sample",
        qualified_name="com.example.Sample",
        kind=JavaTypeKind.CLASS,
        package_name="com.example",
        source_file=source_file,
        declaration_line=1,
    )
    source_facts = JavaSourceFacts(
        files=(
            JavaFileFacts(
                source_file=source_file,
                package_name="com.example",
                imports=(
                    JavaImportInfo(
                        "com.custom.GetMapping",
                        False,
                        False,
                        1,
                    ),
                    JavaImportInfo(
                        "org.springframework.web.bind.annotation.GetMapping",
                        False,
                        False,
                        2,
                    ),
                ),
                top_level_types=(type_info,),
                status=JavaFileAnalysisStatus.ANALYZED,
            ),
        )
    )

    result = analyze_api_endpoints(source_facts, RoleAnalysis(types=()))

    assert result.endpoints == ()
    assert result.warnings == (
        "Ambiguous mapping annotation imports for @GetMapping: "
        "com.custom.GetMapping, "
        "org.springframework.web.bind.annotation.GetMapping.",
    )


def test_reports_partial_source_fact_coverage_but_keeps_endpoint(
    tmp_path: Path,
) -> None:
    source_facts, roles = analyze_source(
        tmp_path,
        """package com.example;
import org.springframework.web.bind.annotation.GetMapping;
class Sample { @GetMapping("/items") void find() {} }
""",
    )
    partial_file = JavaFileFacts(
        source_file=source_facts.files[0].source_file,
        package_name=source_facts.files[0].package_name,
        imports=source_facts.files[0].imports,
        top_level_types=source_facts.files[0].top_level_types,
        status=JavaFileAnalysisStatus.PARTIAL,
        warnings=("upstream warning",),
    )

    result = analyze_api_endpoints(
        JavaSourceFacts(files=(partial_file,), warnings=("upstream warning",)),
        roles,
    )

    assert len(result.endpoints) == 1
    assert result.warnings == (
        "API endpoint analysis coverage is incomplete: "
        "1 partial file(s), 0 skipped file(s).",
    )


def test_does_not_read_skipped_source_file(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    source_file = tmp_path / "Skipped.java"
    type_info = JavaTopLevelTypeInfo(
        "Skipped",
        "Skipped",
        JavaTypeKind.CLASS,
        None,
        source_file,
        1,
    )
    source_facts = JavaSourceFacts(
        files=(
            JavaFileFacts(
                source_file,
                None,
                (),
                (type_info,),
                JavaFileAnalysisStatus.SKIPPED,
            ),
        )
    )

    def fail_read(*args: object, **kwargs: object) -> str:
        raise AssertionError("Skipped source file must not be read")

    monkeypatch.setattr(Path, "read_text", fail_read)

    result = analyze_api_endpoints(source_facts, RoleAnalysis(types=()))

    assert result.endpoints == ()
    assert result.warnings == (
        "API endpoint analysis coverage is incomplete: "
        "0 partial file(s), 1 skipped file(s).",
    )


def test_unreadable_file_warns_and_does_not_copy_upstream_warning(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    source_facts, roles = analyze_source(
        tmp_path,
        "class Sample {}",
    )
    source_file = source_facts.files[0].source_file
    original_read_text = Path.read_text

    def read_text(path: Path, *args: object, **kwargs: object) -> str:
        if path == source_file:
            raise OSError("permission denied")
        return original_read_text(path, *args, **kwargs)

    monkeypatch.setattr(Path, "read_text", read_text)

    result = analyze_api_endpoints(
        JavaSourceFacts(
            files=source_facts.files,
            warnings=("upstream source warning",),
        ),
        roles,
    )

    assert result.endpoints == ()
    assert result.warnings == (
        "Could not read Java source file for API endpoint analysis: "
        f"{source_file.as_posix()}.",
    )


def test_invalid_utf8_file_warns_and_other_file_continues(
    tmp_path: Path,
) -> None:
    valid_facts, roles = analyze_source(
        tmp_path,
        """package com.example;
import org.springframework.web.bind.annotation.GetMapping;
class Sample { @GetMapping("/valid") void valid() {} }
""",
    )
    invalid_file = tmp_path / "src/main/java/com/example/Invalid.java"
    invalid_file.write_bytes(b"\xff\xfe")
    invalid_type = JavaTopLevelTypeInfo(
        "Invalid",
        "com.example.Invalid",
        JavaTypeKind.CLASS,
        "com.example",
        invalid_file,
        1,
    )
    invalid_facts = JavaFileFacts(
        invalid_file,
        "com.example",
        (),
        (invalid_type,),
        JavaFileAnalysisStatus.ANALYZED,
    )

    result = analyze_api_endpoints(
        JavaSourceFacts(files=(invalid_facts, valid_facts.files[0])),
        roles,
    )

    assert tuple(item.path for item in result.endpoints) == ("/valid",)
    assert result.warnings == (
        "Could not read Java source file for API endpoint analysis: "
        f"{invalid_file.as_posix()}.",
    )


def test_does_not_discover_source_files_outside_java_source_facts(
    tmp_path: Path,
) -> None:
    source_facts, roles = analyze_source(
        tmp_path,
        "package com.example; class Sample {}",
    )
    extra_file = tmp_path / "src/main/java/com/example/Extra.java"
    extra_file.write_text(
        """package com.example;
import org.springframework.web.bind.annotation.GetMapping;
class Extra { @GetMapping("/extra") void extra() {} }
""",
        encoding="utf-8",
    )

    result = analyze_api_endpoints(source_facts, roles)

    assert result == EndpointAnalysis(endpoints=())


def test_returns_empty_result_and_immutable_models(tmp_path: Path) -> None:
    source_facts, roles = analyze_source(
        tmp_path,
        """package com.example;
import org.springframework.web.bind.annotation.GetMapping;
class Sample { @GetMapping("/items") void find() {} }
""",
    )
    result = analyze_api_endpoints(source_facts, roles)

    assert analyze_api_endpoints(
        JavaSourceFacts(files=()),
        RoleAnalysis(types=()),
    ) == EndpointAnalysis(endpoints=())
    with pytest.raises(FrozenInstanceError):
        result.endpoints = ()
    with pytest.raises(FrozenInstanceError):
        result.endpoints[0].path = "/changed"
