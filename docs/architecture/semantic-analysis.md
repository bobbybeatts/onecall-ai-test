# Semantic Analysis Architecture

## 목적

이 문서는 Phase 2.1~2.8의 `ProjectAnalysis` 이후에 Java/Spring 프로젝트의 의미를 결정론적으로 분석하는 Analyzer V1 구조를 정의한다. 개별 annotation 목록, parser pattern과 테스트 fixture는 각 구현 Phase 문서가 소유한다.

이 문서는 architecture target이다. Phase 2.10의 `JavaSourceFacts`, Phase 2.11의 `RoleAnalysis`, Phase 2.12의 `EndpointAnalysis`, Phase 2.13의 `RepositoryAnalysis`, Phase 2.14의 `TypeDependencyAnalysis`는 구현되었으며, 나머지 conceptual model은 아직 public API가 아니다.

---

## 1. 현재 Analyzer V1의 범위와 한계

현재 구현된 pipeline은 다음 결과를 제공한다.

```text
ValidatedProject
BuildInfo
BuildMetadata
FrameworkInfo
JavaVersionInfo
JavaSourceInfo
PackageAnalysis
  └→ ProjectAnalysis
```

### 현재 강점

- 사용자 경로와 지원 build file이 검증되어 있다.
- Build Tool, Project Name, Framework, Java Version이 분리된 component에서 결정된다.
- `src/main/java`의 지원 source file이 정렬·중복 제거되어 있다.
- 각 source file의 package 선언과 package grouping이 존재한다.
- 결과가 immutable하고 CLI 또는 향후 platform component가 재사용할 수 있다.
- 외부 명령, runtime, JDK와 LLM에 의존하지 않는다.

### 현재 한계

`ProjectAnalysis`만으로는 다음 질문에 답할 수 없다.

- 어떤 top-level type이 존재하고 class/interface/enum/record 중 무엇인가?
- 각 type은 Controller, Service, Repository, Entity, DTO, Configuration, Exception 중 어떤 역할인가?
- 어떤 Spring/Jakarta annotation이 실제 선언에 적용되었는가?
- 어떤 HTTP endpoint를 제공하는가?
- Repository가 어떤 domain type과 ID type을 다루는가?
- QueryDSL pattern을 사용하는가?
- project 내부 type/package 의존 방향은 무엇인가?
- package layout, naming, injection 또는 endpoint style에 반복되는 convention이 있는가?

현재 Scanner는 main source 하나만 지원하며 test source, generated source, nested module은 탐색하지 않는다. Package Analyzer는 lexical MVP이므로 Java compiler 수준의 문법 또는 symbol resolution을 제공하지 않는다.

---

## 2. Semantic Analysis의 목적

Semantic Analysis는 source file의 단순 존재를 AI가 소비할 수 있는 근거 기반 의미 정보로 변환한다.

목표:

- symbol과 역할을 안정적인 ID로 표현
- role, endpoint, repository와 dependency의 판단 근거 보존
- 불확실한 해석을 사실처럼 단정하지 않음
- 부분 실패 중에도 usable result 반환
- Memory Bank가 Markdown 문장을 다시 추론하지 않고 구조화된 fact를 렌더링하도록 지원
- RAG가 package, type, endpoint, repository 단위로 안정적으로 chunking할 수 있도록 지원
- AI Agent가 변경 대상과 주변 convention을 검색할 수 있는 grounding 제공

Semantic Analysis 자체는 LLM을 사용하지 않는다. 모든 V1 결과는 local, deterministic static analysis로 생성한다.

---

## 3. 분석 대상과 비대상

### 분석 대상

- `ProjectAnalysis.java_sources.source_files`에 포함된 Java main source
- `PackageAnalysis`가 제공하는 file-package mapping
- Java top-level class, interface, enum, record, annotation type
- top-level type의 선언 modifier, annotation, extends/implements 관계
- import declaration과 알려진 project type으로 해석 가능한 reference
- Spring stereotype, web, configuration, persistence annotation
- Controller method의 Spring MVC mapping
- Spring Data repository inheritance와 대표 QueryDSL 사용 근거
- role/package/type 분포에서 반복 확인되는 project convention
- 각 결과의 source path, symbol, line/span 등 provenance

### 비대상

