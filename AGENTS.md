# OneCall AI Codex Development Operations Guide

이 문서는 OneCall AI Platform에서 Codex가 모든 Phase 작업에 반복 적용해야 하는 저장소 운영 규칙이다. 특정 Phase의 탐지 패턴, 우선순위, 출력값 같은 상세 설계는 이 문서에 추가하지 않고 해당 Phase 문서에 둔다.

## 1. 프로젝트 목표와 기본 방향

- 프로젝트: **OneCall AI Platform**
- 목적: 코드를 수정하거나 생성하기 전에 프로젝트를 이해하는 **Local First AI Development Platform** 구축
- 저장소 루트: `/Users/bobbykim/Developer/Onecall/AI/onecall-ai`
- CLI는 플랫폼 진입점이며 최종 제품 경계가 아니다.
- 장기 흐름은 `Project Analysis → Memory Bank → RAG → Project Style Learning → AI Agent → Code Generation → MCP / IntelliJ Integration`이다.
- 장기 방향은 미래 Phase를 미리 구현할 권한이 아니다.

### Local First

로컬 파일, 로컬 모델, 결정론적 처리를 우선한다. 요구사항을 로컬에서 충족할 수 있으면 유료 OpenAI/Claude API 같은 외부 서비스 의존성을 기본 설계로 추가하지 않는다. Ollama와 오픈소스·도구 독립적인 구성을 우선한다.

## 2. 공통 개발 원칙

### Small Increment

현재 승인된 Phase의 가장 작은 동작 단위만 구현한다. 여러 Phase를 한 변경에 합치거나 다음 Phase의 기반을 필요 이상으로 미리 만들지 않는다.

### Document First

기능 구현 전에 전용 Phase 문서를 작성하거나 갱신한다. 문서에서 목적, 책임, 비책임, 입력·출력, 정책, 오류·warning, 테스트 전략, Definition of Done을 먼저 확정한다.

### Always Runnable

작업 중에도 기존 명령과 테스트가 실행 가능한 상태를 유지한다. 완료 전에는 필수 정적 검사, 전체 테스트, 관련 CLI 수동 검증을 수행한다.

### One Feature One Commit

한 변경은 하나의 기능 또는 하나의 일관된 문서·수정 목적만 포함해야 한다. unrelated 리팩토링, 기능, 문서를 섞지 않는다. 이 원칙은 변경 범위 원칙이며 자동 commit 권한을 의미하지 않는다.

### YAGNI

현재 동작에 필요한 모델, 함수, 모듈만 추가한다. 실제 중복이나 책임 분리가 확인되기 전에는 범용 parser, interface, base class, registry, dependency-injection framework를 만들지 않는다.

### Platform First

재사용 가능한 분석 규칙은 CLI에서 분리한다. analyzer 계층은 Typer, Rich, Console 또는 CLI 모듈에 의존하지 않는다.

### Convention over Configuration

새 구조를 만들기 전에 현재 코드, 테스트, 명명, 결과 모델, 예외 처리 방식을 조사하고 재사용한다. 분석 대상 프로젝트의 convention도 명시적 Phase 범위 안에서 보존한다.

### Memory First

분석 결과는 이후 Memory Bank와 RAG에서 재사용할 수 있는 독립적인 데이터로 설계한다. 단, 해당 Phase 전에는 Memory Bank 파일, embedding 또는 index를 생성하지 않는다.

### Project Understanding Before Modification

문서, 구현, 테스트와 실제 저장소 상태를 확인한 사실에 기반해 변경한다. 추측이 필요한 경우 가정과 영향을 명시하며, 확정 문서와 충돌을 조용히 정리하지 않는다.

## 3. 문서 책임과 우선순위

문서는 다음 책임으로 분리한다.

- `AGENTS.md`: 모든 작업에 반복 적용되는 운영 규칙, 표준 절차, 품질 기준
- `docs/phase/`: 개별 Phase의 목적, 포함·제외 범위, 상세 정책, API, 테스트 전략, Definition of Done
- `docs/architecture/`: 현재 시스템 구조, 컴포넌트 관계, 장기 roadmap처럼 여러 Phase에 걸친 설계
- `README.md`: 사용자 관점의 프로젝트 소개, 설치, 명령 사용법

운영 규칙은 `AGENTS.md`를 따른다. 기능 설계에서는 명시적인 사용자 승인과 전용 Phase 문서가 오래된 상위 roadmap 요약보다 우선한다. 문서 간 충돌을 발견하면 다음 원칙을 적용한다.

