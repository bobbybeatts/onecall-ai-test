# OneCall AI Development Roadmap

## 목적

이 문서는 여러 Phase에 걸친 개발 순서와 현재 상태의 기준 문서이다. 각 Phase의 상세 scope와 정책은 전용 `docs/phase/` 문서에서 확정한다. roadmap 항목은 전용 문서와 사용자 승인이 없으면 구현 권한이 아니다.

## 현재 상태

### 완료

- Phase 1 — CLI Foundation
- Phase 2.1 — Project Validator
- Phase 2.2 — Build Tool Detector
- Phase 2.3 — Build Metadata Parser (Project Name)
- Phase 2.4 — Framework Detector (Spring Boot MVP)
- Phase 2.5 — Java Version Detector
- Phase 2.6 — Analyzer Service / `ProjectAnalysis`
- Phase 2.7 — Java Source Scanner
- Phase 2.8 — Package Analyzer
- Phase 2.9 — Semantic Analysis Architecture
  - 구현 없이 Analyzer V1의 semantic 결과, component dependency와 Memory Bank 경계를 설계했다.
- Phase 2.10 — Java Source Facts / Top-Level Type Analyzer
  - `JavaSourceInfo`와 `PackageAnalysis`에서 import, top-level type, modifier와 annotation fact를 추출한다.
  - lexical masking과 depth tracking으로 deterministic provenance와 file status를 반환한다.
- Phase 2.11 — Spring Semantic Role Classifier
  - `JavaSourceFacts`의 exact annotation과 제한적인 structural/convention evidence로 역할 후보를 분류한다.
  - primary role 없이 multiple role, strength, provenance, conflict와 coverage warning을 보존한다.
- Phase 2.12 — API Endpoint Analyzer
  - `JavaSourceFacts`의 known type에서 endpoint에 필요한 최소 method mapping fact만 lexical extraction한다.
  - Spring MVC/WebFlux의 normalized HTTP method/path 조합, stable handler ID와 provenance를 반환한다.
- Phase 2.13 — Repository and QueryDSL Analyzer
  - repository 전용 inheritance/generic lexical extraction으로 Spring Data와 custom repository 사실을 수집한다.
  - domain/ID type, custom interface/implementation relation과 provenance-bearing QueryDSL status/evidence를 반환한다.
- Phase 2.14 — Type Dependency Analyzer
  - `JavaSourceFacts`의 compilation-unit import와 direct extends/implements target을 수집한다.
  - project/external/unresolved reference, stable dependency ID와 source provenance를 반환한다.

### 다음 계획

- Phase 2.15 — Project Convention Analyzer
  - package layout, naming과 반복 가능한 source convention을 추출한다.
- Phase 2.16 — Semantic Analysis Service
  - semantic component를 조합하고 `SemanticAnalysis`, coverage와 warning을 반환한다.
- Phase 3.1 — Memory Bank Input Mapper and Renderer
  - `ProjectAnalysis + SemanticAnalysis`를 versioned input과 deterministic artifact로 변환한다.

위 항목의 책임과 dependency는 `semantic-analysis.md`와 `memory-bank.md`의 architecture 방향이다. exact API, 지원 syntax와 테스트 전략은 각 전용 Phase 문서에서 구현 전에 확정한다. 제품 우선순위와 실제 fixture 결과에 따라 순서를 변경할 때는 roadmap과 dependency를 함께 갱신한다.

## 장기 단계

Phase 2 Project Analyzer 이후의 제품 방향은 다음과 같다.

1. Phase 3 — Memory Bank
2. Phase 4 — RAG
3. Phase 5 — Project Style Learning
4. Phase 6 — AI Agent
5. Phase 7 — Convention-aware Code Generation
6. Phase 8 — MCP Server
7. Phase 9 — IntelliJ Integration
8. Phase 10 — Production Readiness

세부 명칭과 범위는 해당 단계 시작 전에 다시 확인한다.

## Analyzer V1에서 Memory Bank까지

```text
Phase 2.1~2.8 ProjectAnalysis
  → Phase 2.10 JavaSourceFacts
  → Phase 2.11~2.16 SemanticAnalysis
  → Phase 3.1 MemoryBankInput / Renderer
  → later RAG Indexing
  → AI Agent
```

- `ProjectAnalysis`는 기존 검증·build·source·package 결과를 유지한다.
- `SemanticAnalysis`는 별도 결과로 type, role, endpoint, repository, dependency와 convention을 제공한다.
- Memory Bank mapper가 두 결과를 portable structure로 조합한다.
- RAG와 AI Agent는 analyzer fact, evidence, warning과 coverage를 소비한다.
- Phase 2.9에서는 위 흐름만 설계하며 기능 코드나 dependency를 추가하지 않는다.

## 상태 갱신 규칙

- Phase 시작 전: 전용 Phase 문서를 만들고 scope와 exclusions를 승인한다.
- Phase 완료 후: 검증 결과와 Definition of Done을 전용 문서에 반영하고 이 roadmap의 상태를 갱신한다.
- 명칭 충돌 시: 명시적으로 승인된 최신 전용 Phase 문서와 사용자 결정을 우선하며 충돌을 보고한다.
- 완료되지 않은 기능을 현재 pipeline으로 기록하지 않는다.
- 장기 아이디어는 현재 Phase의 포함 범위로 이동시키지 않는다.
