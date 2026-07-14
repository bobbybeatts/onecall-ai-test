# Phase 2.12 — API Endpoint Analyzer

## 목적

Phase 2.10의 `JavaSourceFacts`와 Phase 2.11의 `RoleAnalysis`를 입력으로 받아 Spring MVC/WebFlux annotation 기반 HTTP endpoint 사실을 결정론적으로 수집한다.

이번 Phase는 endpoint의 HTTP method, normalized path, declaring top-level type, handler method와 annotation provenance만 제공한다. Controller 역할은 보조 evidence로 연결하되 endpoint 존재를 결정하는 유일한 gate로 사용하지 않는다.

---

## 선행 조건과 현재 Fact Gap

`JavaSourceFacts`는 다음 endpoint 선행 정보를 제공한다.

- Scanner가 선택한 source file
- file별 exact import fact와 parsing status
- top-level type stable ID, source path와 declaration line
- top-level type annotation 이름

하지만 다음 정보는 제공하지 않는다.

- method declaration과 method name
- method-level annotation
- type/method annotation argument의 `value`, `path`, `method`
- top-level type body span

따라서 현재 `JavaSourceFacts`와 `RoleAnalysis`만 메모리에서 조합해서는 endpoint를 계산할 수 없다.

---

## 구현 구조 선택

### 선택지 1 — Phase 2.12 내부 최소 Endpoint Method Fact 추출

장점:

- 현재 endpoint 요구에 필요한 mapping annotation, method name과 line만 처리한다.
- 공개 Member model과 미래 member policy를 미리 확정하지 않는다.
- 기존 `JavaSourceFacts` public API를 변경하지 않는다.
- 범용 Java parser 없이 narrow lexical analysis로 대표 fixture를 지원할 수 있다.

한계:

- `JavaSourceFacts`가 지정한 source file을 endpoint 분석 시 한 번 다시 읽는다.
- Phase 2.10의 lexical 처리와 별도의 endpoint-specific tokenizer가 필요하다.
- 다른 semantic component가 method fact를 필요로 하면 공통 Member Facts 도입 여부를 다시 평가해야 한다.

### 선택지 2 — Java Member Facts Phase로 조정 후 Endpoint Analyzer 분리

장점:

- 여러 후속 component가 method facts를 실제로 공유할 때 source parsing을 한 번으로 통합할 수 있다.
- method identity, annotation argument와 signature 범위를 별도 계약으로 설계할 수 있다.

한계:

- 현재 endpoint에 불필요한 member, parameter, return type 또는 body 경계를 설계할 가능성이 높다.
- Phase 2.12에서 요청된 endpoint 결과를 제공하지 못하고 roadmap을 추가 세부 Phase로 분리해야 한다.
- Repository Phase는 inheritance/generic이 핵심이므로 현재의 endpoint-only method model을 그대로 재사용할 근거가 부족하다.

### 결정

선택지 1을 적용한다.

Phase 2.12는 `JavaSourceFacts`가 지정한 non-skipped file만 읽고, 알려진 top-level type 내부에서 지원 mapping annotation이 붙은 method declaration의 이름과 line만 제한적으로 추출한다. package, import, top-level type identity는 다시 판정하지 않고 입력 fact를 authoritative하게 사용한다.

공개 `JavaMemberFacts`, method parameter/return type, member registry와 parser abstraction은 만들지 않는다. 후속 실제 요구가 두 component 이상에서 같은 method fact를 필요로 할 때 별도 Phase/ADR에서 Member Facts를 검토한다.

---

## 책임

- `JavaSourceFacts.files`에 포함된 source file만 처리
- 알려진 top-level type body 안의 지원 mapping annotation과 handler method 식별
- exact import/FQN 기반 Spring mapping annotation resolution
- type-level `RequestMapping` base path 추출
- method-level mapping path와 HTTP method 추출
- `value`, `path`, `method`의 지원 literal 범위 처리
- type/method path 조합과 normalization
- 복수 path와 HTTP method의 Cartesian product 보존
- stable handler/endpoint ID 생성
- mapping annotation과 Controller role provenance 보존
- file별 partial failure를 warning으로 반환하고 다른 결과 유지
- immutable result와 deterministic ordering 제공