- source root 재탐색과 package 선언 재파싱
- test source, generated source, nested module, Kotlin source
- nested, local, anonymous class의 완전 분석
- bytecode, dependency JAR 또는 JDK classpath symbol solving
- Lombok/annotation processor가 생성하는 실제 member
- Spring runtime bean graph, proxy, reflection과 conditional activation
- Gradle/Maven 실행, application boot 또는 endpoint 호출
- method call graph, control-flow, data-flow, taint analysis
- 모든 generic type의 compiler-equivalent 해석
- custom composed annotation의 runtime semantics
- SpEL, property placeholder, 상수 계산과 동적 endpoint path 평가
- code quality score, architecture violation 판정 또는 자동 수정

---

## 4. Analyzer V1 계층과 책임 경계

```text
ProjectAnalysis (implemented baseline)
  │
  ├→ Java Source Facts
  │    ├→ Top-level Types
  │    ├→ Imports
  │    └→ Type Annotations
  │
  ├→ Role Analysis
  ├→ Endpoint Analysis
  ├→ Repository / QueryDSL Analysis
  ├→ Dependency Analysis
  └→ Convention Analysis
       │
       └→ SemanticAnalysis
```

### ProjectAnalysis 책임

- 프로젝트 root 검증
- build metadata와 기술 구성
- Java source discovery
- package declaration과 package grouping
- Phase 2.1~2.8 warning

기존 `ProjectAnalysis`에는 Semantic field를 추가하지 않는다. 기존 함수 signature, result field와 CLI 의미도 변경하지 않는다.

### SemanticAnalysis 책임

- 기존 source/package 결과를 의미 있는 source fact와 관계로 확장
- role, endpoint, repository, dependency, convention 결과 조합
- semantic component warning과 coverage 제공
- 각 결과에 deterministic evidence와 stable identity 제공

Semantic Analysis는 `ProjectAnalysis`를 수정하거나 그 결과를 복제해 다시 판정하지 않는다. Build Tool, Framework와 package는 선행 결과를 context로 사용할 뿐 재탐지하지 않는다.

### Orchestration 책임

향후 `SemanticAnalysisService`가 component 호출 순서와 warning 합산을 소유한다. 기존 `analyze_project()`는 그대로 유지한다.

Conceptual API:

```python
analyze_semantics(project: ProjectAnalysis) -> SemanticAnalysis
```

Phase 2.9에서는 이 API를 구현하거나 export하지 않는다.

### Analyzer V1 boundary

Analyzer V1의 완성 결과는 두 독립 결과의 조합이다.

```text
ProjectAnalysis + SemanticAnalysis
```

별도의 `AnalyzerV1Result` wrapper는 실제 소비자가 필요해질 때까지 만들지 않는다. Memory Bank mapper는 두 결과를 명시적으로 입력받는다.

---

## 5. 결과 모델

Phase 2.10에서 구현된 Source Facts의 핵심 구조는 다음과 같다. exact enum과 field는 `phase-02-10-java-source-facts.md`를 따른다.

```python
@dataclass(frozen=True)
class JavaImportInfo:
    name: str
    is_static: bool
    is_wildcard: bool
    declaration_line: int


@dataclass(frozen=True)
class JavaAnnotationInfo:
    name: str
    declaration_line: int


@dataclass(frozen=True)
class JavaTopLevelTypeInfo:
    name: str
    qualified_name: str
    kind: JavaTypeKind
    package_name: str | None
    source_file: Path
    declaration_line: int
    modifiers: tuple[JavaTypeModifier, ...]
    annotations: tuple[JavaAnnotationInfo, ...]


@dataclass(frozen=True)
class JavaFileFacts:
    source_file: Path
    package_name: str | None
    imports: tuple[JavaImportInfo, ...]
    top_level_types: tuple[JavaTopLevelTypeInfo, ...]
    status: JavaFileAnalysisStatus
    warnings: tuple[str, ...]


@dataclass(frozen=True)
class JavaSourceFacts:
    files: tuple[JavaFileFacts, ...]
    warnings: tuple[str, ...] = ()
```

Phase 2.10은 inheritance, member와 annotation argument를 모델에 넣지 않는다. 해당 fact가 승인되는 후속 Phase에서 독립 결과로 추가하며 placeholder를 만들지 않는다.

