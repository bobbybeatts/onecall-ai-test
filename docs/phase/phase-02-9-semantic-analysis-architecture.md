# Phase 2.9 — Semantic Analysis Architecture

## 목적

Phase 2.1~2.8의 `ProjectAnalysis` 이후에 필요한 Java 의미 분석 정보를 정의하고, Analyzer V1이 Memory Bank로 전달할 구조와 후속 구현 순서를 확정한다.

이번 Phase는 설계 전용 Phase이다. 기능 코드, 테스트 코드, public API 또는 dependency를 추가하지 않는다.

---

## 배경

현재 Project Analyzer는 다음 사실을 결정론적으로 제공한다.

- 검증된 프로젝트 root와 build file
- Build Tool과 Project Name
- Framework와 Java Version
- 지원 Java source root와 source file
- package 선언과 package별 source file
- 각 단계의 warning

이 결과는 프로젝트의 물리적 구조와 기본 기술 구성을 설명하지만, AI가 코드의 역할과 관계를 이해하기에는 부족하다. 예를 들어 어떤 type이 Controller인지, endpoint가 무엇인지, Repository가 어떤 Entity를 다루는지, package 간 의존 방향이 어떤지는 아직 알 수 없다.

---

## 설계 범위

- Java top-level type 분석 경계
- Spring/Jakarta annotation fact와 역할 분류 정책의 구조
- import와 type dependency 관계 모델
- API endpoint 분석 구조
- Spring Data Repository와 QueryDSL pattern 분석 구조
- 프로젝트 convention 추출 구조
- immutable Semantic Analysis 결과 모델 권장안
- `ProjectAnalysis`와 `SemanticAnalysis`의 책임 경계
- warning, partial result, coverage와 결정론 정책
- Memory Bank 입력 구조와 provenance
- Phase 2.10 이후 구현 순서와 각 Phase 책임
- regex, lexical analysis, AST 방식 비교와 AST 재평가 시점
- RAG와 AI Agent가 소비할 연결 지점

---

## 비책임

- Semantic Analyzer 구현
- Phase 2.1~2.8 코드, 모델, public API 또는 CLI 변경
- Java source file 재탐색 정책 변경
- 역할 분류 규칙의 모든 세부 annotation 목록 확정
- 외부 AST library 선정 또는 dependency 추가
- Java compiler, Gradle 또는 Maven 명령 실행
- bytecode, runtime reflection 또는 application 실행 분석
- test/generated source와 멀티모듈 지원
- call graph, control-flow, data-flow 또는 full symbol resolution
- Memory Bank 파일 생성 또는 Markdown renderer 구현
- embedding, vector database, RAG index 또는 AI Agent 구현

---

## 핵심 Architecture 결정

Analyzer V1은 두 개의 독립 계층으로 구성한다.

```text
ProjectAnalysis
  → Semantic Analysis components
  → SemanticAnalysis

ProjectAnalysis + SemanticAnalysis
  → MemoryBankInput
  → future Memory Bank renderer
```

### ProjectAnalysis

- Phase 2.1~2.8이 소유하는 검증·build·source discovery·package 사실
- 기존 public API와 결과 의미를 유지
- Semantic field를 이번 Phase에서 추가하지 않음
- 의미 분석 실패와 비용에 영향받지 않는 baseline 결과

### SemanticAnalysis

- `ProjectAnalysis`와 그 안의 `JavaSourceInfo`, `PackageAnalysis`를 입력으로 소비
- type, annotation, role, endpoint, repository, dependency, convention을 독립 결과로 제공
- source root, package, Build Tool 또는 Framework를 재탐지하지 않음
- partial result와 분석 coverage를 명시

### MemoryBankInput

- 위 두 결과를 portable하고 provenance가 있는 facts로 변환하는 downstream 계약
- 절대 경로나 Python 객체 표현을 그대로 노출하지 않음
- renderer, RAG chunker, embedding 구현과 분리

상세 구조는 다음 문서가 소유한다.

- `docs/architecture/semantic-analysis.md`
- `docs/architecture/memory-bank.md`

---

## 권장 결과 모델 방향

이번 Phase에서는 모델을 구현하지 않는다. 후속 Phase가 검증할 conceptual model은 다음과 같다.

```python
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

각 하위 결과는 독립적인 immutable 결과이고, 전체 `SemanticAnalysis`는 orchestration 결과이다. 실제 field 이름과 세부 enum은 해당 구현 Phase에서 fixture와 정책을 검증한 뒤 확정한다. 설계 문서의 예시는 Phase 2.1~2.8 public API가 아니다.

---

## Dependency 순서

```text
ProjectAnalysis
  └→ Java Source Facts
        ├→ Role Analysis
        │     ├→ Endpoint Analysis
        │     └→ Repository Analysis
        ├→ Dependency Analysis
        └→ Convention Analysis

all semantic component results
  └→ SemanticAnalysis

ProjectAnalysis + SemanticAnalysis
  └→ MemoryBankInput