---

## 비책임

- source root 또는 source file 재탐색
- package, import 또는 top-level type stable ID 재판정
- 범용 Java Member Analyzer 또는 전체 Java grammar 구현
- request/response DTO 상세 분석
- parameter binding, validation 또는 security annotation 의미 분석
- Swagger/OpenAPI annotation 분석
- method body, nested/local/anonymous type 분석
- call graph 또는 runtime route resolution
- custom/composed mapping annotation과 meta-annotation 해석
- property placeholder, SpEL, 상수 또는 annotation expression 평가
- inherited endpoint와 interface 구현 endpoint 병합
- Repository/QueryDSL 또는 dependency graph 분석
- Semantic Analysis Service 구현
- 기존 `ProjectAnalysis`, Analyzer Service 또는 CLI 변경
- 외부 AST dependency 추가

---

## 입력과 Public API

```python
analyze_api_endpoints(
    source_facts: JavaSourceFacts,
    roles: RoleAnalysis,
) -> EndpointAnalysis
```

- `JavaSourceFacts`는 source file, import, known top-level type와 baseline coverage의 authoritative 입력이다.
- `RoleAnalysis`는 동일 type의 Controller evidence를 endpoint 결과에 연결하는 보조 입력이다.
- Controller role이 없거나 `Unknown`이어도 exact mapping annotation이 확인되면 endpoint를 반환한다.
- `RoleAnalysis.warnings`와 `JavaSourceFacts.warnings`는 결과에 복사하지 않는다.
- Analyzer는 Scanner, Package Analyzer, Source Facts Analyzer 또는 Role Classifier를 호출하지 않는다.

---

## Source 재읽기와 책임 경계

- `Skipped`가 아닌 `JavaFileFacts` 중 known top-level type이 있는 file만 UTF-8 with optional BOM으로 한 번 읽는다.
- 경로는 `JavaFileFacts.source_file`만 사용하고 directory traversal이나 sibling file 탐색을 하지 않는다.
- package/import/type identity는 source에서 다시 만들지 않는다.
- tokenizer는 comment, character literal과 text block의 mapping 유사 문자열을 무시한다.
- normal string literal은 mapping path argument일 때만 decode한다.
- top-level type은 입력의 name과 declaration line에 대응하는 lexical declaration/body로 제한한다.
- type body 바로 아래의 method declaration만 처리하며 nested type과 method body는 분석하지 않는다.

읽기 또는 decode 실패는 해당 file의 endpoint 분석을 skip하고 warning을 반환한다. 다른 file 결과는 유지한다.

---

## 지원 Mapping Annotation

지원 canonical annotation:

| Annotation | Scope | HTTP method |
|---|---|---|
| `org.springframework.web.bind.annotation.RequestMapping` | Type, Method | `method` 또는 Any |
| `org.springframework.web.bind.annotation.GetMapping` | Method | GET |
| `org.springframework.web.bind.annotation.PostMapping` | Method | POST |
| `org.springframework.web.bind.annotation.PutMapping` | Method | PUT |
| `org.springframework.web.bind.annotation.PatchMapping` | Method | PATCH |
| `org.springframework.web.bind.annotation.DeleteMapping` | Method | DELETE |

Spring MVC와 WebFlux는 위 `org.springframework.web.bind.annotation` annotation을 공유하므로 별도 framework 분기를 만들지 않는다.

Type-level에서는 `RequestMapping`만 base mapping으로 사용한다. method 전용 composed mapping을 type에 적용한 경우 compiler target validity까지 판정하지 않고 endpoint base evidence로 사용하지 않는다.

---

## Exact Import와 FQN 해석

mapping annotation은 Phase 2.11과 같은 보수적 정책을 사용한다.

1. source spelling이 지원 canonical FQN이면 qualified resolution으로 인정한다.
2. simple name과 같은 non-static, non-wildcard exact import가 하나이고 canonical annotation이면 imported resolution으로 인정한다.
3. exact import가 하나지만 지원하지 않는 type이면 사용자/custom annotation으로 보고 무시한다.
4. 같은 simple name exact import가 둘 이상이면 임의 선택하지 않고 warning을 반환한다.
5. exact import가 없는 simple name, wildcard import와 static import는 mapping annotation으로 단정하지 않고 warning을 반환한다.

