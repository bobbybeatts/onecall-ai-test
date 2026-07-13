# Phase 2.8 — Package Analyzer

## 목적

Phase 2.7의 `JavaSourceInfo`가 제공하는 Java source file만 읽어 package 선언을 추출하고, package별 source file 정보를 결정론적인 immutable 결과로 반환한다.

이번 Phase는 package 선언과 경로 정합성까지만 분석한다. Java 역할, import, annotation, class 구조 또는 dependency 관계는 분석하지 않는다.

---

## 선행 조건

- Java Source Scanner가 지원 source root와 `.java` file을 `JavaSourceInfo`로 반환한다.
- `JavaSourceInfo.source_roots`와 `source_files`는 Scanner가 선택한 절대 `Path` tuple이다.
- Analyzer Service가 Phase 2.1~2.7 결과를 `ProjectAnalysis`로 조합한다.
- Package Analyzer는 프로젝트를 다시 검증하거나 source filesystem을 다시 탐색하지 않는다.

---

## 책임

- `JavaSourceInfo.source_files`에 포함된 파일 내용 읽기
- Java 주석과 문자열·문자 literal을 가린 뒤 package 선언 추출
- default package와 named package 구분
- package별 source file grouping
- package와 source root 상대 경로의 불일치 확인
- unreadable file, 잘못되거나 중복된 선언, 경로 불일치 warning 생성
- 결과와 source file의 중복 제거 및 deterministic 정렬
- 독립적인 immutable `PackageAnalysis` 반환
- Analyzer Service가 결과와 warning을 `ProjectAnalysis`에 조합할 수 있는 public API 제공

---

## 비책임

- 사용자 입력 또는 프로젝트 경로 검증
- Build Tool, Framework, Java Version 재탐지
- source root 또는 Java source file 재탐색
- Scanner 제외 directory 정책 재적용
- Controller, Service, Repository, Entity, DTO 등의 역할 분류
- import, annotation, class, interface, enum, record 분석
- dependency graph 또는 package dependency 분석
- Java compiler 수준의 문법 검증
- AST parser 또는 외부 dependency 도입
- 파일 수정 또는 package 선언 자동 보정
- CLI package 목록 출력 추가
- Memory Bank, RAG, Ollama/LLM 연동

---

## 입력과 출력

공개 API:

```python
analyze_packages(java_sources: JavaSourceInfo) -> PackageAnalysis
```

결과 모델:

```python
@dataclass(frozen=True)
class JavaPackageInfo:
    package_name: str | None
    source_files: tuple[Path, ...]


@dataclass(frozen=True)
class PackageAnalysis:
    packages: tuple[JavaPackageInfo, ...]
    warnings: tuple[str, ...] = ()
```

정책:

- `package_name=None`은 default package를 뜻한다.
- package가 없으면 `packages=()`를 반환한다.
- source file 경로는 입력의 `Path`를 유지하며 별도 project metadata를 중복 저장하지 않는다.
- 같은 package의 file은 하나의 `JavaPackageInfo`로 묶는다.
- 결과 모델과 public collection은 immutable이다.
- `PackageAnalysis`는 `ProjectAnalysis` 밖에서도 독립적으로 사용할 수 있다.
- 기존 `ProjectAnalysis` 직접 생성 코드와의 호환성을 위해 `packages` 필드의 기본값은 빈 `PackageAnalysis`이며, Analyzer Service는 항상 실제 분석 결과를 명시적으로 전달한다.

---

## Package 선언 추출 정책

MVP는 Java source의 처음 유효한 token 위치에서 다음 형태를 인식한다.

```java
package com.example.application;
```

- UTF-8로 읽고 UTF-8 BOM은 허용한다.
- identifier는 ASCII Java identifier의 대표 형태인 영문자, `_`, `$`로 시작하고 이후 영문자, 숫자, `_`, `$`를 허용한다.
- `.` 주변 whitespace는 허용하고 결과 package name에서는 제거한다.
- Java reserved keyword 또는 `true`, `false`, `null`, `_` 단독 segment는 유효한 package segment로 인정하지 않는다.
- Java compiler 또는 AST 수준의 전체 문법 검증은 수행하지 않는다.
- 처음 유효한 token이 package 선언이 아니면 뒤에 나타난 `package` 유사문을 선언으로 채택하지 않는다.

### 주석과 문자열 오탐 방지