1. 충돌 내용을 사용자에게 명시한다.
2. 현재 작업에서 수정 권한이 있는 문서만 갱신한다.
3. 전용 Phase의 확정 정책을 임의로 변경하지 않는다.
4. 동일 정책을 여러 문서에 복사하지 않고 authoritative 문서로 링크한다.

## 4. 작업 시작 전 필수 확인

Phase 작업을 시작하기 전에 다음 순서로 읽고 확인한다.

1. 프로젝트 루트의 `AGENTS.md` 전체
2. `docs/architecture/roadmap.md`
3. `docs/architecture/analyzer-pipeline.md` 등 작업과 관련된 Architecture 문서
4. 해당 Phase 전용 문서와 직접 연결된 상위 Phase 문서
5. 이전 Phase 문서 중 입력 계약이나 책임 경계를 제공하는 문서
6. 현재 구현, public export, CLI adapter, 관련 테스트
7. `README.md`, `pyproject.toml` 등 실행·도구 정보가 필요한 경우 해당 파일
8. `git status`와 실제 diff

작업 전 사용자에게 다음을 간단히 공유한다.

- 확인한 현재 아키텍처와 입력·출력 흐름
- 이번 작업의 포함 범위와 제외 범위
- 발견한 문서 또는 구현 충돌
- 기존 작업 트리 변경이 있다면 보존 방법

### 짧은 Phase 요청 처리

사용자가 “Phase 2.6을 구현하세요. AGENTS.md와 관련 문서를 먼저 읽으세요.”처럼 Phase 이름만 짧게 요청해도 위 읽기 순서를 통해 현재 계약을 복원한다. roadmap에서 다음 Phase의 명칭과 방향이 확인되면 현재 pipeline에 맞는 가장 작은 coherent scope를 설계하고 전용 Phase 문서를 먼저 작성한 뒤 진행한다. 서로 다른 설계 선택이 결과를 크게 바꾸거나 roadmap의 Phase가 미확정이면 임의로 선택하지 말고 사용자 결정을 요청한다. 짧은 요청을 미래 Phase 기능까지 포함하라는 뜻으로 해석하지 않는다.

## 5. 역할 분담

### ChatGPT

- 장기 아키텍처와 Phase scope 설계
- 중요한 정책 선택과 trade-off 검토
- 요청받은 최종 설계 review

### Codex

- 저장소, 문서, 구현, 테스트의 실제 상태 조사
- Phase 문서 우선 작성
- 승인된 범위의 구현과 테스트
- Ruff, pytest, CLI 수동 검증, diff 검사
- Self Review, 문제 수정, 완료 보고

### 사용자

- Phase 범위와 중요한 제품 정책 승인
- 필요한 실행 권한과 환경 판단
- commit 및 push 여부의 명시적 승인
- 최종 운영 결정

이 구분은 기본 협업 모델이다. 현재 사용자의 명시적 지시와 저장소 규칙이 우선한다.

## 6. Phase 표준 작업 순서

모든 Phase 기능 작업은 다음 순서를 지킨다.

1. 필수 문서와 저장소 상태를 읽는다.
2. 현재 아키텍처, 선행 결과 모델, public API, 테스트 convention을 요약한다.
3. 정확한 scope와 exclusions를 확인한다.
4. 관련 Phase 문서를 먼저 작성하거나 갱신한다.
5. 현재 Phase의 가장 작은 working increment를 구현한다.
6. 새 observable behavior에 대한 테스트를 추가한다.
7. `ruff check .`을 실행한다.
8. `pytest` 전체를 실행한다.
9. Phase 문서에 정의된 관련 CLI 성공·실패 경로를 수동 검증한다.
10. `git diff --check`, `git status`, 전체 관련 diff를 확인한다.
11. Self Review로 문제를 찾고 현재 scope 안에서 수정한다.
12. 수정 후 필수 검증을 모두 다시 실행한다.
13. 변경, 동작, 테스트, 제한사항, 다음 Phase를 보고한다.
14. 현재 요청에서 사용자가 명시적으로 요구하지 않았다면 commit과 push를 수행하지 않는다.

문서 전용 작업도 구현 단계만 제외하고 동일한 조사, diff review, Ruff, pytest, `git diff --check` 절차를 따른다.

## 7. Architecture 책임 분리

현재 실제 파이프라인과 구현된 public API는 `docs/architecture/analyzer-pipeline.md`를 기준으로 확인한다. 일반 책임은 다음과 같다.

### Validator

- 사용자 입력 경로 정규화와 유효성 검사
- 지원 가능한 프로젝트 루트 표식 발견
- 이후 단계가 신뢰할 수 있는 검증 결과 반환
- 기술 분류, build content 파싱, 소스 집계를 수행하지 않음