custom composed annotation과 meta-annotation은 해석하지 않는다.

---

## 결과 모델

```python
class HttpMethod(StrEnum):
    ANY = "ANY"
    GET = "GET"
    POST = "POST"
    PUT = "PUT"
    PATCH = "PATCH"
    DELETE = "DELETE"
    HEAD = "HEAD"
    OPTIONS = "OPTIONS"
    TRACE = "TRACE"


class EndpointMappingScope(StrEnum):
    TYPE = "Type"
    METHOD = "Method"


class EndpointAnnotationResolution(StrEnum):
    QUALIFIED = "Qualified"
    IMPORTED = "Imported"


@dataclass(frozen=True)
class EndpointAnnotationEvidence:
    annotation_name: str
    resolution: EndpointAnnotationResolution
    scope: EndpointMappingScope
    source_file: Path
    declaration_line: int


@dataclass(frozen=True)
class ApiEndpointInfo:
    endpoint_id: str
    http_method: HttpMethod
    path: str
    declaring_type_id: str
    handler_method_id: str
    method_name: str
    source_file: Path
    declaration_line: int
    mapping_evidence: tuple[EndpointAnnotationEvidence, ...]
    controller_evidence: tuple[RoleEvidence, ...]


@dataclass(frozen=True)
class EndpointAnalysis:
    endpoints: tuple[ApiEndpointInfo, ...]
    warnings: tuple[str, ...] = ()
```

한 `ApiEndpointInfo`는 HTTP method와 normalized path 한 조합을 나타낸다. 복수 path/method를 하나로 축약하지 않고 모든 Cartesian product를 독립 endpoint fact로 반환한다.

`controller_evidence`는 같은 `type_id`, source path와 type declaration line의 Controller evidence만 보존한다. endpoint mapping이 명확하면 이 tuple이 비어 있어도 결과를 반환한다.

---

## Annotation 속성 정책

### `value`와 `path`

지원 형태:

```java
@GetMapping("/orders")
@GetMapping(value = "/orders")
@GetMapping(path = {"/orders", "/purchases"})
```

- implicit 단일 인자는 `value`로 취급한다.
- string literal 하나 또는 brace array의 string literal을 지원한다.
- `value`와 `path`가 모두 있으면 두 literal 집합을 합치고 normalized duplicate를 제거한다.
- 속성이 없으면 empty segment `""`로 취급한다.
- non-literal constant, concatenation, property placeholder `${...}`, SpEL `#{...}`와 malformed literal은 평가하지 않는다.
- 지원하지 않는 값이 있어도 같은 annotation의 확인 가능한 literal은 유지하고 warning을 반환한다.
- path 속성이 선언됐지만 확인 가능한 literal이 하나도 없으면 해당 mapping variant에서 endpoint를 만들지 않는다.

### `method`

`RequestMapping`에서 다음 literal enum reference를 지원한다.

```java
method = RequestMethod.GET
method = {RequestMethod.GET, RequestMethod.POST}
method = org.springframework.web.bind.annotation.RequestMethod.GET
```

- GET, POST, PUT, PATCH, DELETE, HEAD, OPTIONS, TRACE를 지원한다.
- `method`가 없으면 `ANY`로 표현한다.
- method-specific mapping은 annotation 고정 method를 사용한다.
- unknown constant 또는 expression은 평가하지 않는다.
- 확인 가능한 method가 하나도 없으면 해당 mapping variant에서 endpoint를 만들지 않고 warning을 반환한다.

`params`, `headers`, `consumes`, `produces`, `name` 등 다른 속성은 endpoint identity에 포함하지 않고 warning 없이 무시한다.

---

## Path 결합과 정규화

type-level base path와 method-level path의 Cartesian product를 조합한다.

정규화 정책:

- 결과는 항상 leading `/`를 가진다.
- empty path와 `/`는 root `/`이다.
- base/method 경계와 내부의 연속 `/`는 하나로 축약한다.
- root가 아닌 trailing `/`는 제거한다.
- path variable `{id}`는 literal text로 보존한다.
- URL decoding, case 변경, `.`/`..` resolution은 하지 않는다.
- property placeholder와 SpEL은 결과 path로 만들지 않는다.

