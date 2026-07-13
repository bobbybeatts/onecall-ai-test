# Analyzer Pipeline Architecture

## 목적

이 문서는 여러 Phase에 걸쳐 유지되는 Project Analyzer의 현재 구조와 컴포넌트 책임 관계를 설명한다. 개별 탐지 규칙, 우선순위, fallback과 테스트 case는 각 `docs/phase/` 문서가 소유한다.

## 현재 구현 상태

Phase 2.1~2.5에서 구현된 CLI 흐름은 다음과 같다.

```text
CLI
  → Project Validator → ValidatedProject
  → Build Tool Detector → BuildInfo
  → Build Metadata Parser → BuildMetadata
  → Framework Detector → FrameworkInfo
  → Java Version Detector → JavaVersionInfo
  → CLI Presentation
```

정확한 데이터 의존 관계는 다음과 같다.

```text
input path
  └→ validate_project() ───────────────→ ValidatedProject
          ├→ detect_build_tool() ──────→ BuildInfo
          ├→ parse_build_metadata() ───→ BuildMetadata
          ├→ detect_framework(ValidatedProject, BuildInfo, BuildMetadata)
          └→ detect_java_version(ValidatedProject, BuildInfo)
```

현재는 `onecall_ai.cli.analyze`가 이 호출 순서와 warning 표시를 직접 조합한다. Analyzer Service와 최종 `ProjectAnalysis` 모델은 아직 구현되지 않았다.

## 구현된 컴포넌트

| Component | Module | Input | Output | 책임 |
|---|---|---|---|---|
| Project Validator | `onecall_ai.analyzer.validator` | 사용자 경로 | `ValidatedProject` | 경로 정규화, 프로젝트 루트 검증, 지원 build filename 발견 |
| Build Tool Detector | `onecall_ai.analyzer.detector` | `ValidatedProject` | `BuildInfo` | 검증된 filename metadata로 Build Tool 판정 |
| Build Metadata Parser | `onecall_ai.analyzer.build_parser` | `ValidatedProject` | `BuildMetadata` | 검증된 metadata 후보에서 Project Name 추출 |
| Framework Detector | `onecall_ai.analyzer.framework_detector` | `ValidatedProject`, `BuildInfo`, `BuildMetadata` | `FrameworkInfo` | 선택된 Build Tool의 build file에서 Framework 판정 |
| Java Version Detector | `onecall_ai.analyzer.java_version_detector` | `ValidatedProject`, `BuildInfo` | `JavaVersionInfo` | 선택된 Build Tool의 build file에서 Java Version 판정 |
| CLI Adapter | `onecall_ai.cli.analyze` | CLI argument | terminal output/exit code | analyzer 호출, 사용자 오류 변환, presentation |
| Domain Models | `onecall_ai.analyzer.models` | 분석 결과 | frozen result models | immutable analyzer 계약 소유 |

각 컴포넌트의 상세 정책은 다음 문서를 따른다.

- `docs/phase/phase-02-1-project-validator.md`
- `docs/phase/phase-02-2-build-tool-detector.md`
- `docs/phase/phase-02-3-build-metadata-parser.md`
- `docs/phase/phase-02-4-framework-detector.md`
- `docs/phase/phase-02-5-java-version-detector.md`

## 책임 경계

- Validator 이후 단계는 사용자 경로를 다시 검증하거나 프로젝트 루트를 다시 찾지 않는다.
- Detector와 Parser는 전달받은 `ValidatedProject`의 후보를 사용하고 전체 filesystem을 재탐색하지 않는다.
- Build Tool을 입력받는 컴포넌트는 Build Tool을 다시 판정하지 않는다.
- 한 Detector는 다른 Detector의 기술 판정을 복제하지 않는다.
- CLI는 analyzer policy를 소유하지 않는다.
- 완료된 결과는 immutable model로 반환하고 presentation type을 포함하지 않는다.
- expected user error와 internal contract violation을 구분한다.

## 다음 확장 지점

### Analyzer Service / ProjectAnalysis

계획된 Service는 현재 CLI가 수행하는 analyzer 호출 순서를 플랫폼 계층으로 옮기고 결과와 warning을 최종 `ProjectAnalysis`로 조합한다. 기존 Validator, Detector, Parser 정책을 복제하지 않는다.

### Java Source Scanner

계획된 Scanner는 문서화된 source root와 exclusions 안에서 Java 파일을 발견하고 분류·집계한다. path validation, build metadata detection, 전체 orchestration은 수행하지 않는다.

두 컴포넌트 모두 전용 Phase 문서가 승인되고 구현되기 전까지 현재 구현으로 간주하지 않는다.

## 변경 규칙

새 컴포넌트나 데이터 흐름을 추가할 때는 다음을 함께 갱신한다.

1. 전용 Phase 문서의 API와 책임
2. 구현과 public export
3. 책임 경계 및 회귀 테스트
4. 이 문서의 현재 pipeline과 component table
5. `docs/architecture/roadmap.md`의 상태