```

- Java Source Facts가 top-level type, import, annotation, inheritance 같은 재사용 가능한 source-level 사실을 한 번 추출한다.
- 역할 분류는 source fact와 기존 package/framework 결과를 소비한다.
- endpoint는 Spring annotation과 Controller role evidence를 소비한다.
- Repository/QueryDSL은 type hierarchy, annotation, import와 Repository role evidence를 소비한다.
- dependency는 알려진 type index와 import/inheritance/annotation reference를 소비한다.
- convention은 앞 단계 결과의 반복 패턴을 집계하며 source를 별도로 재파싱하지 않는다.

---

## Warning과 Partial Result 원칙

- 한 source file의 실패는 다른 file과 다른 component 결과를 폐기하지 않는다.
- 읽지 못하거나 지원 문법으로 해석하지 못한 file은 warning과 coverage에 반영한다.
- 확인할 수 없는 값은 빈 값, `None` 또는 명시적 `Unknown`으로 표현하며 `False`로 단정하지 않는다.
- 분류 결과에는 근거와 결정론적 strength를 보존한다.
- unsupported expression 자체를 파일마다 과도하게 warning으로 만들지 않고, 요청된 semantic fact를 실제로 불완전하게 만들 때 warning을 생성한다.
- component warning은 pipeline 순서로 합산하고 자동 deduplicate하거나 자연어로 재작성하지 않는다.
- internal contract violation은 partial source failure와 구분해 숨기지 않는다.

---

## 결정론 원칙

- 입력은 `ProjectAnalysis.java_sources.source_files`와 기존 package mapping으로 제한한다.
- path는 project-relative POSIX 문자열 기준으로 정렬한다.
- type identity는 가능한 경우 fully qualified name을 사용한다.
- enum, tuple, 고정 sort key와 stable evidence 위치를 사용한다.
- filesystem iteration, locale, 현재 시간, random 값, host JDK 또는 LLM 응답에 의존하지 않는다.
- graph edge와 warning은 문서화된 고정 순서로 반환한다.
- 같은 입력과 Analyzer version은 같은 결과를 반환해야 한다.

---

## Parsing 전략 결정

Phase 2.10은 대표 fixture로 narrow lexical analysis의 적합성과 AST 필요성을 검토했고, 승인된 top-level 범위에는 lexical 방식이 충분하다고 결정했다.

- regex는 제한된 단일 선언이나 후보 탐색 보조에만 사용한다.
- lexical analysis는 dependency 없는 비교 기준으로 comment/literal masking, token과 balanced delimiter를 이용해 top-level 경계를 보존한다.
- AST 방식은 nested grammar, generic type, method/annotation expression 정확도가 실제 요구사항에서 lexical 방식을 초과할 때 별도 Phase/ADR에서 평가한다.

Phase 2.10에서는 외부 AST dependency를 추가하지 않았다. 후속 Phase의 fixture가 lexical 범위를 넘으면 AST library의 제품, version 또는 도입 여부를 별도 결정해야 한다. 비교와 도입 gate는 `semantic-analysis.md`를 따른다.

---

## Phase 2.10 이후 권장 순서

1. Phase 2.10 — Java Source Facts / Top-Level Type Analyzer — 완료
2. Phase 2.11 — Spring Semantic Role Classifier
3. Phase 2.12 — API Endpoint Analyzer
4. Phase 2.13 — Repository and QueryDSL Analyzer
5. Phase 2.14 — Type Dependency Analyzer
6. Phase 2.15 — Project Convention Analyzer
7. Phase 2.16 — Semantic Analysis Service
8. Phase 3.1 — Memory Bank Input Mapper and Renderer

각 Phase는 앞 단계의 immutable 결과를 소비하고 source discovery나 이미 추출한 fact를 재수행하지 않는다. 상세 책임과 exclusions는 구현 전 전용 Phase 문서에서 확정한다.

Phase 2.14의 승인된 구현 범위는 compilation-unit import와 direct
`extends`/`implements` fact이다. 이 설계 문서의 annotation/signature dependency
방향은 이번 Phase에 포함되지 않았으며 후속 명시적 scope가 있을 때 재검토한다.

---

## YAGNI

현재 만들지 않는다.

- 범용 Java parser framework 또는 parser plugin registry
- 외부 AST dependency와 library adapter
- 모든 Spring/Jakarta annotation catalog
- nested/local/anonymous type 분석
- overload resolution과 full classpath symbol solving
- call graph, data-flow, transaction boundary 추론
- runtime endpoint 또는 OpenAPI generation
- Git history 기반 convention 학습
- confidence percentage 또는 ML role classifier
- Memory Bank schema migration framework
- vector store, embedding, reranker, prompt template

---

## 검증 전략

문서 전용 Phase이므로 기능 테스트는 추가하지 않는다.

- 기존 Phase 2.1~2.8 public API와 구현이 변경되지 않았는지 diff 확인
- Architecture 문서 사이의 용어, dependency와 roadmap 순서 확인
- `ruff check .`
- `pytest`
- `git diff --check`
- `git status --short`

CLI 동작을 변경하지 않으므로 새로운 CLI 수동 시나리오는 추가하지 않는다.

---

## Definition of Done

- [x] 현재 Analyzer V1 범위와 한계가 문서화된다.
- [x] Semantic Analysis 대상과 비대상이 분리된다.
- [x] 권장 결과 모델과 component 책임이 정의된다.
- [x] 단계별 dependency와 partial result 정책이 정의된다.
- [x] deterministic 결과 정책이 정의된다.
- [x] regex, lexical, AST 방식과 AST 도입 gate가 비교된다.
- [x] Memory Bank 입력 구조와 RAG/AI Agent 연결이 정의된다.
- [x] Phase 2.10 이후 구현 순서가 roadmap과 일치한다.
- [x] 기능 코드, 테스트 코드, dependency가 변경되지 않는다.
- [x] 기존 Phase 2.1~2.8 public API가 유지된다.
- [x] `ruff check .`, `pytest`, `git diff --check`가 통과한다.
- [x] commit과 push가 수행되지 않는다.
