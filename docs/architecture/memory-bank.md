# Memory Bank Architecture

## 목적

이 문서는 `ProjectAnalysis`와 향후 `SemanticAnalysis`를 Memory Bank, RAG와 AI Agent가 소비할 수 있는 구조로 전달하는 경계를 정의한다.

Phase 2.9에서는 입력 구조만 설계한다. Memory Bank 파일, serializer, renderer, embedding 또는 index를 구현하지 않는다.

---

## 1. Memory Bank의 역할

Memory Bank는 analyzer fact를 사람이 읽을 수 있고 AI가 안정적으로 검색할 수 있는 project-local knowledge artifact로 변환한다.

책임:

- 분석 시점의 project fact snapshot 보존
- structure와 semantic 결과를 주제별 문서로 렌더링
- 모든 중요한 주장에 source symbol/path provenance 연결
- partial analysis와 warning 공개
- RAG chunk와 AI Agent context의 안정적인 source 제공

비책임:

- source discovery, package parsing 또는 semantic classification
- analyzer 결과 수정이나 누락 fact 추측
- embedding, vector similarity 또는 reranking
- AI 자연어 추론을 deterministic fact로 승격
- source code 또는 build file 수정
- runtime application state 저장

---

## 2. Architecture 경계

```text
ProjectAnalysis ─────────┐
                         ├→ Memory Bank Input Mapper
SemanticAnalysis ────────┘         │
                                   └→ MemoryBankInput
                                         ├→ Markdown Renderer
                                         ├→ RAG Chunk Builder
                                         └→ AI Agent Context Builder
```

### Analyzer

- local source/build fact와 semantic 관계를 결정론적으로 생성
- frozen domain result와 warning/coverage 반환
- Markdown section, prompt 또는 vector metadata를 알지 않음

### Memory Bank Input Mapper

- 두 analyzer result를 portable, versioned structure로 변환
- absolute `Path`, enum과 dataclass를 storage-safe 값으로 정규화
- presentation 문장을 만들지 않음
- source of truth를 다시 분석하거나 분류하지 않음

### Renderer

- `MemoryBankInput`을 deterministic Markdown 또는 향후 승인된 format으로 표현
- 누락 fact를 prose로 추론하지 않음
- section, link와 table formatting 소유

### RAG Chunk Builder

- 동일 input을 package/type/endpoint/repository/convention 단위로 chunking
- stable chunk ID와 metadata 생성
- embedding provider나 vector database 선택은 별도 Phase 책임

---

## 3. Memory Bank 입력 원칙

### Facts before prose

Memory Bank 경계는 자연어 설명보다 구조화된 fact를 우선한다. Renderer가 문장을 생성할 수 있지만 원본 fact와 provenance를 보존해야 한다.

### Portable paths

- project root 자체를 절대 경로로 저장하지 않는다.
- source/build file은 project-relative POSIX path를 사용한다.
- project 밖의 경로가 입력에 남아 있으면 portable path로 가장하지 않고 quality warning으로 전달한다.

### Stable identity

- project type: fully qualified name
- package: package name, default package는 명시적 sentinel 또는 `None`
- method: deterministic qualified signature
- endpoint: handler method ID와 normalized method/path 조합
- graph edge: source ID, target ID, dependency kind

### Versioned schema

- `schema_version`은 serialization contract version이다.
- Analyzer package version이나 현재 시간과 혼동하지 않는다.
- schema migration framework는 실제 두 번째 schema가 필요할 때 추가한다.

### No volatile metadata

기본 input에는 다음을 넣지 않는다.

- 생성 시각
- 실행 시간
- random UUID
- host username 또는 절대 home path
- local JDK/Ollama 상태
- filesystem iteration 순서

필요한 운영 metadata는 content hash와 분리된 manifest에서 별도 설계한다.

---

## 4. 권장 MemoryBankInput 구조

다음은 conceptual schema이다. Phase 3.1 전에는 Python model이나 JSON schema로 구현하지 않는다.