선언 탐지 전에 다음 영역을 동일 길이의 whitespace로 가리고 newline은 보존한다.

- line comment (`// ...`)
- block comment (`/* ... */`)
- string literal (`"..."`)
- character literal (`'...'`)
- text block (`"""..."""`)

따라서 주석, 문자열, character literal, text block 안의 `package ...;`는 탐지 근거가 아니다. 이는 lexical masking 수준의 MVP이며 Java parser를 대체하지 않는다.

---

## Default package 정책

- 주석과 literal을 제외한 처음 유효한 token에 package 선언이 없으면 default package로 분류한다.
- source root 바로 아래의 default-package file은 정상이며 warning을 만들지 않는다.
- source root의 하위 directory에 있는 default-package file은 경로 불일치 warning을 만든다.
- 잘못되거나 misplaced된 package 선언은 값을 추측하지 않고 default package로 분류한다.
- 잘못된 선언은 이미 원인을 나타내는 warning을 만들기 때문에 같은 파일에 default-package 경로 warning을 추가하지 않는다.

---

## 잘못된 선언과 중복 선언 정책

- 처음 유효한 token이 `package`로 시작하지만 지원 문법에 맞지 않으면 malformed declaration warning을 만들고 default package로 분류한다.
- package 선언이 다른 Java token 뒤에 나타나면 misplaced declaration warning을 만들고 default package로 분류한다.
- 유효한 첫 package 선언 뒤에 추가 package 선언이 있으면 첫 값을 선택하고 duplicate declaration warning을 만든다.
- warning이 있어도 다른 source file 분석을 계속한다.

---

## Unreadable file 정책

- 각 source file은 독립적으로 읽는다.
- `OSError` 또는 UTF-8 decoding 실패가 발생하면 warning을 만들고 해당 file을 package 결과에서 제외한다.
- 읽지 못한 file을 default package로 추측하지 않는다.
- 다른 readable file의 분석은 계속한다.
- Package Analyzer는 unreadable 여부를 사전 탐색하거나 Scanner를 다시 호출하지 않는다.

---

## 경로와 Package 불일치 정책

package 선언이 분석 결과의 authoritative 값이다.

1. source file을 포함하는 `JavaSourceInfo.source_roots` 중 가장 구체적인 root를 선택한다.
2. named package의 segment와 source root 기준 부모 directory segment를 비교한다.
3. 값이 다르면 warning을 만들되 선언된 package group에 file을 유지한다.
4. default package는 source root 바로 아래에 있어야 하며 nested directory이면 warning을 만든다.
5. file이 알려진 source root 밖에 있으면 warning을 만들되 읽기와 package grouping은 계속한다.
6. malformed 또는 misplaced 선언은 default package로 분류하지만 추가 경로 warning은 만들지 않는다.

Package Analyzer는 불일치를 수정하거나 경로에서 package name을 추론하지 않는다.

---

## 정렬과 중복 제거 정책

- 중복 source file 입력은 `Path` 값 기준으로 한 번만 처리한다.
- source file은 POSIX 경로 문자열 기준 오름차순으로 처리하고 결과에서도 정렬한다.
- package는 default package를 먼저 두고, named package는 package name 오름차순으로 정렬한다.
- warning은 정렬된 source file 처리 순서와 file 내부 검사 순서로 유지한다.
- filesystem iteration 순서에 의존하지 않는다.

---

## Warning 정책

다음 상황에 warning을 만든다.

- source file 읽기 또는 UTF-8 decoding 실패
- malformed 또는 misplaced package 선언
- 중복 package 선언
- named/default package와 source root 상대 경로 불일치
- 알려진 source root 밖의 source file

다음 상황은 warning이 아니다.

- 빈 `JavaSourceInfo`
- source root 바로 아래의 정상적인 default-package file
- 서로 다른 package가 함께 존재하는 경우
- 주석 또는 literal 안에만 존재하는 package 유사 문자열

warning은 현재 프로젝트 convention에 따라 문자열 tuple로 반환한다.

---

## Analyzer Service와 ProjectAnalysis 연결

`ProjectAnalysis`에 다음 필드를 추가한다.

```python
packages: PackageAnalysis
```

Service는 Java Source Scanner 다음에 `analyze_packages(java_sources)`를 한 번 호출한다. Scanner가 반환한 동일 `JavaSourceInfo` 객체를 전달하고 결과 객체를 재구성하지 않는다.