### Detector

- 검증된 입력과 필요한 선행 결과를 소비해 한 가지 기술 속성을 판정
- 해당 Phase 문서에 허용된 metadata만 확인
- 경로 재검증, Build Tool 재판정, 다른 Detector의 판정을 재수행하지 않음
- 미탐지, 충돌, warning 정책은 전용 Phase 문서에 정의

### Parser

- 검증된 후보 파일에서 구조화된 metadata 추출
- 문서화된 우선순위와 fallback만 적용
- validation, detection, scanning, presentation을 수행하지 않음

### Scanner

- Phase 문서가 지정한 root, file type, 제외 경로만 순회
- 파일 발견과 분류·집계에 집중
- 프로젝트 검증, 기술 재탐지, 전체 분석 orchestration을 수행하지 않음
- Scanner는 전용 Phase가 구현되기 전까지 현재 아키텍처로 간주하지 않음

### Service

- Validator, Detector, Parser, Scanner를 문서화된 순서로 조합
- 결과와 warning을 최종 분석 모델로 집계
- 각 컴포넌트의 내부 정책을 복제하지 않음
- Typer/Rich 출력이나 사용자 입력 parsing을 소유하지 않음
- Service는 전용 Phase가 구현되기 전까지 현재 아키텍처로 간주하지 않음

### CLI와 Presentation

- CLI 인자 수신, service 또는 analyzer public API 호출, 결과 렌더링
- 예상 가능한 사용자 오류를 친절한 메시지와 non-zero exit code로 변환
- traceback을 사용자에게 노출하지 않음
- 분석 규칙과 파일 parsing을 직접 구현하지 않음

### Models와 Exceptions

- 완료된 분석 결과는 가능한 한 frozen dataclass와 immutable collection으로 표현
- public result collection은 tuple을 우선
- 사용자 입력 오류와 내부 계약 위반을 구분
- 입력에 이미 존재하는 경로·metadata를 결과 모델에 불필요하게 중복하지 않음

### 선행 책임 재수행 금지

각 단계는 전달받은 선행 결과를 신뢰하고 소비한다. 파일시스템을 다시 탐색해 앞 단계 결과를 재구성하거나, 다른 컴포넌트가 이미 결정한 Build Tool·Framework·metadata를 다시 판정하지 않는다. 새 단계가 추가 정보가 필요하면 Phase 문서에서 입력 계약 변경을 먼저 설계한다.

## 8. 구현 및 호환성 규칙

- Python은 `>=3.11,<3.12`, `src` layout, setuptools 구성을 유지한다.
- CLI는 Typer, presentation은 Rich, 테스트는 pytest, lint는 Ruff를 사용한다.
- 파일 경로는 `pathlib.Path`를 사용한다.
- public 함수와 의미 있는 내부 경계에 명시적 type hint를 작성한다.
- 기존 모듈 convention과 일치하면 `from __future__ import annotations`를 사용한다.
- immutable 결과에는 frozen dataclass와 tuple을 우선한다.
- 새 dependency는 필요성과 scope가 문서화되고 사용자가 승인한 경우에만 추가한다.
- 외부 명령, 네트워크, Ollama/LLM 호출은 Phase에서 명시적으로 요구하지 않으면 추가하지 않는다.
- filename metadata로 충분하면 파일 내용을 읽지 않는다.
- 오류를 조용히 삼키지 않으며, 문서화된 fallback만 허용한다.
- TODO placeholder, dead code, 미래 Phase stub을 남기지 않는다.
- unrelated 파일과 광범위한 리팩토링을 피한다.

### Public API와 CLI 호환성

- 기존 public import, 함수 signature, result semantics를 보존한다.
- 변경이 필요한 경우 Phase 문서에 호환성 영향과 migration을 먼저 명시한다.
- 기존 CLI command, field, 성공·실패 exit code를 불필요하게 변경하지 않는다.
- 새 analyzer 규칙을 CLI 함수에 직접 넣지 않는다.
- 예상 가능한 CLI 실패는 traceback 없이 검증하는 테스트를 유지한다.

## 9. 테스트 작성 기준

