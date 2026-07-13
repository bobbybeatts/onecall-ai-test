# Phase 2.6 — Analyzer Service / ProjectAnalysis

## 목적

Phase 2.1~2.5에서 구현된 Project Validator, Build Tool Detector, Build Metadata Parser, Framework Detector, Java Version Detector를 플랫폼 계층에서 정해진 순서로 조합하고, 완료된 분석 결과를 하나의 immutable `ProjectAnalysis`로 반환한다.

이번 Phase는 현재 `onecall_ai.cli.analyze`가 직접 수행하는 orchestration을 `onecall_ai.analyzer.service`로 이동한다. 분석 정책은 기존 컴포넌트와 전용 Phase 문서가 계속 소유한다.

---

## 선행 조건

- `validate_project()`가 사용자 경로를 검증하고 `ValidatedProject`를 반환한다.
- `detect_build_tool()`이 `ValidatedProject`를 소비해 `BuildInfo`를 반환한다.
- `parse_build_metadata()`가 `ValidatedProject`를 소비해 `BuildMetadata`를 반환한다.
- `detect_framework()`이 선행 결과를 소비해 `FrameworkInfo`를 반환한다.
- `detect_java_version()`이 `ValidatedProject`와 `BuildInfo`를 소비해 `JavaVersionInfo`를 반환한다.
- 각 컴포넌트의 상세 탐지, parsing, fallback, warning 정책은 Phase 2.1~2.8 문서에서 확정되어 있다.

---

## 책임

- 사용자 입력 경로를 Validator에 전달
- 현재 구현된 Phase 2.1~2.8 public API를 문서화된 순서로 한 번씩 호출
- 각 단계 결과를 다음 단계에 동일 객체로 전달
- 기존 결과 객체를 `ProjectAnalysis`로 조합
- 기존 component warning을 결정론적 순서로 합산
- CLI가 재사용할 수 있는 단일 `analyze_project()` API 제공

---

## 비책임

- 경로 검증 정책 재구현
- Build Tool, Project Name, Framework, Java Version 재탐지
- 기존 Detector/Parser의 fallback 또는 warning 정책 변경
- Java source 파일 탐색 또는 package parsing 정책 재구현
- Controller, Service, Repository, Entity, DTO count
- Package Analyzer 내부의 선언·경로 정책 재구현
- QueryDSL 탐지
- 멀티모듈 분석
- JSON 저장 또는 structured output serialization
- Memory Bank, RAG, Ollama/LLM, 외부 API 연동
- CLI presentation formatting
- dependency injection framework, registry 또는 plugin architecture

---

## Public API

```python
analyze_project(path: str | Path) -> ProjectAnalysis
```

API는 `onecall_ai.analyzer.service`에서 구현하고 `onecall_ai.analyzer` package root에서도 export한다.

`path`의 정규화와 유효성 판단은 Service가 아니라 `validate_project()`가 담당한다.

---

## ProjectAnalysis 모델

```python
@dataclass(frozen=True)
class ProjectAnalysis:
    project: ValidatedProject
    build: BuildInfo
    metadata: BuildMetadata
    framework: FrameworkInfo
    java_version: JavaVersionInfo
    java_sources: JavaSourceInfo
    packages: PackageAnalysis
    warnings: tuple[str, ...] = ()
```

### 모델 정책

- 기존 Phase 결과 객체를 중첩해 source, enum, component warning 정보를 보존한다.
- 동일한 path, build files, project name 등의 값을 flattened field로 다시 복사하지 않는다.
- `warnings`는 전체 분석 소비자가 component 내부 구조를 순회하지 않아도 공통 warning을 사용할 수 있게 Service가 합산한 결과이다.
- 모델과 warning collection은 immutable이다.
- Phase 2.7 완료 후 `JavaSourceInfo`, Phase 2.8 완료 후 `PackageAnalysis` 결과 객체를 추가했으며 source count나 역할 placeholder는 추가하지 않는다.

상위 Phase 2 초기 문서의 source count 및 QueryDSL 포함 예시는 전체 MVP의 장기 형태이다. Phase 2.6의 초기 모델은 Phase 2.1~2.5 결과만 포함했으며, 이후 독립적인 `JavaSourceInfo`와 `PackageAnalysis` 결과를 추가했다. 역할 count와 QueryDSL 결과는 여전히 포함하지 않는다.

---

## Orchestration 순서와 데이터 흐름

Service는 다음 순서를 고정한다.

1. `validate_project(path) -> ValidatedProject`
2. `detect_build_tool(project) -> BuildInfo`
3. `parse_build_metadata(project) -> BuildMetadata`
4. `detect_framework(project, build, metadata) -> FrameworkInfo`
5. `detect_java_version(project, build) -> JavaVersionInfo`
6. `scan_java_sources(project) -> JavaSourceInfo`
7. `analyze_packages(java_sources) -> PackageAnalysis`
8. component warning 합산
9. `ProjectAnalysis` 반환

