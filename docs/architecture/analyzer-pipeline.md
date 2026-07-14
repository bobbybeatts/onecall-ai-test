# Analyzer Pipeline Architecture

## 목적

이 문서는 여러 Phase에 걸쳐 유지되는 Project Analyzer의 현재 구조와 컴포넌트 책임 관계를 설명한다. 개별 탐지 규칙, 우선순위, fallback과 테스트 case는 각 `docs/phase/` 문서가 소유한다.

## 현재 구현 상태

Phase 2.1~2.8의 Service pipeline은 다음과 같다.

```text
CLI
  → Analyzer Service
      → Project Validator → ValidatedProject
      → Build Tool Detector → BuildInfo
      → Build Metadata Parser → BuildMetadata
      → Framework Detector → FrameworkInfo
      → Java Version Detector → JavaVersionInfo
      → Java Source Scanner → JavaSourceInfo
      → Package Analyzer → PackageAnalysis
      → ProjectAnalysis
  → CLI Presentation
```

정확한 데이터 의존 관계는 다음과 같다.

```text
input path
  └→ analyze_project()
        └→ validate_project() ───────────────→ ValidatedProject
              ├→ detect_build_tool() ────────→ BuildInfo
              ├→ parse_build_metadata() ─────→ BuildMetadata
              ├→ detect_framework(ValidatedProject, BuildInfo, BuildMetadata)
              ├→ detect_java_version(ValidatedProject, BuildInfo)
              └→ scan_java_sources(ValidatedProject) ─→ JavaSourceInfo
                    └→ analyze_packages(JavaSourceInfo)
        └→ ProjectAnalysis
```

`onecall_ai.analyzer.service`가 호출 순서와 warning 합산을 소유한다. `onecall_ai.cli.analyze`는 Service를 한 번 호출하고 `ProjectAnalysis`를 렌더링한다.

Phase 2.10~2.14는 기존 Service와 `ProjectAnalysis`를 변경하지 않는 독립적인 Semantic Analysis component이다.

```text
JavaSourceInfo + PackageAnalysis
  → Java Source Facts Analyzer
  → JavaSourceFacts
      → Spring Semantic Role Classifier
      → RoleAnalysis
JavaSourceFacts + RoleAnalysis
  ├→ API Endpoint Analyzer → EndpointAnalysis
  └→ Repository and QueryDSL Analyzer → RepositoryAnalysis
JavaSourceFacts
  └→ Type Dependency Analyzer → TypeDependencyAnalysis
```

## 구현된 컴포넌트

| Component | Module | Input | Output | 책임 |
|---|---|---|---|---|
| Project Validator | `onecall_ai.analyzer.validator` | 사용자 경로 | `ValidatedProject` | 경로 정규화, 프로젝트 루트 검증, 지원 build filename 발견 |
| Build Tool Detector | `onecall_ai.analyzer.detector` | `ValidatedProject` | `BuildInfo` | 검증된 filename metadata로 Build Tool 판정 |
| Build Metadata Parser | `onecall_ai.analyzer.build_parser` | `ValidatedProject` | `BuildMetadata` | 검증된 metadata 후보에서 Project Name 추출 |
| Framework Detector | `onecall_ai.analyzer.framework_detector` | `ValidatedProject`, `BuildInfo`, `BuildMetadata` | `FrameworkInfo` | 선택된 Build Tool의 build file에서 Framework 판정 |
| Java Version Detector | `onecall_ai.analyzer.java_version_detector` | `ValidatedProject`, `BuildInfo` | `JavaVersionInfo` | 선택된 Build Tool의 build file에서 Java Version 판정 |
| Java Source Scanner | `onecall_ai.analyzer.source_scanner` | `ValidatedProject` | `JavaSourceInfo` | 지원 source root와 Java source file discovery |
| Package Analyzer | `onecall_ai.analyzer.package_analyzer` | `JavaSourceInfo` | `PackageAnalysis` | package 선언 추출, package별 source file grouping과 경로 정합성 확인 |
| Java Source Facts Analyzer | `onecall_ai.analyzer.java_source_facts` | `JavaSourceInfo`, `PackageAnalysis` | `JavaSourceFacts` | import와 top-level type의 객관적 lexical fact 및 provenance 추출 |
| Spring Semantic Role Classifier | `onecall_ai.analyzer.role_classifier` | `JavaSourceFacts` | `RoleAnalysis` | exact annotation과 제한적 structural/convention evidence로 역할 후보 분류 |
| API Endpoint Analyzer | `onecall_ai.analyzer.endpoint_analyzer` | `JavaSourceFacts`, `RoleAnalysis` | `EndpointAnalysis` | known type의 Spring mapping annotation에서 HTTP method/path와 handler provenance 추출 |
| Repository and QueryDSL Analyzer | `onecall_ai.analyzer.repository_analyzer` | `JavaSourceFacts`, `RoleAnalysis` | `RepositoryAnalysis` | bounded inheritance/generic lexical extraction으로 Spring Data/custom repository, implementation relation과 QueryDSL evidence 추출 |
| Type Dependency Analyzer | `onecall_ai.analyzer.type_dependency_analyzer` | `JavaSourceFacts` | `TypeDependencyAnalysis` | compilation-unit import와 direct extends/implements reference의 project/external/unresolved dependency fact 추출 |
| Analyzer Service | `onecall_ai.analyzer.service` | 사용자 경로 | `ProjectAnalysis` | Phase 2.1~2.8 호출 orchestration과 warning 합산 |
| CLI Adapter | `onecall_ai.cli.analyze` | CLI argument | terminal output/exit code | analyzer 호출, 사용자 오류 변환, presentation |
| Domain Models | `onecall_ai.analyzer.models` | 분석 결과 | frozen result models | immutable analyzer 계약 소유 |