예:

```text
"/api/" + "/orders" → "/api/orders"
"" + "orders/{id}/" → "/orders/{id}"
"/" + "" → "/"
```

Type-level `RequestMapping.method` restriction과 method-level method의 결합은 다음과 같다.

- 한쪽이 `ANY`이면 다른 쪽 method를 사용한다.
- 둘 다 구체적이면 교집합을 사용한다.
- 교집합이 비면 endpoint를 만들지 않고 warning을 반환한다.

---

## Stable Identity

method parameter type fact가 없으므로 handler method ID는 다음 형식이다.

```text
<declaring-type-id>#<method-name>@<1-based-declaration-line>
```

endpoint ID:

```text
<HTTP-method> <normalized-path> <handler-method-id>
```

예:

```text
GET /api/orders com.example.OrderController#list@24
```

이 ID는 HTTP method, path, declaring type와 method를 포함하며 overload signature를 추측하지 않는다. 같은 이름의 overload는 declaration line으로 구분한다. portable Memory Bank 경계에서는 source path를 project-relative POSIX 문자열로 변환한다.

---

## Duplicate Endpoint 정책

- 같은 annotation 안에서 normalize 후 중복된 path/method 값은 조용히 제거한다.
- 동일한 `endpoint_id`가 여러 mapping variant에서 생성되면 결과 하나로 병합하고 mapping evidence를 합친 뒤 warning을 반환한다.
- 같은 declaring type에서 HTTP method/path가 같지만 handler method ID가 다르면 두 결과를 보존하고 route collision warning을 반환한다.
- 서로 다른 declaring type의 같은 HTTP method/path는 application context와 inheritance를 해석하지 않으므로 이번 Phase에서 collision으로 단정하지 않는다.

---

## Malformed, Warning과 Partial Result

Warning을 생성하는 경우:

- source read/decode 실패
- known top-level type lexical body를 찾지 못함
- unterminated comment/string/text block 또는 unbalanced delimiter
- recognized mapping annotation argument가 malformed
- exact mapping annotation resolution ambiguity 또는 simple-name 미해석
- non-literal/property placeholder/unsupported path 또는 method expression 때문에 mapping 일부 또는 전체 손실
- type/method mapping method restriction 충돌
- duplicate endpoint merge 또는 same-type route collision
- 입력 `JavaSourceFacts`에 `Partial`/`Skipped` file이 있어 coverage가 불완전함

한 file/type/method의 실패가 다른 결과를 폐기하지 않는다. malformed mapping 전후에 확정된 endpoint는 유지한다. 지원하지 않는 일반 Java syntax나 unrelated annotation 자체는 warning이 아니다.

Source Facts와 Role warning은 복사하지 않는다. Endpoint Analyzer가 새로 확인한 손실과 coverage만 보고한다.

---

## Coverage 정책

- `Analyzed`와 `Partial` file의 known top-level type은 endpoint-scoped lexical extraction을 시도한다.
- `Skipped` file은 읽지 않고 aggregate coverage warning에 반영한다.
- endpoint가 없는 정상 type/file은 빈 결과이며 warning이 아니다.
- `Partial` Source Facts file에서 endpoint를 추출할 수 있으면 결과를 유지하고 aggregate warning을 반환한다.
- endpoint별 또는 file별 중복 coverage model은 만들지 않는다. Phase 2.16이 `JavaSourceFacts` status와 component warning을 집계한다.
- 빈 `JavaSourceFacts`와 빈 `RoleAnalysis`는 빈 `EndpointAnalysis`이며 warning이 아니다.

---

## 결정론적 정렬

- 입력 file: source path POSIX 문자열 순
- known type: type ID, source path, declaration line 순
- annotation: declaration line, canonical name 순
- path: normalized 문자열 순
- HTTP method: enum 고정 순서
- endpoint: normalized path, HTTP method, handler method ID, endpoint ID 순
- mapping/controller evidence: scope, source line, annotation/value 순
- warning: file/type/method source 위치 순, duplicate/collision summary, 마지막 coverage summary 순
- 모든 public collection은 tuple

filesystem iteration, locale, current time, random, host JDK와 LLM에 의존하지 않는다.

