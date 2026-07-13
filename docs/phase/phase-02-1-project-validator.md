# Phase 2.1 — Project Validator

## 목적

`onecall-ai analyze <project-path>`가 분석을 시작하기 전에 입력 경로가 지원 가능한 프로젝트 루트인지 결정론적으로 검증한다.

이번 단계는 Phase 2 Project Analyzer의 첫 번째 작은 단위이며, 프로젝트 기술 구성이나 Java 소스는 분석하지 않는다.

---

## 구현 범위

- 상대 경로와 절대 경로 입력
- `expanduser()`와 `resolve()`를 사용한 경로 정규화
- 경로 존재 여부 검사
- 디렉터리 여부 검사
- 프로젝트 디렉터리 읽기 권한 검사
- 입력 디렉터리 자체의 지원 빌드 파일 검사
- 검증 결과를 `ValidatedProject` frozen dataclass로 반환
- 최소 `analyze` CLI 명령과 성공/실패 출력
- Validator 및 CLI pytest 테스트

---

## 제외 범위

- Build Tool 판정
- 프로젝트명, Spring Boot, Java 버전, QueryDSL 탐지
- Java 소스 탐색과 Controller, Service, Repository, Entity, DTO 집계
- Memory Bank와 JSON 파일 생성
- RAG 인덱싱
- Ollama 또는 LLM 호출
- 코드 생성
- Git 분석
- 멀티모듈 분석
- 상위 또는 하위 디렉터리에서 프로젝트 루트 자동 탐색
- 심볼릭 링크 내부 탐색
- Java AST 파싱

---

## 경로 검증 정책

1. 입력은 `str` 또는 `Path`로 받는다.
2. `expanduser()`를 적용한 뒤 `resolve()`하여 절대 경로로 정규화한다.
3. 정규화한 경로가 존재하지 않으면 실패한다.
4. 정규화한 경로가 디렉터리가 아니면 실패한다.
5. 디렉터리에 읽기 및 탐색 권한이 없으면 실패한다.
6. 지원 빌드 파일을 입력 디렉터리의 직접 자식에서만 확인한다.
7. 지원 빌드 파일이 하나도 없으면 실패한다.
8. 상위·하위 디렉터리나 심볼릭 링크 내부는 탐색하지 않는다.
9. 발견된 빌드 파일명은 지원 파일 목록의 고정 순서로 반환한다.

macOS에서는 `Path.resolve()`가 `/tmp` 경로를 `/private/tmp`로 정규화할 수 있다. 경로 동작과 테스트는 원본 입력 문자열이 아니라 정규화된 결과를 기준으로 판단한다.

---

## 지원 빌드 파일

반환 순서는 다음과 같이 고정한다.

1. `build.gradle`
2. `build.gradle.kts`
3. `pom.xml`
4. `settings.gradle`
5. `settings.gradle.kts`

이 파일들은 프로젝트 루트 검증 표식으로만 사용한다. Build Tool 판정이나 파일 내용 분석은 수행하지 않는다.

---

## 예외 처리 정책

사용자 입력으로 발생하는 검증 실패는 하나의 `ProjectValidationError`로 표현한다.

다음 상황은 서로 구분되는 메시지를 제공한다.

- 프로젝트 경로가 존재하지 않음
- 입력 경로가 디렉터리가 아님
- 프로젝트 경로를 읽을 수 없음
- 지원하는 빌드 파일이 없음

Validator는 Rich, Typer, Console에 의존하지 않는다. CLI 레이어가 `ProjectValidationError`를 사용자 친화적 메시지와 non-zero exit code로 변환하며 traceback은 출력하지 않는다.

---

## 패키지 구조

```text
src/onecall_ai/
├── analyzer/
│   ├── __init__.py
│   ├── exceptions.py
│   ├── models.py
│   └── validator.py
└── cli/
    ├── analyze.py
    └── main.py
```

- `exceptions.py`: `ProjectValidationError`
- `models.py`: `ValidatedProject`
- `validator.py`: 지원 파일 목록과 `validate_project()`
- `cli/analyze.py`: CLI 인자, 출력, exit code 처리
- `cli/main.py`: `analyze` 명령 등록

---

## 테스트 계획

pytest의 `tmp_path`로 외부 프로젝트에 의존하지 않는 임시 프로젝트를 구성한다.

- Gradle, Gradle Kotlin DSL, Maven 프로젝트 성공
- `settings.gradle`만 존재하는 프로젝트 성공
- 여러 빌드 파일 반환 및 고정 순서
- 상대 경로 입력과 절대 경로 정규화
- 존재하지 않는 경로 실패
- 파일 경로 입력 실패
- 읽을 수 없는 경로 실패는 권한 함수 mocking으로 검증
- 지원 빌드 파일이 없는 디렉터리 실패
- CLI 성공 출력
- CLI 실패의 non-zero exit code와 traceback 미출력

---

## Definition of Done

- [x] Phase 2.1 문서가 존재한다.
- [x] `validate_project(path: str | Path) -> ValidatedProject` API가 존재한다.
- [x] 검증 결과가 정규화된 절대 경로와 고정 순서의 빌드 파일명을 반환한다.
- [x] 네 가지 사용자 입력 오류를 명확한 메시지로 구분한다.
- [x] Validator가 Rich와 Typer에 의존하지 않는다.
- [x] `onecall-ai analyze <project-path>`가 검증 결과를 출력한다.
- [x] CLI 실패가 traceback 없이 non-zero exit code를 반환한다.
- [x] 요구된 Validator 및 CLI 테스트가 존재한다.
- [x] `ruff check .`과 `pytest`가 통과한다.
- [x] 기존 `version`, `doctor`, `init` 명령을 깨뜨리지 않는다.
- [x] Phase 2.1 제외 범위가 구현되지 않는다.