```python
@dataclass(frozen=True)
class MemoryBankInput:
    schema_version: str
    project: MemoryProjectSummary
    structure: MemoryProjectStructure
    semantics: MemorySemanticSummary
    quality: MemoryAnalysisQuality
```

### Project summary

```python
@dataclass(frozen=True)
class MemoryProjectSummary:
    project_name: str
    build_tool: str
    build_files: tuple[str, ...]
    framework: str
    java_version: str | None
```

Source:

- `BuildMetadata`
- `BuildInfo`
- `ValidatedProject.build_files`
- `FrameworkInfo`
- `JavaVersionInfo`

Build Tool, Framework 또는 Java Version을 Memory mapper가 다시 탐지하지 않는다.

### Project structure

```python
@dataclass(frozen=True)
class MemoryProjectStructure:
    source_roots: tuple[str, ...]
    source_files: tuple[str, ...]
    packages: tuple[MemoryPackageInfo, ...]
```

```python
@dataclass(frozen=True)
class MemoryPackageInfo:
    package_name: str | None
    source_files: tuple[str, ...]
    type_ids: tuple[str, ...]
```

Source:

- `JavaSourceInfo`
- `PackageAnalysis`
- `JavaSourceFacts`

`type_ids`는 Semantic Analysis가 없는 경우 빈 tuple이 될 수 있다. mapper는 path에서 type을 추측하지 않는다.

### Semantic summary

```python
@dataclass(frozen=True)
class MemorySemanticSummary:
    types: tuple[MemoryTypeInfo, ...]
    endpoints: tuple[MemoryEndpointInfo, ...]
    repositories: tuple[MemoryRepositoryInfo, ...]
    dependencies: tuple[MemoryDependencyInfo, ...]
    conventions: tuple[MemoryConventionInfo, ...]
```

#### Type

```python
@dataclass(frozen=True)
class MemoryTypeInfo:
    type_id: str
    kind: str
    package_name: str | None
    source_path: str
    roles: tuple[str, ...]
    annotations: tuple[str, ...]
    supertypes: tuple[str, ...]
    evidence: tuple[MemoryEvidence, ...]
```

#### Endpoint

```python
@dataclass(frozen=True)
class MemoryEndpointInfo:
    endpoint_id: str
    handler_type_id: str
    handler_method_id: str
    http_methods: tuple[str, ...]
    paths: tuple[str, ...]
    request_types: tuple[str, ...]
    response_type: str | None
    evidence: tuple[MemoryEvidence, ...]
```

Phase 2.12의 `ApiEndpointInfo`는 HTTP method/path 한 조합을 하나의 stable endpoint fact로 반환한다. Phase 3.1 mapper는 이를 그대로 portable path로 변환하거나 동일 handler 기준으로 결정론적으로 grouping할 수 있지만, 분석되지 않은 request/response type을 임의로 채우지 않는다.

#### Repository

```python
@dataclass(frozen=True)
class MemoryRepositoryInfo:
    type_id: str
    category: str
    domain_type: str | None
    id_type: str | None
    querydsl_evidence: tuple[MemoryEvidence, ...]
```

Phase 2.13의 `RepositoryTypeInfo.type_id`는 기존 top-level stable ID를 그대로 사용한다. Phase 3.1 mapper는 category, domain/ID와 repository/querydsl evidence를 portable source reference로 변환하고, `RepositoryRelation`의 custom interface/implementation edge를 dependency 또는 repository relation record로 손실 없이 옮긴다. `QueryDslInfo.status`의 `Unknown`을 evidence 부재로 축약하지 않는다.

#### Dependency

```python
@dataclass(frozen=True)
class MemoryDependencyInfo:
    source_type_id: str
    target_type_id: str
    kind: str
    evidence: tuple[MemoryEvidence, ...]
```

Phase 2.14의 `TypeDependency` 중 `Project` resolution은 위 internal dependency로 직접 mapping할 수 있다. `External`과 `Unresolved`는 `target_type_id`를 임의 생성하지 않고 target spelling, resolution과 evidence를 analysis-quality/reference boundary에 보존한다. Import fact는 실제 identifier 사용을 증명하지 않으므로 renderer도 사용 관계로 표현하지 않는다.