향후 role, endpoint와 dependency evidence가 공통 source range를 요구하면 다음과 같은 `SourceReference`를 해당 Phase에서 검토한다.

```python
@dataclass(frozen=True)
class SourceReference:
    path: Path
    start_line: int | None
    end_line: int | None
```

### Identity와 provenance

- project type의 기본 ID는 fully qualified name이다.
- default package type은 simple name을 ID로 사용하되 default-package 상태를 별도로 보존한다.
- method ID가 필요해지면 `qualified.type#method(parameter-types)`처럼 결정론적 signature를 사용한다.
- Phase 2.10의 `source_file`은 analyzer 내부 `Path`이며 Memory Bank 경계에서 project-relative POSIX 문자열로 변환한다.
- line/span을 확정할 수 없으면 `None`으로 두며 추측하지 않는다.

### Role 결과

Phase 2.11에서 구현된 exact model은 다음과 같다. annotation 목록과 세부 우선순위는 `phase-02-11-spring-semantic-role-classifier.md`를 따른다.

```python
@dataclass(frozen=True)
class RoleEvidence:
    role: SemanticRole
    kind: RoleEvidenceKind
    value: str
    strength: EvidenceStrength
    source_file: Path
    declaration_line: int


@dataclass(frozen=True)
class TypeRoleInfo:
    type_id: str
    source_file: Path
    declaration_line: int
    roles: tuple[SemanticRole, ...]
    evidence: tuple[RoleEvidence, ...]


@dataclass(frozen=True)
class RoleAnalysis:
    types: tuple[TypeRoleInfo, ...]
    warnings: tuple[str, ...] = ()
```

구현된 `SemanticRole`:

- `CONTROLLER`
- `SERVICE`
- `REPOSITORY`
- `ENTITY`
- `DTO`
- `CONFIGURATION`
- `EXCEPTION`
- `COMPONENT`
- `UNKNOWN`

분류되지 않은 type은 `UNKNOWN`을 단독으로 가진다. 하나의 type은 여러 역할을 가질 수 있으며 Classifier가 근거 없이 하나의 primary role을 강제하지 않는다.

구현된 evidence strength:

1. `EXPLICIT`: 명확히 해석된 annotation
2. `STRUCTURAL`: 현재 fact 범위에서 기존 후보를 보강하는 type kind
3. `CONVENTION`: package segment나 type name pattern

숫자 confidence percentage는 사용하지 않는다. 같은 입력에 대한 strength와 evidence가 항상 동일해야 한다.

### Endpoint 결과

Phase 2.12에서 구현된 exact model은 다음과 같다. mapping annotation, path/method 조합과 partial 정책은 `phase-02-12-api-endpoint-analyzer.md`를 따른다.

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

- 한 endpoint result는 HTTP method와 normalized path 한 조합이며 복수 값은 Cartesian product의 독립 fact로 보존한다.
- class-level `RequestMapping`과 method-level `RequestMapping`, `GetMapping`, `PostMapping`, `PutMapping`, `PatchMapping`, `DeleteMapping`을 literal 범위에서 결합한다.
- handler method ID는 parameter fact가 없으므로 `<type-id>#<method-name>@<line>` 형식이다.
- mapping annotation이 명확하면 Controller role이 `Unknown`이어도 endpoint를 반환하며, 확인된 Controller evidence는 별도 tuple로 연결한다.
- HTTP method 또는 path expression을 해석할 수 없으면 확인 가능한 조합만 유지하고 warning/coverage에 반영한다.
- runtime actuator endpoint, functional routing과 custom composed mapping은 V1 기본 범위가 아니다.

### Repository와 QueryDSL 결과

Phase 2.13에서 구현된 exact model의 핵심 구조는 다음과 같다. 지원 inheritance, generic 전파, category, relation과 warning의 상세 정책은 `phase-02-13-repository-querydsl-analyzer.md`를 따른다.

