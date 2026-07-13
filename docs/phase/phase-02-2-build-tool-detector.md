# Phase 2.2 — Build Tool Detector

## 목적

Phase 2.1 Project Validator가 반환한 `ValidatedProject.build_files`를 이용해 프로젝트의 Build Tool을 결정론적으로 판정한다.

이번 단계는 파일명만 해석하며 빌드 파일 내용이나 프로젝트 소스는 분석하지 않는다.

---

## 선행 조건

- `validate_project()`가 입력 경로를 검증한다.
- `ValidatedProject.path`는 정규화된 절대 경로이다.
- `ValidatedProject.build_files`에는 프로젝트 루트에서 발견한 지원 빌드 파일명이 고정 순서로 들어 있다.
- 정상 공개 호출 흐름에서는 지원 빌드 파일이 하나 이상 존재한다.

---

## 구현 범위

- Gradle 판정
- Maven 판정
- Gradle과 Maven 파일이 함께 있을 때 Gradle 우선
- Gradle settings 파일만 있는 프로젝트를 Gradle로 판정
- Gradle settings 파일은 있지만 Gradle build 파일은 없을 때 경고 생성
- `analyze` CLI에 Build Tool과 경고 개수 및 상세 출력 추가
- Detector 및 CLI pytest 테스트

---

## 제외 범위

- 프로젝트명 탐지
- Spring Boot 탐지
- Java 버전 탐지
- QueryDSL 탐지
- 빌드 파일 내용 분석
- Java 소스 탐색과 Controller, Service, Repository, Entity, DTO 집계
- 멀티모듈 상세 분석
- Memory Bank와 JSON 저장
- RAG 인덱싱
- Ollama 또는 LLM 호출
- Git 분석
- 코드 생성

---

## Build Tool 판정 정책

`ValidatedProject.build_files`에 포함된 파일명을 다음 우선순위로 판정한다.

1. `build.gradle` 또는 `build.gradle.kts`가 있으면 `Gradle`
2. Gradle build 파일과 `pom.xml`이 함께 있어도 `Gradle`
3. Gradle build 파일 없이 `settings.gradle` 또는 `settings.gradle.kts`가 있으면 `Gradle`
4. Gradle 관련 파일 없이 `pom.xml`만 있으면 `Maven`

Gradle Groovy DSL과 Gradle Kotlin DSL은 구분하지 않고 모두 `Gradle`로 표현한다. 정상 흐름에서는 `Unknown`이 필요하지 않으므로 모델에 추가하지 않는다.

지원 빌드 파일이 전혀 없는 잘못 구성된 `ValidatedProject`는 사용자 입력 오류가 아니라 Detector 내부 계약 위반이다. `ProjectValidationError`와 혼동하지 않도록 새 예외 계층 없이 `ValueError`를 발생시킨다.

---

## settings.gradle 처리 정책

다음 조건을 모두 만족하면 Build Tool은 `Gradle`이고 경고 한 개를 반환한다.

- `settings.gradle` 또는 `settings.gradle.kts`가 있음
- `build.gradle`과 `build.gradle.kts`가 모두 없음

경고 메시지는 다음과 같다.

```text
Gradle settings file was found, but no Gradle build file exists.
```

`pom.xml`이 함께 있어도 Gradle 우선 정책과 settings-only 경고를 유지한다. Gradle build 파일이 하나라도 있으면 settings 파일 유무와 관계없이 이 경고를 반환하지 않는다.

---

## 데이터 모델

```python
class BuildTool(StrEnum):
    GRADLE = "Gradle"
    MAVEN = "Maven"


@dataclass(frozen=True)
class BuildInfo:
    tool: BuildTool
    warnings: tuple[str, ...] = ()
```

`BuildInfo`에는 이미 `ValidatedProject`가 가진 경로와 빌드 파일을 중복 저장하지 않는다. 경고는 불변 tuple로 유지한다.

---

## 모듈 책임

```text
src/onecall_ai/analyzer/
├── models.py
├── validator.py
└── detector.py
```

- `models.py`: `ValidatedProject`, `BuildTool`, `BuildInfo`
- `validator.py`: 경로 검증과 프로젝트 루트의 지원 빌드 파일 탐색
- `detector.py`: `ValidatedProject.build_files`를 이용한 Build Tool과 경고 판정
- `cli/analyze.py`: Validator와 Detector 호출 및 결과 출력

Detector는 경로 검증, 파일시스템 접근, 빌드 파일 내용 읽기, CLI 출력을 수행하지 않는다.

---

## CLI 출력 변경

기존 성공 출력에 다음 필드를 추가한다.

```text
Build Tool   : Gradle
Warnings     : 0
```

경고가 있으면 개수 아래에 각 경고를 출력한다.

```text
Warnings     : 1

* Gradle settings file was found, but no Gradle build file exists.
```

경고가 없으면 상세 경고 목록은 출력하지 않는다. 기존 검증 성공 문구와 Project Path, Build Files 출력은 유지한다.

---

## 테스트 계획

- `build.gradle`과 `build.gradle.kts`의 Gradle 판정
- `pom.xml`의 Maven 판정
- Gradle build 파일과 Maven 파일 조합에서 Gradle 우선
- Groovy/Kotlin settings-only의 Gradle 판정과 경고
- settings 파일과 Maven 파일 조합에서 Gradle 우선과 경고 유지
- settings 파일과 Gradle build 파일 조합에서 경고 제거
- `BuildInfo` 불변성
- 지원 파일이 없는 잘못된 `ValidatedProject`의 `ValueError`
- CLI Gradle 및 Maven 출력
- CLI settings-only 경고 출력
- 기존 Validator CLI 실패 메시지와 exit code 유지

테스트는 `tmp_path`를 사용하며 실제 사용자 프로젝트나 외부 Java 프로젝트에 의존하지 않는다.

---

## Definition of Done

- [x] Phase 2.2 문서가 존재한다.
- [x] `BuildTool` Enum과 frozen `BuildInfo`가 존재한다.
- [x] `detect_build_tool(project: ValidatedProject) -> BuildInfo` API가 존재한다.
- [x] Gradle과 Maven 판정 및 Gradle 우선순위가 적용된다.
- [x] settings-only 프로젝트가 Gradle 및 경고 한 개로 판정된다.
- [x] 잘못된 Detector 입력이 `ValueError`로 처리된다.
- [x] Detector가 파일시스템과 CLI 모듈에 의존하지 않는다.
- [x] CLI가 Build Tool과 경고를 출력한다.
- [x] 요구된 Detector 및 CLI 테스트가 존재한다.
- [x] `ruff check .`과 `pytest`가 통과한다.
- [x] 기존 Phase 2.1 및 CLI 명령이 깨지지 않는다.
- [x] Phase 2.2 제외 범위가 구현되지 않는다.