#### Convention

```python
@dataclass(frozen=True)
class MemoryConventionInfo:
    kind: str
    value: str
    occurrences: int
    examples: tuple[str, ...]
```

### Evidence

```python
@dataclass(frozen=True)
class MemoryEvidence:
    source_path: str
    symbol_id: str | None
    start_line: int | None
    end_line: int | None
    kind: str
    value: str
```

Evidence는 analyzer가 제공한 provenance를 portable representation으로 옮긴다. Renderer가 line number나 symbol을 새로 추측하지 않는다.

### Analysis quality

```python
@dataclass(frozen=True)
class MemoryAnalysisQuality:
    project_warnings: tuple[str, ...]
    semantic_warnings: tuple[str, ...]
    discovered_files: int
    analyzed_files: int
    partial_files: int
    skipped_files: int
    unresolved_reference_count: int
```

quality는 AI와 사용자에게 분석 범위를 알린다. warning을 제거하거나 하나의 자연어 summary로 덮어쓰지 않는다.

---

## 5. 입력 생성 정책

Conceptual API:

```python
build_memory_bank_input(
    project: ProjectAnalysis,
    semantics: SemanticAnalysis,
) -> MemoryBankInput
```

Phase 2.9에서는 구현하지 않는다.

정책:

1. mapper는 두 입력을 동일 분석 snapshot의 결과로 간주한다.
2. project root 기준으로 모든 path를 상대화한다.
3. tuple을 유지하고 architecture 문서의 sort key로 정렬한다.
4. enum은 stable value로 변환한다.
5. 중복 count를 source of truth로 저장하지 않고 필요한 summary만 명시적으로 계산한다.
6. unresolved/partial fact를 누락시키지 않고 quality에 반영한다.
7. source 내용을 다시 읽지 않는다.
8. 역할, endpoint, dependency 또는 convention을 다시 판정하지 않는다.

입력 snapshot consistency 검증이 필요하면 Phase 3.1에서 최소 contract를 설계한다. content hash, cache invalidation과 incremental update는 현재 scope가 아니다.

---

## 6. 권장 Memory Bank 문서 구성

Renderer가 처음 지원할 수 있는 최소 문서 집합:

```text
memory-bank/
├── project-overview.md
├── architecture.md
├── api-endpoints.md
├── data-access.md
├── conventions.md
└── analysis-quality.md
```

### `project-overview.md`

- Project Name, Build Tool, Framework, Java Version
- source/package/type 요약
- 분석 coverage

### `architecture.md`

- package와 top-level type
- 역할별 type
- 내부 dependency 관계 요약
- package layout convention

### `api-endpoints.md`

- HTTP method/path
- handler type/method
- 확인 가능한 request/response type
- unresolved mapping 표시

### `data-access.md`

- Repository type과 domain/ID type
- Spring Data/custom pattern
- QueryDSL status와 evidence

### `conventions.md`

- package layout
- 역할 naming
- DTO/Repository naming
- 확인 가능한 endpoint/repository style
- 각 convention의 evidence count와 examples

### `analysis-quality.md`

- project/semantic warning
- coverage
- skipped/partial file
- unresolved reference 수
- Analyzer V1의 known limitation

문서 수는 실제 Phase 3 사용성과 중복을 확인해 줄일 수 있다. 같은 fact를 여러 문서에 완전히 복제하지 않고 stable link 또는 짧은 summary를 사용한다.

---

## 7. 결정론적 rendering 정책

- document와 section 순서를 고정한다.
- project structure는 package/type ID 순으로 정렬한다.
- endpoint는 normalized path, HTTP method, handler ID 순으로 정렬한다.
- repository와 dependency는 stable type ID 순으로 정렬한다.
- convention example은 전체 정렬 후 고정 개수만 선택한다.
- 빈 section은 renderer 정책에 따라 생략하거나 “Not detected”로 표시하되 schema fact를 변경하지 않는다.
- warning과 coverage를 숨기지 않는다.
- 생성 시각을 content에 넣지 않는다.
- 같은 `MemoryBankInput`은 byte-level로 동일한 결과를 생성하는 것을 목표로 한다.