```python
@dataclass(frozen=True)
class RepositoryTypeInfo:
    type_id: str
    category: RepositoryCategory
    domain_type: str | None
    id_type: str | None
    source_file: Path
    declaration_line: int
    evidence: tuple[RepositoryEvidence, ...]
    role_evidence: tuple[RoleEvidence, ...]
    querydsl_evidence: tuple[QueryDslEvidence, ...]


@dataclass(frozen=True)
class RepositoryRelation:
    relation_id: str
    interface_type_id: str
    implementation_type_id: str
    kinds: tuple[RepositoryRelationKind, ...]
    source_file: Path
    declaration_line: int


@dataclass(frozen=True)
class QueryDslInfo:
    status: QueryDslStatus
    evidence: tuple[QueryDslEvidence, ...]


@dataclass(frozen=True)
class RepositoryAnalysis:
    repositories: tuple[RepositoryTypeInfo, ...]
    relations: tuple[RepositoryRelation, ...]
    querydsl: QueryDslInfo
    warnings: tuple[str, ...] = ()
```

구현된 Repository category는 다음과 같다.

- Spring Data Repository
- Custom Repository Interface
- Repository Implementation
- Unknown Repository-like Type

Spring Data base와 executor, custom base generic substitution, exact Repository annotation, prior role과 naming evidence를 함께 보존한다. QueryDSL은 단순 bool이 아니라 `Detected`, `Not detected`, `Unknown`을 구분하며 executor/support inheritance, Q-type와 `JPAQueryFactory` import/lexical usage provenance를 반환한다. build dependency 탐지는 기존 Build Tool Detector 책임이 아니며 별도 승인 없이는 build parser를 확장하지 않는다.

### Dependency 결과

Phase 2.14에서 구현된 exact model은 다음과 같다. 이번 구현 범위는 import와 direct hierarchy이며 상세 resolution과 partial 정책은 `phase-02-14-type-dependency-analyzer.md`를 따른다.

```python
@dataclass(frozen=True)
class TypeDependencyEvidence:
    source_file: Path
    declaration_line: int
    reference_name: str


@dataclass(frozen=True)
class TypeDependency:
    dependency_id: str
    source_type_id: str
    target_type_id: str | None
    target_name: str
    kind: TypeDependencyKind
    resolution: TypeReferenceResolution
    evidence: tuple[TypeDependencyEvidence, ...]


@dataclass(frozen=True)
class TypeDependencyAnalysis:
    dependencies: tuple[TypeDependency, ...]
    warnings: tuple[str, ...] = ()
```

구현된 dependency kind:

- `IMPORT`
- `EXTENDS`
- `IMPLEMENTS`

모든 fact는 `Project`, `External`, `Unresolved` resolution을 명시한다. project 내부 type으로 하나만 안정적으로 해석된 reference에만 `target_type_id`를 부여한다. wildcard import, 같은 simple name 충돌과 simple external hierarchy는 임의로 project type에 연결하지 않는다. Annotation과 endpoint signature dependency는 이번 승인 범위에 포함하지 않으며 필요 시 별도 Phase에서 입력 계약을 다시 확정한다. method call과 runtime bean dependency는 V1 graph에 포함하지 않는다.

### Convention 결과

```python
@dataclass(frozen=True)
class ConventionEvidence:
    value: str
    occurrences: int
    examples: tuple[str, ...]


@dataclass(frozen=True)
class ConventionAnalysis:
    base_packages: tuple[str, ...]
    package_layout: PackageLayout
    naming: tuple[NamingConvention, ...]
    endpoint_path_style: ConventionEvidence | None
    warnings: tuple[str, ...] = ()
```

V1에서 우선 추출할 convention:

- 공통 base package
- layer-based, feature-based, mixed package layout
- 역할별 type suffix/prefix
- DTO의 `Request`, `Response`, `Dto` naming
- Repository custom/implementation naming pair
- endpoint path에서 반복되는 naming/casing style

Convention은 하나의 예시에서 추론하지 않는다. 최소 evidence count와 conflict 정책은 구현 Phase에서 fixture를 통해 확정한다. 충분한 반복이 없으면 `Unknown` 또는 빈 결과를 반환한다.

constructor/field injection style은 member/field fact가 별도 Phase에서 확정된 뒤 추가할 수 있다. Phase 2.15가 이를 위해 source를 독립적으로 재파싱하지 않는다.

### 최종 SemanticAnalysis

```python
@dataclass(frozen=True)
class AnalysisCoverage:
    discovered_files: int
    analyzed_files: int
    partial_files: int
    skipped_files: int


@dataclass(frozen=True)
class SemanticAnalysis:
    source_facts: JavaSourceFacts
    roles: RoleAnalysis
    endpoints: EndpointAnalysis
    repositories: RepositoryAnalysis
    dependencies: DependencyAnalysis
    conventions: ConventionAnalysis
    coverage: AnalysisCoverage
    warnings: tuple[str, ...] = ()
```

