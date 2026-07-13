# Phase 2.3 — Build Metadata Parser

## 목적

Phase 2.1 Project Validator가 반환한 `ValidatedProject`의 확인된 빌드 파일에서 프로젝트 이름을 추출한다.

이번 단계는 Build Metadata Parser의 첫 번째 작은 단위이며 Project Name만 구현한다.

---

## 선행 조건

- `validate_project()`가 프로젝트 경로와 지원 빌드 파일을 검증한다.
- `ValidatedProject.path`는 정규화된 절대 경로이다.
- `ValidatedProject.build_files`에는 프로젝트 루트에서 발견한 지원 빌드 파일명이 들어 있다.
- Build Tool 판정은 기존 `detect_build_tool()`의 책임이다.

---

## 구현 범위

- `settings.gradle`의 `rootProject.name` 추출
- `settings.gradle.kts`의 `rootProject.name` 추출
- `pom.xml`의 최상위 `project/artifactId` 추출
- XML namespace가 있는 Maven POM 지원
- 프로젝트명 탐지 실패 시 디렉터리명 fallback
- frozen `BuildMetadata` 결과 모델
- `analyze` CLI의 Project Name 출력
- Parser 및 CLI pytest 테스트

---

## 제외 범위

- Spring Boot 탐지
- Java 버전 탐지
- QueryDSL 탐지
- Gradle plugin 및 dependency 분석
- Maven dependency 분석
- Java 소스 탐색과 Controller, Service, Repository, Entity, DTO 집계
- 멀티모듈 상세 분석
- Memory Bank와 JSON 저장
- Git 분석
- RAG 인덱싱
- Ollama 또는 LLM 호출
- 코드 생성

---

## Project Name 탐지 정책

다음 우선순위로 프로젝트 이름을 탐지한다.

1. `settings.gradle`의 `rootProject.name`
2. `settings.gradle.kts`의 `rootProject.name`
3. `pom.xml`의 최상위 `project/artifactId`
4. `ValidatedProject.path.name`

Gradle 설정은 `rootProject.name = "..."` 형식과 Groovy DSL에서 일반적인 작은따옴표 형식을 지원한다. 할당문 앞뒤 공백은 허용하고 주석 처리된 행은 프로젝트명으로 인식하지 않는다.

Maven POM은 `<project>`의 직접 자식 `<artifactId>`만 사용한다. `<parent>`, `<dependency>`, `<plugin>` 아래의 `artifactId`는 사용하지 않는다. 기본 XML namespace가 있는 POM과 namespace가 없는 POM을 모두 지원한다.

추출한 값은 앞뒤 공백을 제거하며 빈 값은 탐지 실패로 본다.

---

## Fallback 정책

다음 상황에서는 현재 후보를 건너뛰고 다음 우선순위 후보를 시도한다.

- 해당 빌드 파일이 `ValidatedProject.build_files`에 없음
- `rootProject.name` 또는 최상위 `artifactId`가 없음
- 추출 값이 비어 있음
- 파일을 읽을 수 없거나 디코딩할 수 없음
- Maven XML이 올바르지 않음

모든 빌드 파일 후보에서 프로젝트명을 찾지 못하면 정규화된 프로젝트 디렉터리명을 반환한다. Project Name 미탐지는 유효한 프로젝트 경로 자체의 오류가 아니므로 새 사용자 예외를 만들지 않는다.

---

## 데이터 모델

```python
@dataclass(frozen=True)
class BuildMetadata:
    project_name: str
```

현재는 Project Name만 필요하므로 source 파일명이나 추가 metadata를 저장하지 않는다.

---

## Parser API와 책임

```python
parse_build_metadata(project: ValidatedProject) -> BuildMetadata
```

새 모듈은 다음 위치에 둔다.

```text
src/onecall_ai/analyzer/build_parser.py
```

Parser는 다음 책임만 가진다.

- `ValidatedProject.build_files`에 포함된 지원 metadata 파일 확인
- 우선순위에 따른 파일 내용 파싱
- Project Name 추출 또는 디렉터리명 fallback
- `BuildMetadata` 반환

Parser는 경로 검증, 빌드 파일 탐색, Build Tool 판정, CLI 출력을 수행하지 않는다. 기존 `detector.py`는 수정하지 않는다.

---

## CLI 출력 변경

기존 성공 출력에 Project Name을 추가한다.

```text
Project validation completed.

Project Path : /absolute/path/to/project
Build Files  : settings.gradle
Build Tool   : Gradle
Project Name : sample-project
Warnings     : 1
```

기존 Project Path, Build Files, Build Tool, Warnings 및 경고 상세 출력은 유지한다.

---

## 테스트 계획

- `settings.gradle` double-quoted Project Name
- `settings.gradle` single-quoted Project Name
- `settings.gradle.kts` Project Name
- 공백이 있는 Gradle 할당문
- 주석 처리된 Gradle 할당문 무시
- namespace 없는 Maven 최상위 `artifactId`
- 기본 namespace가 있는 Maven 최상위 `artifactId`
- Maven parent의 `artifactId` 무시
- `artifactId`가 없는 Maven POM의 디렉터리명 fallback
- 잘못된 Maven XML의 디렉터리명 fallback
- settings 파일 실패 후 Maven fallback
- 모든 metadata 탐지 실패 시 디렉터리명 fallback
- `BuildMetadata` 불변성
- CLI Project Name 출력

테스트는 `tmp_path`를 사용하고 실제 사용자 프로젝트나 외부 저장소에 의존하지 않는다.

---

## Definition of Done

- [x] Phase 2.3 문서가 존재한다.
- [x] frozen `BuildMetadata` 모델이 존재한다.
- [x] `parse_build_metadata(project: ValidatedProject) -> BuildMetadata` API가 존재한다.
- [x] Gradle Groovy/Kotlin settings 파일에서 Project Name을 추출한다.
- [x] Maven 최상위 `artifactId`를 namespace 유무와 관계없이 추출한다.
- [x] 탐지 실패 시 프로젝트 디렉터리명으로 fallback한다.
- [x] Parser가 Validator, Detector, CLI 책임을 중복하지 않는다.
- [x] 기존 `detector.py`가 변경되지 않는다.
- [x] CLI가 Project Name을 출력한다.
- [x] 요구된 Parser 및 CLI 테스트가 존재한다.
- [x] `ruff check .`과 `pytest`가 통과한다.
- [x] 기존 Phase 2.1, Phase 2.2 및 CLI 명령이 깨지지 않는다.
- [x] Phase 2.3 제외 범위가 구현되지 않는다.