Markdown renderer의 exact heading과 table format은 Phase 3.1 문서에서 확정한다.

---

## 8. Partial result와 갱신 정책

### Partial result

- Semantic Analysis가 일부 file을 건너뛰어도 정상 분석 fact를 렌더링한다.
- partial/skipped 수와 warning을 quality 문서에 명확히 표시한다.
- `UNKNOWN`을 `NOT_DETECTED`로 바꾸지 않는다.
- endpoint path 일부만 해석된 경우 handler fact와 unresolved 상태를 함께 보존한다.

### Snapshot

Memory Bank는 analyzer 결과 한 번의 snapshot이다. Phase 3.1 MVP는 전체 deterministic regeneration을 우선한다.

현재 구현하지 않는다.

- file-level incremental update
- stale document merge
- user-edited section 보존
- semantic diff와 migration
- cache/content hash

이 항목은 실제 project 규모에서 전체 재생성 비용이 문제가 될 때 설계한다.

---

## 9. RAG 연결

RAG는 rendered Markdown 전체를 임의 길이로 자르기보다 `MemoryBankInput`의 semantic unit을 활용한다.

권장 chunk 단위:

- project overview
- package
- top-level type
- API endpoint 또는 Controller
- Repository/data-access type
- convention kind
- dependency neighborhood
- analysis quality

권장 stable chunk ID:

```text
project:overview
package:<package-name>
type:<fully-qualified-name>
endpoint:<handler-method-id>:<http-method>:<path>
repository:<fully-qualified-name>
convention:<kind>
quality:analysis
```

Metadata:

- project name
- package name
- type ID
- semantic roles
- source paths
- endpoint method/path
- warning/partial flag
- schema version

RAG phase가 소유할 책임:

- chunk size와 overlap
- embedding model
- vector store
- retrieval/reranking
- update/index lifecycle

Memory Bank architecture는 특정 embedding provider나 vector database를 선택하지 않는다.

---

## 10. AI Agent 연결

AI Agent는 Memory Bank fact를 다음 용도로 사용할 수 있다.

- 변경 요청과 관련된 role/type/package 검색
- 기존 endpoint와 Repository pattern 확인
- 새 type의 package와 naming convention 선택
- dependency 방향과 영향 범위 확인
- 분석 coverage가 낮은 영역에서 추가 확인 요청

안전 원칙:

- Agent는 analyzer evidence와 AI 추론을 구분한다.
- warning 또는 partial coverage가 있으면 “없음”으로 단정하지 않는다.
- convention evidence가 부족하면 project rule처럼 강제하지 않는다.
- source 수정 전 실제 관련 file을 다시 읽어 current state를 확인한다.
- Memory Bank는 authorization, validation 또는 source of execution truth를 대체하지 않는다.

---

## 11. YAGNI

현재 설계하거나 구현하지 않는다.

- 여러 storage backend abstraction
- Markdown/JSON/YAML 동시 renderer
- schema registry와 migration engine
- incremental cache와 file watcher
- vector database와 embedding provider
- prompt template catalog
- knowledge graph database
- remote synchronization 또는 cloud Memory Bank
- user annotation merge system
- automatic architecture score
- LLM-generated project summary를 analyzer fact에 포함

---

## 12. 구현 연결

Phase 2.10~2.16이 Semantic Analysis를 완성한 뒤 Phase 3.1에서 다음을 구현한다. Phase 2.13까지 source facts, role, endpoint와 repository/QueryDSL component 결과가 구현되었다.

1. exact `MemoryBankInput` model과 schema version 확정
2. mapper의 path normalization과 ordering
3. deterministic Markdown renderer
4. project/semantic warning과 coverage rendering
5. temporary project 기반 regeneration test

RAG indexing은 Memory Bank MVP가 안정된 다음 별도 Phase에서 시작한다.