각 컴포넌트의 상세 정책은 다음 문서를 따른다.

- `docs/phase/phase-02-1-project-validator.md`
- `docs/phase/phase-02-2-build-tool-detector.md`
- `docs/phase/phase-02-3-build-metadata-parser.md`
- `docs/phase/phase-02-4-framework-detector.md`
- `docs/phase/phase-02-5-java-version-detector.md`
- `docs/phase/phase-02-6-analyzer-service.md`
- `docs/phase/phase-02-7-java-source-scanner.md`
- `docs/phase/phase-02-8-package-analyzer.md`
- `docs/phase/phase-02-9-semantic-analysis-architecture.md`
- `docs/phase/phase-02-10-java-source-facts.md`
- `docs/phase/phase-02-11-spring-semantic-role-classifier.md`
- `docs/phase/phase-02-12-api-endpoint-analyzer.md`
- `docs/phase/phase-02-13-repository-querydsl-analyzer.md`
- `docs/phase/phase-02-14-type-dependency-analyzer.md`

## 책임 경계

- Validator 이후 단계는 사용자 경로를 다시 검증하거나 프로젝트 루트를 다시 찾지 않는다.
- Detector와 Parser는 전달받은 `ValidatedProject`의 후보를 사용하고 전체 filesystem을 재탐색하지 않는다.
- Scanner는 문서화된 source root만 탐색하고 파일 역할이나 package를 판정하지 않는다.
- Package Analyzer는 `JavaSourceInfo.source_files`만 읽고 source root나 file을 다시 탐색하지 않는다.
- Java Source Facts Analyzer는 Scanner와 Package 결과를 소비하고 package parsing, 역할 분류와 nested/member 분석을 수행하지 않는다.
- Spring Semantic Role Classifier는 `JavaSourceFacts`만 소비하고 source를 읽거나 package, type과 annotation fact를 다시 parsing하지 않는다.
- API Endpoint Analyzer는 `JavaSourceFacts`가 지정한 file과 known top-level type만 사용한다. endpoint에 필요한 type/method mapping argument와 handler 이름만 lexical extraction하며 source discovery, package/type identity 재판정과 범용 member parsing을 수행하지 않는다.
- Repository and QueryDSL Analyzer는 `JavaSourceFacts`가 지정한 file과 known top-level type만 사용한다. repository inheritance/generic과 QueryDSL marker에 필요한 범위만 lexical extraction하며 RoleAnalysis를 gate로 사용하거나 method/query semantic을 분석하지 않는다.
- Type Dependency Analyzer는 `JavaSourceFacts`의 import와 known top-level declaration header만 사용한다. direct extends/implements target 외 generic argument, annotation, member/body, role와 runtime 관계를 분석하지 않는다.
- Build Tool을 입력받는 컴포넌트는 Build Tool을 다시 판정하지 않는다.
- 한 Detector는 다른 Detector의 기술 판정을 복제하지 않는다.
- Service는 component의 결과를 동일 객체로 조합하고 내부 정책을 복제하지 않는다.
- CLI는 analyzer policy를 소유하지 않는다.
- 완료된 결과는 immutable model로 반환하고 presentation type을 포함하지 않는다.
- expected user error와 internal contract violation을 구분한다.

## 다음 확장 지점

Phase 2.9는 현재 pipeline 뒤의 Semantic Analysis architecture를 설계했고 Phase 2.10~2.14는 `JavaSourceFacts`, `RoleAnalysis`, `EndpointAnalysis`, `RepositoryAnalysis`, `TypeDependencyAnalysis` 독립 component를 구현했다. Phase 2.1~2.8 Service pipeline과 `ProjectAnalysis`는 변경하지 않는다.

```text
ProjectAnalysis + JavaSourceFacts + RoleAnalysis
    + EndpointAnalysis + RepositoryAnalysis + TypeDependencyAnalysis
  → future Semantic Analysis components
  → SemanticAnalysis

ProjectAnalysis + SemanticAnalysis
  → future MemoryBankInput
```

Phase 2.15 이후 component는 `JavaSourceFacts`, `RoleAnalysis`, `EndpointAnalysis`, `RepositoryAnalysis`, `TypeDependencyAnalysis`와 필요한 선행 결과를 소비하고 이미 확정된 source discovery, package/type identity, role, endpoint, repository와 dependency 결과를 반복 판정하지 않는다. 상세 component dependency와 결과 모델은 `docs/architecture/semantic-analysis.md`, Memory Bank 경계는 `docs/architecture/memory-bank.md`를 따른다.

## 변경 규칙

새 컴포넌트나 데이터 흐름을 추가할 때는 다음을 함께 갱신한다.

1. 전용 Phase 문서의 API와 책임
2. 구현과 public export
3. 책임 경계 및 회귀 테스트
4. 이 문서의 현재 pipeline과 component table
5. `docs/architecture/roadmap.md`의 상태