각 component result를 중첩해 evidence와 component warning을 보존한다. flattened count는 Memory Bank mapper나 presentation이 필요할 때 계산하며 source of truth로 중복 저장하지 않는다.

---

## 6. 분석 component 책임

### Java Source Facts Analyzer

입력:

- `JavaSourceInfo`
- `PackageAnalysis`

책임:

- Package Analysis의 file-package mapping 재사용
- import, top-level type, modifier와 annotation fact 추출
- type index와 source reference 생성

비책임:

- source file 재탐색
- package 선언 재판정
- 역할, endpoint 또는 convention 판정
- nested/local/anonymous type 완전 분석

### Spring Semantic Role Classifier

입력:

- Java Source Facts

책임:

- exact annotation, 제한적 type kind와 package/name evidence를 역할별로 평가
- evidence와 strength를 보존
- 여러 역할과 충돌을 결정론적으로 반환

Classifier는 `PackageAnalysis`와 `FrameworkInfo`를 별도로 받지 않는다. package와 import는 `JavaSourceFacts`의 provenance를 사용하며 Framework Detector의 값을 읽거나 재작성하지 않는다.

대표 evidence:

| Role | Explicit/Structural evidence | Convention fallback |
|---|---|---|
| Controller | `@RestController`, `@Controller` | controller package/name |
| Service | `@Service` | service package/name |
| Repository | `@Repository` | repository package/name |
| Entity | `@Entity`, `@Table` | entity package/name |
| DTO | convention 후보에 대한 record 보강 | dto/request/response package/name |
| Configuration | `@Configuration` | config package/name |
| Exception | 현재 explicit evidence 없음 | exception suffix/package |
| Component | `@Component` | component package/name |

정확한 FQN 또는 exact non-wildcard import만 explicit evidence로 인정한다. simple-name-only, wildcard, custom meta-annotation은 임의 해석하지 않는다. 구체적인 annotation 목록, role precedence와 warning 정책은 Phase 2.11 문서가 소유한다.

### Spring Annotation Analyzer

Spring annotation은 별도 최종 silo가 아니라 source fact와 semantic component가 공유하는 evidence이다.

- exact import 또는 fully qualified annotation은 가장 강한 resolution이다.
- wildcard import나 simple-name-only match는 낮은 strength 또는 unresolved로 유지한다.
- 같은 이름의 사용자 annotation을 Spring annotation으로 단정하지 않는다.
- annotation argument는 literal과 확인 가능한 token만 구조화한다.
- custom meta-annotation 의미 해석은 V1에서 수행하지 않는다.

### API Endpoint Analyzer

- `JavaSourceFacts`와 `RoleAnalysis`를 소비한다.
- 현재 Source Facts에 method annotation/signature와 annotation argument가 없으므로 known source file을 다시 읽어 endpoint에 필요한 최소 lexical fact만 내부 추출한다.
- known top-level type의 identity와 declaration line을 anchor로 사용하며 package, import와 type identity를 재판정하지 않는다.
- class-level prefix와 method-level path를 literal 범위에서 결합한다.
- handler method identity, HTTP method, normalized path와 mapping/Controller provenance를 반환한다.
- Controller role은 gate가 아니며 mapping annotation이 endpoint 존재의 직접 근거이다.
- property placeholder나 constant expression은 실행하지 않는다.
- annotation이 일부만 해석되면 endpoint partial result를 유지한다.
- 공개 범용 Java Member Facts와 external AST는 만들지 않는다. 둘 이상의 후속 component가 같은 method fact를 실제로 공유할 때 별도 Phase/ADR에서 재평가한다.

### Repository and QueryDSL Analyzer

- Repository role, imports, type hierarchy와 relevant source fact를 소비한다.
- Spring Data generic arguments에서 확인 가능한 domain/ID type을 추출한다.
- custom repository interface/implementation pair를 naming과 implements 관계로 연결한다.
- QueryDSL 근거를 독립적으로 수집하고 status를 반환한다.
- build file dependency를 임의로 재파싱하거나 generated Q type을 탐색하지 않는다.