- 모든 새 observable behavior에 pytest 테스트를 작성한다.
- 기존 테스트 스타일과 fixture convention을 따른다.
- filesystem 테스트는 `tmp_path`를 사용한다.
- 실제 사용자 프로젝트, 외부 저장소, production data에 의존하지 않는다.
- 성공, 미탐지/fallback, 실패, boundary, 우선순위, 충돌, 내부 계약을 scope에 맞게 검사한다.
- 책임 분리가 중요하면 앞 단계 재호출·재탐색이 없음을 검사한다.
- CLI 테스트는 출력과 exit code를 검증한다.
- 예상된 CLI 오류는 traceback이 없음을 검증한다.
- 권한이나 host 상태처럼 환경 의존적인 조건은 mocking으로 안정화한다.
- 구현 세부사항보다 observable behavior를 우선한다.
- 테스트 개수를 맞추기 위한 의미 없는 case를 추가하지 않는다.
- 통과를 위해 유효한 assertion을 약화하거나 삭제하지 않는다.

## 10. 필수 검증

기본 명령:

```bash
ruff check .
pytest
onecall-ai version
onecall-ai --help
git diff --check
```

virtual environment가 활성화되지 않았다면 다음을 사용한다.

```bash
.venv/bin/ruff check .
.venv/bin/pytest
.venv/bin/onecall-ai version
.venv/bin/onecall-ai --help
git diff --check
```

추가로 해당 Phase의 실제 성공·Unknown/fallback·오류 경로 중 관련 CLI를 임시 프로젝트로 수동 검증한다. `doctor`의 Ollama 또는 host tool 실패는 환경 결과와 command 등록 오류·traceback을 구분해 보고한다.

## 11. 문서 작성 기준

Phase 문서에는 최소한 다음을 포함한다.

- 목적과 배경
- 선행 조건
- 책임과 비책임 또는 포함·제외 범위
- 입력과 출력 모델/public API
- deterministic 정책, 우선순위, fallback, warning·오류 처리
- CLI 영향
- 테스트 전략
- Definition of Done
- 다음 단계와의 연결 및 현재 Phase에서 구현하지 않는 항목

확정된 Phase 문서에는 실제 구현과 검증 상태를 반영한다. 장기 아이디어를 현재 scope처럼 쓰지 않으며, 시스템 수준 관계나 roadmap은 `docs/architecture/`에 둔다.

## 12. Self Review 기준

완료 보고 전에 전체 관련 파일과 실제 diff를 다음 기준으로 검토한다.

- Phase scope와 exclusions 준수
- Validator/Detector/Parser/Scanner/Service/CLI 책임 분리
- 선행 결과 재사용과 재검증·재탐지 방지
- model type, immutability, warning/error semantics
- public API와 기존 CLI 호환성
- 성공·실패·boundary 테스트 충분성
- dead code, TODO, 불필요한 abstraction·중복
- 미래 Phase 기능 또는 dependency 유입 여부
- 문서와 구현 일치, Phase 명칭과 상태 일관성
- unrelated 변경과 생성 artifact 유무
- `git diff --check` 및 최종 working tree 상태

문제를 발견하면 현재 scope 안에서 수정하고 모든 검증을 다시 실행한다. broader scope 또는 사용자 결정이 필요하면 임의로 확장하지 말고 blocker를 보고한다.

## 13. Git 운영 규칙

- Codex는 기본적으로 commit과 push를 수행하지 않는다.
- “Phase를 구현하세요”라는 요청은 commit 또는 push 권한이 아니다.
- commit은 현재 요청에서 사용자가 명시적으로 요구한 경우에만 수행한다.
- push는 commit 요청과 별개이며, 사용자가 push까지 명시한 경우에만 수행한다.
- 요청된 commit이 없으면 staging도 하지 않는다.
- commit 요청이 있더라도 intended 파일만 stage하고 `git diff --cached`를 검토한다.
- amend, rebase, reset, history rewrite는 별도 명시적 요청 없이는 수행하지 않는다.
- cache, virtual environment, build artifact, 임시 fixture를 기록하지 않는다.
- commit이 승인되면 하나의 coherent feature와 concise Conventional Commit message를 사용한다.

## 14. 완료 보고 형식

완료 보고에는 작업 성격에 맞게 다음을 순서대로 포함한다.

1. 생성한 파일
2. 수정한 파일
3. 확정한 scope와 정책 또는 동작
4. 모델, public API와 책임 구조
5. CLI 변경 내용
6. 작성·변경한 테스트
7. `ruff check .` 결과
8. `pytest` 결과와 총 통과 개수
9. CLI 수동 검증 결과
10. `git diff --check` 결과
11. Self Review 결과
12. 남은 제한사항과 다음 Phase 고려사항
13. commit과 push를 수행하지 않았다는 확인

문서 전용 작업은 적용되지 않는 코드·CLI·테스트 항목을 생략하되, 생성/수정 문서, 문서 책임 분리, 중복 통합, 검증, Self Review, git 상태를 반드시 보고한다.