```text
path
  → Validator → ValidatedProject
      → Build Tool Detector → BuildInfo
      → Build Metadata Parser → BuildMetadata
      → Framework Detector → FrameworkInfo
      → Java Version Detector → JavaVersionInfo
      → Java Source Scanner → JavaSourceInfo
          → Package Analyzer → PackageAnalysis
  → ProjectAnalysis
```

Service는 각 결과를 다시 계산하지 않고 반환된 객체를 그대로 최종 모델에 저장한다.

---

## Warning 정책

현재 warning 보유 결과의 pipeline 순서대로 합산한다.

1. `BuildInfo.warnings`
2. `JavaVersionInfo.warnings`
3. `JavaSourceInfo.warnings`
4. `PackageAnalysis.warnings`

동일한 문자열을 자동 deduplicate하거나 재작성하지 않는다. Service는 기존 컴포넌트의 의미를 해석하지 않고 순서만 보존한다. 향후 다른 결과에 warning이 추가되면 해당 Phase에서 합산 순서를 문서화한다.

---

## 오류 처리

- `ProjectValidationError`는 Service에서 presentation 오류로 변환하지 않고 그대로 전파한다.
- 기존 component의 내부 계약 위반도 Service가 다른 예외로 감싸거나 숨기지 않는다.
- 한 단계가 예외를 발생시키면 이후 단계는 호출하지 않는다.
- CLI가 기존 정책대로 `ProjectValidationError`를 친절한 메시지와 non-zero exit code로 변환한다.
- Service는 Rich, Typer, Console에 의존하지 않는다.

---

## CLI 변경

`onecall_ai.cli.analyze`는 다음만 담당한다.

- CLI argument 수신
- `analyze_project(path)` 한 번 호출
- `ProjectValidationError`를 사용자 오류로 변환
- `ProjectAnalysis`의 기존 필드를 현재 형식으로 렌더링

Project Path, Build Files, Build Tool, Project Name, Framework, Java Version, Warnings의 텍스트와 순서는 변경하지 않는다. 새 필드나 옵션을 추가하지 않는다.

---

## 테스트 전략

### Service integration

- Gradle 프로젝트의 전체 Phase 2.1~2.5 결과 조합
- Maven 프로젝트의 전체 결과 조합
- Java Version 미탐지 결과 보존
- Java source discovery 결과 보존
- package analysis 결과 보존
- component warning 합산과 순서
- validation 실패 예외 전파

### Orchestration contract

- 각 component가 정확히 한 번 호출됨
- 호출 순서가 Validator → Build Tool Detector → Build Metadata Parser → Framework Detector → Java Version Detector → Java Source Scanner → Package Analyzer임
- 동일한 선행 결과 객체가 다음 component와 `ProjectAnalysis`에 전달됨
- 앞 단계 예외 발생 후 이후 component가 호출되지 않음
- Service가 component 정책이나 filesystem 탐색을 직접 수행하지 않음

### Model과 CLI

- `ProjectAnalysis` 불변성
- package root public export
- CLI가 Analyzer Service를 통해 기존 성공 출력을 유지
- CLI validation 실패의 non-zero exit code와 traceback 미출력 유지
- 기존 Phase 2.1~2.6 테스트 전체 유지

테스트는 pytest와 `tmp_path`를 사용하며 실제 사용자 프로젝트나 외부 환경에 의존하지 않는다.

---

## Phase 2.7~2.8과의 연결

Phase 2.7 Java Source Scanner의 source root, exclusions, unreadable path와 output model은 `phase-02-7-java-source-scanner.md`에서 확정했다. Analyzer Service는 Scanner를 orchestration하고 `ProjectAnalysis`에 `JavaSourceInfo`를 포함하도록 확장되었다.

Phase 2.8 Package Analyzer의 package 선언, grouping, 경로 정합성 정책은 `phase-02-8-package-analyzer.md`에서 확정했다. Service는 동일 `JavaSourceInfo`를 Analyzer에 전달하고 `ProjectAnalysis`에 `PackageAnalysis`를 포함하도록 확장되었다.

Phase 2.6 완료 시점에는 Scanner나 Package Analyzer를 미리 만들지 않았다. 이후 Phase에서도 역할 count placeholder는 추가하지 않는다.

---

## Definition of Done

- [x] Phase 2.6 문서가 구현과 일치한다.
- [x] frozen `ProjectAnalysis` 모델이 존재한다.
- [x] `analyze_project(path: str | Path) -> ProjectAnalysis` API가 존재한다.
- [x] Service가 Phase 2.1~2.5 component를 정해진 순서로 조합한다.
- [x] 기존 결과 객체와 warning 순서가 보존된다.
- [x] validation 및 component 예외가 정책대로 전파된다.
- [x] CLI가 Service만 호출하고 기존 출력을 유지한다.
- [x] Service가 Typer, Rich, Console에 의존하지 않는다.
- [x] Service와 CLI 테스트가 존재하고 기존 테스트가 유지된다.
- [x] `ruff check .`, `pytest`, 관련 CLI 수동 검증, `git diff --check`가 통과한다.
- [x] Phase 2.6 완료 시점에 Java Source Scanner와 Package Analyzer를 미리 구현하지 않았다.
- [x] commit과 push가 수행되지 않는다.