### Type Dependency Analyzer

- `JavaSourceFacts`의 project type index를 기준으로 reference를 resolve한다.
- import와 direct extends/implements만 수집한다.
- project, external, unresolved reference를 한 immutable fact model에서 명시적으로 구분한다.
- generic argument, annotation과 endpoint signature reference는 분석하지 않는다.
- call graph나 DI runtime graph를 만들지 않는다.

### Project Convention Analyzer

- 앞 component 결과만 집계하며 source를 다시 parsing하지 않는다.
- 반복 evidence, 예시와 conflict를 함께 반환한다.
- 프로젝트에 존재하지 않는 “권장 convention”을 강요하지 않는다.
- 관찰과 평가를 분리하며 clean architecture score를 만들지 않는다.

### Semantic Analysis Service

- component 호출 순서와 동일 객체 전달
- warning/coverage 합산
- immutable `SemanticAnalysis` 조합
- parser와 classifier 세부 정책을 복제하지 않음
- CLI, Rich, Memory Bank Markdown에 의존하지 않음

---

## 7. 단계별 dependency

```text
ProjectAnalysis
  │
  └─ Java Source Facts
       │
       ├─ Type/Annotation Index ───────────────┐
       │                                      │
       ├─ Role Analysis ──────┬─ Endpoints    │
       │                      └─ Repositories │
       │                                      │
       ├─ Imports ─────────────────── Dependencies┤
       │                                      │
       └─ all stable facts ────── Conventions│
                                              │
                                              └─ SemanticAnalysis
```

Dependency rules:

1. 모든 component는 Scanner가 선택한 source file만 사용한다.
2. package name은 `PackageAnalysis`가 authoritative하다.
3. type identity가 정해진 뒤 role과 graph edge를 만든다.
4. endpoint와 repository는 role 하나만을 유일한 gate로 사용하지 않고 annotation/hierarchy evidence도 함께 보존한다.
5. convention은 semantic facts가 충분히 쌓인 뒤 마지막에 계산한다.
6. Memory Bank mapping은 분석이 끝난 뒤 수행한다.

---

## 8. Warning과 Partial Result 정책

### 정상 빈 결과

- Java source file이 없음
- 지원 top-level type이 없음
- 특정 role, endpoint, repository 또는 QueryDSL evidence가 없음

evidence가 없는 상태와 분석 실패를 구분한다. 분석이 완전하게 수행된 뒤 evidence가 없으면 `NOT_DETECTED` 또는 빈 tuple이며 warning이 아니다.

### Warning과 부분 결과

다음은 해당 file/symbol만 partial 또는 skip하고 전체 분석을 계속한다.

- source file read/decode 실패
- balanced delimiter 또는 지원 declaration parse 실패
- duplicate fully qualified type
- annotation target/argument 일부 미해석
- wildcard/simple name 충돌로 reference resolution 실패
- endpoint path나 Repository generic argument 일부 미해석
- component가 필요한 source fact의 coverage 부족

### Warning noise 제한

- 외부 library import라는 이유만으로 warning을 만들지 않는다.
- 지원하지 않는 모든 Java syntax에 warning을 하나씩 만들지 않는다.
- 결과의 의미나 coverage가 실제로 손실될 때만 warning을 만든다.
- unresolved reference 목록은 구조화된 결과로 보존하고, 요약 warning은 정책상 필요한 경우에만 추가한다.

### 합산 순서

권장 warning 순서:

1. Java Source Facts
2. Role Analysis
3. Endpoint Analysis
4. Repository/QueryDSL Analysis
5. Dependency Analysis
6. Convention Analysis

`ProjectAnalysis.warnings`는 수정하지 않는다. Memory Bank quality section에서 Project와 Semantic warning을 별도 collection으로 전달한다.

### Coverage

- `discovered_files`: `JavaSourceInfo.source_files` 수
- `analyzed_files`: 필요한 baseline fact를 정상 추출한 file 수
- `partial_files`: 일부 fact만 추출된 file 수
- `skipped_files`: 읽기 또는 baseline parsing 실패로 제외된 file 수

합계와 중복 정책은 구현 Phase에서 명시한다. coverage는 confidence percentage가 아니라 처리 범위 정보이다.

---

## 9. 결정론적 결과 정책

