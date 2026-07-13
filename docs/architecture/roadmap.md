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

### 다음 계획

- Phase 2.6 — Analyzer Service / `ProjectAnalysis`
  - 다음 Phase 후보로 확정된 명칭이다.
  - Service orchestration과 최종 result model의 정확한 scope는 전용 Phase 문서에서 구현 전에 확정한다.
- Phase 2.7 — Java Source Scanner
  - Phase 2.6 다음 순서로 계획한다.
  - source root, exclusions, 분류 범위와 output model은 아직 확정하지 않았다.
- Phase 2.8 — 미확정
  - Package Analyzer 또는 Analyzer CLI Polish가 후보이다.
  - 앞선 결과와 제품 우선순위를 검토한 뒤 사용자가 명칭과 scope를 확정한다.

Phase 2.6 이후 항목은 순서 계획이며 상세 설계가 아니다. 전용 문서 없이 구현하거나 Phase를 합치지 않는다.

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

## 상태 갱신 규칙

- Phase 시작 전: 전용 Phase 문서를 만들고 scope와 exclusions를 승인한다.
- Phase 완료 후: 검증 결과와 Definition of Done을 전용 문서에 반영하고 이 roadmap의 상태를 갱신한다.
- 명칭 충돌 시: 명시적으로 승인된 최신 전용 Phase 문서와 사용자 결정을 우선하며 충돌을 보고한다.
- 완료되지 않은 기능을 현재 pipeline으로 기록하지 않는다.
- 장기 아이디어는 현재 Phase의 포함 범위로 이동시키지 않는다.