전체 warning 합산 순서는 다음과 같다.

1. Build Tool Detector
2. Java Version Detector
3. Java Source Scanner
4. Package Analyzer

Package Analyzer의 내부 parsing 또는 경로 정책은 Service가 복제하지 않는다.

---

## CLI 반영

기존 `analyze` CLI의 Project Path, Build Files, Build Tool, Project Name, Framework, Java Version, Warnings 출력과 exit code를 유지한다.

이번 Phase에서는 package 목록이나 개수를 새 CLI field로 출력하지 않는다. Package Analyzer warning은 `ProjectAnalysis.warnings`에 포함되므로 기존 warning count와 상세 목록으로 표시된다. CLI는 Package Analyzer를 직접 호출하거나 parsing 세부사항을 알지 않는다.

---

## 테스트 전략

### 선언과 grouping

- named package 추출
- 같은 package의 여러 file grouping
- 여러 package와 default package 정렬
- BOM과 `.` 주변 whitespace 처리
- 빈 source 결과
- 중복 source file 제거

### Default, malformed, false positive

- source root 직속 default package
- nested default package warning
- malformed와 missing semicolon 선언
- 다른 token 뒤의 misplaced 선언
- 중복 선언에서 첫 값 선택과 warning
- line/block comment, string, character, text block 내부 유사 문자열 무시

### 읽기와 경로

- unreadable file warning, skip, 다른 file 분석 지속
- UTF-8 decoding 실패
- named package와 directory 불일치 warning 및 선언값 유지
- 알려진 source root 밖의 file warning
- Scanner 결과에 없는 Java file 미분석

### Model, Service, CLI

- 결과 모델 불변성
- Package Analyzer가 `JavaSourceInfo.source_files`만 소비하고 Validator/Scanner를 재호출하지 않음
- package root public export
- Analyzer Service 호출 순서와 동일 `JavaSourceInfo` 전달
- `ProjectAnalysis.packages`에 동일 결과 객체 저장
- Package Analyzer warning의 전체 warning 합산 순서
- 기존 CLI field와 exit code 유지
- Package warning이 기존 Warnings 출력에 포함됨
- Phase 2.1~2.7 전체 회귀 테스트 유지

테스트는 pytest와 `tmp_path`를 사용한다. unreadable 또는 decoding 실패는 host permission에 의존하지 않도록 mocking 또는 명시적인 byte fixture로 검증한다.

---

## 다음 Phase와의 연결

`PackageAnalysis`는 이후 역할 분류, project structure 요약 또는 Memory Bank 입력이 될 수 있다. 후속 Analyzer는 이 결과를 소비하고 package 선언을 다시 parsing하지 않아야 한다.

Phase 2.9 Semantic Analysis Architecture는 `ProjectAnalysis`와 별도인 Semantic Analysis 계층, Memory Bank 경계와 후속 구현 순서를 설계한다. 상세 방향은 `phase-02-9-semantic-analysis-architecture.md`와 `docs/architecture/semantic-analysis.md`를 따른다.

Phase 2.8 완료 시점에는 역할 모델, import 관계, dependency graph, AST 또는 후속 Phase placeholder를 만들지 않았다.

---

## Definition of Done

- [x] Phase 2.8 문서가 구현과 일치한다.
- [x] frozen package 결과 모델이 존재한다.
- [x] `analyze_packages(java_sources: JavaSourceInfo) -> PackageAnalysis` API가 존재한다.
- [x] default, named, malformed, duplicate package 정책이 적용된다.
- [x] 주석과 literal의 package 유사 문자열을 오탐하지 않는다.
- [x] unreadable file과 경로 불일치가 문서화된 warning으로 처리된다.
- [x] 결과가 중복 제거되고 deterministic하게 정렬된다.
- [x] Analyzer가 source filesystem을 재탐색하거나 선행 책임을 재수행하지 않는다.
- [x] Analyzer Service와 `ProjectAnalysis`가 package 결과를 조합한다.
- [x] 기존 CLI field, public behavior와 exit code가 유지된다.
- [x] 요구된 Analyzer, Service, CLI 회귀 테스트가 존재한다.
- [x] `ruff check .`, `pytest`, CLI 수동 검증, `git diff --check`가 통과한다.
- [x] 역할 분류, import·annotation·class 분석, dependency graph와 AST가 구현되지 않는다.
- [x] commit과 push가 수행되지 않는다.