- source file: project-relative POSIX path 오름차순
- type: fully qualified name, source path, source position 순
- annotation/import: source position 순, 값이 같은 중복은 문서화된 정책으로 제거
- role: enum 고정 순서
- endpoint: normalized path, HTTP method, handler method ID 순
- repository: type ID 순
- graph edge: source type ID, target type ID, dependency kind 순
- convention: convention kind 고정 순서, example path/type ID 순
- warning: component 순서와 source/symbol 처리 순서
- collection: immutable tuple

결과에는 현재 시간, 분석 소요 시간, random ID, absolute host-specific serialization, filesystem iteration 순서 또는 locale-sensitive 정렬을 넣지 않는다.

### Stable evidence

- source line은 1-based로 표현한다.
- path는 Analyzer 내부 `Path`, portable output에서는 project-relative POSIX string이다.
- evidence example 수를 제한해야 하면 전체 정렬 후 앞에서 고정 개수만 선택한다.
- 같은 simple name이 여러 package에 존재하면 FQN으로 구분하고 임의 선택하지 않는다.

---

## 10. Parsing 방식 비교와 도입 시점

| 방식 | 장점 | 한계 | 권장 사용 시점 |
|---|---|---|---|
| Regex | 구현이 작고 빠르며 좁은 literal pattern에 적합 | nesting, comments, text block, generics, multiline 선언과 context에 취약 | 이미 경계가 확정된 단순 token 후보 또는 build metadata 수준 |
| Lexical analysis | comment/literal을 안전하게 분리하고 token, brace depth, top-level 경계를 다룰 수 있음. 외부 dependency가 없음 | full Java grammar, symbol resolution, 복잡한 annotation/generic/method syntax에서 유지보수 비용 증가 | Phase 2.10의 narrow V1 source facts와 제한된 Spring pattern |
| AST | 문법 tree, nested declaration, method signature와 annotation 구조 정확도가 높음 | 외부 dependency, Java version 대응, error recovery, 성능, license와 adapter 책임이 추가됨 | lexical fixture에서 반복 실패가 확인되고 정확한 구조 분석이 제품 요구가 될 때 별도 평가 |

### Dependency-free 비교 기준

Phase 2.10 fixture는 Python 표준 기능과 작은 lexical utility가 승인된 top-level 범위에 충분함을 확인했다.

- comment, string, character, text block masking
- token boundary
- brace/parenthesis depth
- top-level declaration span
- import와 annotation의 narrow extraction

regex는 lexical 단계가 확정한 안전한 substring 안에서만 보조적으로 사용하는 방안을 비교한다. 전체 Java file을 독립 regex 집합으로 해석하는 방식은 false positive와 context 손실 위험을 fixture로 측정한다.

### AST 도입 gate

다음 조건 중 하나 이상이 실제 fixture와 issue로 반복 확인될 때 별도 Phase/ADR을 연다.

- 지원해야 하는 Java syntax를 lexical 방식으로 안정적으로 구분하지 못함
- generic/inheritance/method signature 오분류가 endpoint 또는 repository 결과를 지속적으로 손상함
- nested type 또는 annotation expression이 제품 필수 요구가 됨
- parser utility의 복잡도와 회귀 범위가 외부 AST adapter보다 커짐
- Java version별 syntax 대응이 수동 lexical policy로 유지하기 어려움

평가 항목:

- 지원 Java version과 error recovery
- pure local/offline 동작
- license와 공급망 영향
- Python integration 방식과 성능
- malformed/partial source 처리
- deterministic output
- 기존 conceptual model로의 adapter 가능성

Phase 2.9에서는 lexical 또는 AST 채택, library 후보, version과 dependency 도입을 확정하지 않는다. Phase 2.10 전용 문서 또는 별도 ADR이 대표 fixture와 위 gate를 근거로 선택해야 한다.

---

## 11. Phase 2.10 이후 권장 구현 순서

### Phase 2.10 — Java Source Facts / Top-Level Type Analyzer — 완료

- 대표 Java fixture로 regex/lexical/AST 접근의 적합성을 확인하고 parsing 방식 결정
- `JavaSourceInfo`와 `PackageAnalysis` 소비
- import, top-level type kind/name/modifier와 type annotation fact
- stable type ID와 source reference
- lexical masking, token과 brace/parenthesis depth의 최소 범위
- 역할, endpoint, repository 판정 제외