---

## RoleAnalysis와의 관계

- Controller role은 source scanning gate가 아니다.
- exact mapping annotation이 확인되면 `Unknown`, Service 등 다른 역할이어도 endpoint를 반환한다.
- 동일 type provenance의 Controller `RoleEvidence`가 있으면 endpoint의 `controller_evidence`에 보존한다.
- role convention만 있고 mapping annotation이 없으면 endpoint를 합성하지 않는다.
- Role conflict를 해결하거나 RoleAnalysis warning을 재작성하지 않는다.

---

## 기존 Analyzer와 CLI 영향

- 기존 `analyze_project()`는 Endpoint Analyzer를 호출하지 않는다.
- `ProjectAnalysis`와 Analyzer Service warning을 변경하지 않는다.
- CLI field, output, warning count와 exit code를 변경하지 않는다.
- 새 model과 `analyze_api_endpoints()`만 `onecall_ai.analyzer` package root에서 public export한다.

전체 semantic orchestration은 Phase 2.16 책임이다.

---

## 테스트 전략

### Mapping과 Path

- Request/Get/Post/Put/Patch/Delete mapping
- type-level base와 method-level path 조합
- implicit value, `value`, `path`
- empty/root, duplicate slash와 trailing slash normalization
- 복수 type/method path Cartesian product
- path variable 보존

### HTTP Method

- method-specific mapping 고정 method
- RequestMapping `ANY`
- RequestMapping single/multiple method
- type/method restriction intersection과 conflict

### Resolution과 False Positive

- FQN과 exact import
- custom same-simple-name annotation
- wildcard/simple-name 미해석
- comment/string/text block의 mapping 유사 문자열
- nested type와 method body annotation 제외

### Partial, Duplicate와 Coverage

- malformed annotation/delimiter 뒤 partial result
- non-literal, property placeholder와 mixed valid/invalid values
- unreadable/invalid UTF-8
- Source Facts Partial/Skipped
- exact duplicate merge와 same-type route collision
- no mapping과 empty input

### Role, Contract와 Regression

- Unknown role의 clear mapping 보존
- Controller evidence 연결
- Controller role만으로 endpoint를 합성하지 않음
- `JavaSourceFacts`에 없는 file 탐색 금지
- immutable model과 public export
- deterministic endpoint/evidence/warning ordering
- 기존 `ProjectAnalysis`, Analyzer Service와 CLI behavior 유지
- Phase 2.1~2.11 전체 테스트 유지

---

## Phase 2.13 이후 연결

Phase 2.13 Repository/QueryDSL Analyzer는 이 endpoint-scoped method extractor를 재사용하지 않는다. Repository가 필요로 하는 inheritance/generic fact는 전용 Phase에서 별도 검토한다.

두 개 이상의 후속 component가 동일 method annotation/signature fact를 실제로 필요로 하게 되면 public Java Member Facts 도입을 별도 Phase/ADR에서 검토한다. Phase 2.16 Semantic Analysis Service는 `JavaSourceFacts`, `RoleAnalysis`, `EndpointAnalysis`를 동일 snapshot으로 조합한다.

---

## Definition of Done

- [x] current fact gap과 두 구조 선택지가 문서화된다.
- [x] endpoint-scoped 최소 lexical extraction 선택이 구현된다.
- [x] immutable endpoint/evidence/result model과 public API가 존재한다.
- [x] 지원 mapping annotation과 exact resolution 정책이 적용된다.
- [x] type/method path, 복수 path/method와 normalization 정책이 적용된다.
- [x] stable handler/endpoint ID와 provenance가 보존된다.
- [x] malformed, duplicate, warning, coverage와 deterministic ordering 정책이 적용된다.
- [x] Controller role이 유일한 gate가 아니며 evidence로 연결된다.
- [x] source discovery, 범용 Member/AST, 미래 semantic 기능이 구현되지 않는다.
- [x] 기존 `ProjectAnalysis`, Analyzer Service와 CLI behavior가 유지된다.
- [x] 요구된 단위 및 회귀 테스트가 존재한다.
- [x] `ruff check .`, `pytest`, CLI 수동 검증, `git diff --check`가 통과한다.
- [x] commit과 push가 수행되지 않는다.
