# Phase 2.4 — Framework Detector

## 목적

Phase 2.1~2.3의 검증 및 빌드 분석 결과를 이용해 프로젝트 Framework를 결정론적으로 판정한다.

이번 MVP에서는 Spring Boot만 지원하며, 조건에 일치하지 않으면 `Unknown`을 반환한다.

---

## 선행 조건

- `validate_project()`가 프로젝트 경로와 지원 빌드 파일을 검증한다.
- `detect_build_tool()`이 `BuildInfo`를 반환한다.
- `parse_build_metadata()`가 `BuildMetadata`를 반환한다.
- Framework Detector는 이 세 결과를 입력받으며 앞 단계의 책임을 다시 수행하지 않는다.

---

## 구현 범위

- Gradle plugins DSL의 Spring Boot plugin 탐지
- Gradle Kotlin plugins DSL의 Spring Boot plugin 탐지
- Gradle `apply plugin` 형식 탐지
- Maven parent의 Spring Boot groupId 탐지
- Maven dependency의 Spring Boot groupId 탐지
- 조건 불일치 또는 읽기·파싱 실패 시 `Unknown`
- frozen Framework 결과 모델
- `analyze` CLI의 Framework 출력
- Framework Detector 및 CLI pytest 테스트

---

## 제외 범위

- Java 버전 탐지
- QueryDSL 탐지
- dependency 및 plugin 상세 분석
- Java 소스 탐색
- `@SpringBootApplication` 탐지
- Controller, Service, Repository, Entity, DTO 집계
- 멀티모듈 상세 분석
- Memory Bank와 JSON 저장
- Git 분석
- RAG 인덱싱
- Ollama 또는 LLM 호출
- 코드 생성

---

## Framework 판정 정책

`BuildInfo.tool`에 따라 해당 Build Tool의 실제 build 파일만 검사한다.

### Gradle

`BuildTool.GRADLE`이면 `ValidatedProject.build_files`에 포함된 `build.gradle`과 `build.gradle.kts`를 순서대로 검사한다.

다음 중 하나가 주석이 아닌 Gradle 코드에서 발견되면 `Spring Boot`이다.

```text
id "org.springframework.boot"
id 'org.springframework.boot'
id("org.springframework.boot")
id('org.springframework.boot')
apply plugin: "org.springframework.boot"
apply plugin: 'org.springframework.boot'
```

Gradle build 파일이 없거나 위 plugin 선언이 없으면 `Unknown`이다. settings 파일과 Project Name은 Framework 판정에 사용하지 않는다.

### Maven

`BuildTool.MAVEN`이면 `ValidatedProject.build_files`에 포함된 `pom.xml`을 검사한다.

다음 중 하나를 만족하면 `Spring Boot`이다.

- 최상위 `<project>`의 직접 자식 `<parent>` 아래 직접 자식 `<groupId>`가 `org.springframework.boot`
- 최상위 `<project>`의 직접 자식 `<dependencies>` 아래 `<dependency>`의 직접 자식 `<groupId>`가 `org.springframework.boot`

기본 XML namespace가 있는 POM과 namespace가 없는 POM을 모두 지원한다. plugin, dependencyManagement 및 기타 중첩 위치의 groupId는 이번 판정에 사용하지 않는다.

### Build Tool 우선순위 유지

Framework Detector는 Build Tool을 다시 판정하지 않는다. Gradle로 판정된 프로젝트는 Maven POM이 함께 있어도 Gradle build 파일만 Framework 근거로 사용한다.

### Unknown

다음 경우 `Unknown`을 반환한다.

- Spring Boot 근거가 없음
- 관련 build 파일이 없음
- build 파일을 읽거나 디코딩할 수 없음
- Maven XML이 올바르지 않음

Framework 미탐지는 유효한 프로젝트 경로 오류가 아니므로 새 사용자 예외를 만들지 않는다.

---

## 데이터 모델

```python
class FrameworkType(StrEnum):
    SPRING_BOOT = "Spring Boot"
    UNKNOWN = "Unknown"


@dataclass(frozen=True)
class FrameworkInfo:
    framework: FrameworkType
```

현재는 Framework 값 하나만 필요하므로 근거 파일, plugin 또는 dependency 정보를 추가하지 않는다.

---

## Detector API와 책임

```python
detect_framework(
    project: ValidatedProject,
    build: BuildInfo,
    metadata: BuildMetadata,
) -> FrameworkInfo
```

새 모듈은 다음 위치에 둔다.

```text
src/onecall_ai/analyzer/framework_detector.py
```

Detector는 다음 책임만 가진다.

- `BuildInfo.tool`에 따른 Gradle/Maven 판정 경로 선택
- 검증된 build 파일의 Spring Boot 식별자 검사
- `FrameworkInfo` 반환

`BuildMetadata`는 이전 단계에서 완성된 분석 context로 전달되지만, MVP의 Framework 규칙은 Project Name에 의존하지 않는다.

Detector는 경로 검증, 빌드 파일 탐색, Build Tool 재판정, Project Name 파싱, CLI 출력을 수행하지 않는다. 기존 `validator.py`, `detector.py`, `build_parser.py`는 수정하지 않는다.

---

## CLI 변경 사항

기존 성공 출력에서 Project Name 다음에 Framework를 추가한다.

```text
Project Path : /absolute/path/to/project
Build Files  : build.gradle
Build Tool   : Gradle
Project Name : sample-project
Framework    : Spring Boot
Warnings     : 0
```

Spring Boot 근거가 없으면 다음과 같이 출력한다.

```text
Framework    : Unknown
```

기존 필드, 경고 개수 및 경고 상세 출력은 유지한다.

---

## 테스트 계획

- Gradle Groovy plugins DSL
- Gradle Kotlin plugins DSL
- Gradle `apply plugin`
- 주석 처리된 Gradle plugin 무시
- Maven parent
- namespace가 있는 Maven parent
- Maven dependency
- namespace가 있는 Maven dependency
- Spring Boot가 없는 Gradle/Maven 프로젝트의 `Unknown`
- 잘못된 Maven XML의 `Unknown`
- Gradle 우선 프로젝트에서 Maven 근거를 사용하지 않음
- `FrameworkInfo` 불변성
- CLI Gradle Spring Boot 출력
- CLI Maven Spring Boot 출력
- CLI Unknown 출력

테스트는 `tmp_path`를 사용하며 실제 사용자 프로젝트나 외부 저장소에 의존하지 않는다.

---

## Definition of Done

- [x] Phase 2.4 문서가 존재한다.
- [x] `FrameworkType`과 frozen `FrameworkInfo`가 존재한다.
- [x] `detect_framework()` API가 존재한다.
- [x] Gradle plugins DSL과 `apply plugin`에서 Spring Boot를 탐지한다.
- [x] Maven parent와 dependency에서 Spring Boot를 탐지한다.
- [x] 조건 불일치 또는 파싱 실패가 `Unknown`을 반환한다.
- [x] Framework Detector가 이전 단계의 책임을 중복하지 않는다.
- [x] 기존 `validator.py`, `detector.py`, `build_parser.py`가 변경되지 않는다.
- [x] CLI가 Framework를 출력한다.
- [x] 요구된 Detector 및 CLI 테스트가 존재한다.
- [x] `ruff check .`과 `pytest`가 통과한다.
- [x] 기존 Phase 2.1~2.3 및 CLI 명령이 깨지지 않는다.
- [x] Phase 2.4 제외 범위가 구현되지 않는다.