### Phase 2.11 — Spring Semantic Role Classifier — 완료

- `JavaSourceFacts` 단일 입력과 source 무재파싱
- exact Spring/JPA annotation resolution
- Controller, Service, Repository, Entity, DTO, Configuration, Exception, Component와 Unknown role
- explicit/structural/convention evidence와 strength
- 복수 역할, conflict, coverage warning과 stable provenance
- API endpoint와 QueryDSL 분석 제외

### Phase 2.12 — API Endpoint Analyzer — 완료

- `JavaSourceFacts + RoleAnalysis` 입력과 endpoint-scoped lexical extraction
- Spring MVC/WebFlux type/method mapping과 exact annotation resolution
- `value`, `path`, `method`, 복수 조합과 normalized path
- stable endpoint/handler ID와 mapping/Controller provenance
- malformed, duplicate, collision과 coverage warning
- runtime routing과 OpenAPI generation 제외

### Phase 2.13 — Repository and QueryDSL Analyzer — 완료

- Spring Data와 project-local custom repository inheritance 및 제한적 generic 전파
- domain/ID type, custom interface/implementation relation과 stable type provenance
- QueryDSL executor/support, Q-type와 `JPAQueryFactory` evidence 및 detection status
- DB schema와 query semantic 분석 제외

### Phase 2.14 — Type Dependency Analyzer — 완료

- project type index 기반 compilation-unit import와 direct hierarchy fact
- project/external/unresolved resolution, stable dependency ID와 provenance
- generic argument, annotation/signature/member/body reference 제외
- method call/DI runtime graph 제외

### Phase 2.15 — Project Convention Analyzer

- package layout과 naming convention
- 반복 관찰 가능한 endpoint/repository style
- evidence threshold와 conflict policy
- style 평가나 자동 교정 제외

### Phase 2.16 — Semantic Analysis Service

- component orchestration
- `SemanticAnalysis`, coverage와 warning 합산
- existing `analyze_project()`와 CLI 변경 없음
- Memory Bank rendering 제외

### Phase 3.1 — Memory Bank Input Mapper and Renderer

- `ProjectAnalysis + SemanticAnalysis`를 versioned `MemoryBankInput`으로 변환
- deterministic Markdown artifact 생성
- embedding/RAG indexing 제외

각 Phase 시작 전에 전용 문서가 exact API, model과 supported syntax를 확정한다. 순서 변경은 선행 dependency와 사용자 우선순위를 검토해 roadmap에서 명시적으로 갱신한다.

---

## 12. YAGNI: 지금 구현하지 않을 항목

- `SemanticAnalysis` placeholder를 기존 모델에 추가
- parser interface hierarchy, registry와 plugin system
- AST library adapter 또는 여러 parser backend
- 전체 Java grammar와 compiler symbol table
- 모든 Spring module annotation 지원
- annotation meta-model과 custom composed annotation expansion
- nested/local/anonymous type의 완전한 semantic model
- method body, call graph, transaction propagation, data-flow
- architectural layer violation score
- ML/LLM 역할 classifier와 확률 confidence
- Git history, author 또는 commit 기반 convention
- live application endpoint discovery
- Memory Bank Markdown/JSON serializer
- embedding과 vector database

---

## 13. Memory Bank, RAG와 AI Agent 연결

Semantic Analysis는 Markdown이나 embedding을 만들지 않고 provenance가 있는 facts를 반환한다.

```text
ProjectAnalysis ─┐
                 ├→ MemoryBankInput → Markdown renderer
SemanticAnalysis┘                    → RAG chunk builder
                                      → AI Agent context
```

- Memory Bank는 project overview, packages/types, endpoints, data access, dependency와 conventions 문서를 만들 수 있다.
- RAG는 type ID, package, role, endpoint와 source path를 metadata로 사용해 stable chunk를 만든다.
- AI Agent는 role과 convention의 evidence를 확인하고 변경 대상과 주변 type을 선택한다.
- warning과 coverage는 AI가 누락된 분석을 사실 부재로 오해하지 않게 한다.
- AI가 생성한 설명이나 추론은 deterministic analyzer fact와 분리한다.

상세 입력 구조와 rendering boundary는 `docs/architecture/memory-bank.md`를 따른다.
