# Phase 2.7 — Java Source Scanner

## 목적

검증된 프로젝트에서 지원하는 Java source root와 그 아래의 Java source file을 결정론적으로 발견하고, 이후 역할 분류와 Package Analyzer가 재사용할 수 있는 독립적인 immutable 결과를 반환한다.

이번 Phase는 file discovery까지만 담당한다. Java 파일 내용을 읽거나 Controller, Service, Repository, Entity, DTO 같은 역할을 판정하지 않는다.

---

## 선행 조건

- `validate_project()`가 프로젝트 경로를 검증하고 정규화된 `ValidatedProject`를 반환한다.
- `ValidatedProject.path`는 프로젝트 root의 절대 경로이다.
- Analyzer Service가 Phase 2.1~2.6 결과를 `ProjectAnalysis`로 조합한다.
- Scanner는 Validator의 경로 검증이나 build file 탐색을 반복하지 않는다.

---

## 책임

- 문서화된 Java source root 후보 확인
- source root 아래의 `.java` regular file 재귀 탐색
- 제외 디렉터리 pruning
- symlink path 제외
- unreadable path와 filesystem traversal 실패의 warning 생성
- source root와 source file의 중복 제거 및 deterministic 정렬
- immutable `JavaSourceInfo` 반환
- Analyzer Service가 Scanner 결과와 warning을 `ProjectAnalysis`에 조합할 수 있는 public API 제공

---

## 비책임

- 사용자 입력 경로 검증
- 프로젝트 root 또는 Build Tool 재탐지
- build file, Framework, Java Version 재분석
- Java source file 내용 읽기
- Java AST 또는 annotation 분석
- Controller, Service, Repository, Entity, DTO 역할 분류와 count
- package name 추출 또는 Package Analyzer
- QueryDSL 탐지
- test source 및 generated source 분석
- 멀티모듈 source root 자동 탐색
- Kotlin 또는 다른 언어 source 탐색
- CLI 출력 필드 추가
- JSON, Memory Bank, RAG, Ollama/LLM 연동

---

## 입력과 출력

공개 API:

```python
scan_java_sources(project: ValidatedProject) -> JavaSourceInfo
```

결과 모델:

```python
@dataclass(frozen=True)
class JavaSourceInfo:
    source_roots: tuple[Path, ...]
    source_files: tuple[Path, ...]
    warnings: tuple[str, ...] = ()
```

### 결과 모델 정책

- source root와 source file은 정규화된 프로젝트 경로를 기준으로 한 절대 `Path`이다.
- collection은 immutable tuple이다.
- 파일 내용, 역할, package, line count 같은 metadata를 미리 추가하지 않는다.
- source root가 없거나 Java file이 없으면 빈 tuple을 반환한다.
- `JavaSourceInfo`는 `ProjectAnalysis` 밖에서도 독립적으로 사용할 수 있다.

---

## Source root 탐지 정책

MVP에서 지원하는 source root 후보는 다음 하나이다.

```text
<project-root>/src/main/java
```

정책:

1. Scanner는 `ValidatedProject.path` 아래의 고정 후보만 확인한다.
2. 프로젝트 전체를 검색해 임의의 `src/main/java`를 찾지 않는다.
3. 하위 module의 source root는 자동 발견하지 않는다.
4. `src/test/java`는 후보가 아니며 탐색하지 않는다.
5. 후보가 존재하지 않으면 정상적인 미탐지로 보고 warning 없이 빈 결과를 반환한다.
6. 후보가 directory가 아니거나 symlink이면 warning과 함께 건너뛴다.
7. 후보가 readable/searchable하지 않으면 warning과 함께 건너뛴다.

향후 source root 후보가 추가되면 전용 Phase에서 우선순위와 멀티모듈 정책을 다시 확정한다.

---

## Java source file 탐색 정책

- source root 아래를 재귀적으로 탐색한다.
- suffix가 정확히 `.java`인 regular file만 결과에 포함한다.
- 대소문자를 변환하지 않으므로 `.JAVA`는 포함하지 않는다.
- filename과 filesystem metadata만 확인하며 file content는 읽지 않는다.
- non-Java file, directory, socket와 기타 special path는 결과에서 제외한다.
- symlink file과 symlink directory는 따라가지 않고 결과에서도 제외한다.

---

## 제외 디렉터리 정책

source root 아래에서 다음 이름과 정확히 일치하는 directory는 진입하지 않는다.

```text
build
target
generated
.gradle
.git
```

제외는 source root 기준 어느 깊이에서든 적용한다. `src/test/java`는 source root 바깥이므로 애초에 탐색 대상이 아니다. 이름 일부가 일치하는 `generated-api` 같은 directory는 제외하지 않는다.

제외 directory는 의도적으로 무시하는 경로이므로 warning을 만들지 않는다.

---

## 정렬과 중복 제거 정책

- source root는 프로젝트 root 기준 POSIX 상대 경로의 오름차순으로 정렬한다.
- source file도 프로젝트 root 기준 POSIX 상대 경로의 오름차순으로 정렬한다.
- 정렬은 case-sensitive이며 host filesystem의 iteration 순서에 의존하지 않는다.
- 동일한 `Path`가 여러 후보 또는 traversal 경로에서 발견되면 한 번만 반환한다.
- 중복 제거 후 정렬해 결과가 항상 deterministic하도록 한다.
- symlink target을 따라가지 않으므로 symlink alias는 중복 후보로 포함하지 않는다.

---

## Unreadable path와 오류 정책

Scanner는 source discovery의 부분 실패를 프로젝트 validation 실패로 바꾸지 않는다.

### 정상 빈 결과

- source root 후보가 없음
- readable source root는 있으나 `.java` file이 없음

위 경우 warning 없이 빈 `source_files`를 반환한다.

### Warning과 skip

다음 경로는 warning을 추가하고 해당 path만 건너뛴다.

- source root 후보가 directory가 아님
- source root 후보가 symlink임
- source root 또는 하위 directory에 read/search 권한이 없음
- Java file에 read 권한이 없음
- path metadata 확인 또는 directory iteration에서 `OSError` 발생

warning에는 프로젝트 root 기준 상대 경로를 포함한다. 한 path의 실패가 다른 readable path 탐색을 중단시키지 않는다. warning은 source root 및 directory traversal의 deterministic 순서로 반환한다.

Scanner는 `ProjectValidationError`를 생성하지 않고, 예상하지 못한 programming/internal contract 오류를 광범위하게 삼키지 않는다.

---

## Symlink 정책

- source root symlink는 warning과 함께 제외한다.
- source root 아래 symlink file과 directory는 따라가지 않고 조용히 제외한다.
- 프로젝트 바깥 경로로의 traversal을 허용하지 않는다.
- symlink target의 Java file을 실제 source file로 간주하지 않는다.

---

## Analyzer Service와 ProjectAnalysis 연결

Phase 2.6에서 확정한 Service orchestration 책임을 유지하기 위해 Scanner를 Analyzer Service에 연결한다.

```python
@dataclass(frozen=True)
class ProjectAnalysis:
    project: ValidatedProject
    build: BuildInfo
    metadata: BuildMetadata
    framework: FrameworkInfo
    java_version: JavaVersionInfo
    java_sources: JavaSourceInfo
    warnings: tuple[str, ...] = ()
```

Service는 Java Version Detector 다음에 `scan_java_sources(project)`를 한 번 호출한다. `ProjectAnalysis.warnings` 합산 순서는 다음과 같다.

1. `BuildInfo.warnings`
2. `JavaVersionInfo.warnings`
3. `JavaSourceInfo.warnings`

Scanner 결과 객체는 재구성하지 않고 그대로 `ProjectAnalysis.java_sources`에 저장한다.

---

## CLI 정책

이번 Phase에서는 CLI 출력 field를 추가하지 않는다. CLI는 기존 `analyze_project()`를 계속 한 번 호출하며 Project Path, Build Files, Build Tool, Project Name, Framework, Java Version, Warnings 출력을 유지한다.

Scanner warning은 `ProjectAnalysis.warnings`에 포함되므로 기존 Warnings 개수와 상세 목록을 통해 표시될 수 있다. source root와 file 목록 자체의 presentation은 후속 CLI scope에서 결정한다.

---

## 테스트 전략

### Source root와 file discovery

- `src/main/java` source root 탐지
- root 아래 중첩 Java file 탐지
- Java file이 없는 root
- source root가 없는 프로젝트
- non-Java file과 `.JAVA` 제외
- `src/test/java` 미탐색
- 하위 module의 `src/main/java` 미탐색

### Exclusion, sorting, deduplication

- 모든 제외 directory pruning
- 유사하지만 정확히 일치하지 않는 directory 탐색
- filesystem 생성 순서와 무관한 source file 정렬
- 중복 source root 후보와 file 결과 제거
- symlink file/directory 미탐색

### Unreadable와 오류

- unreadable source root warning과 skip
- unreadable nested directory warning과 다른 file 탐색 지속
- unreadable Java file warning과 skip
- directory iteration `OSError` warning과 부분 결과 유지
- source root가 file 또는 symlink인 경우 warning

### Model, Service, CLI

- `JavaSourceInfo` 불변성
- Scanner가 Validator를 다시 호출하지 않음
- package root public export
- Analyzer Service 호출 순서에 Scanner 추가
- 동일한 `ValidatedProject` 객체 전달
- `ProjectAnalysis.java_sources`에 동일 결과 객체 저장
- Scanner warning의 전체 warning 합산 순서
- 기존 CLI 출력과 Phase 2.1~2.6 테스트 유지

테스트는 pytest와 `tmp_path`를 사용하며 filesystem 권한이나 iteration failure는 mocking으로 안정화한다.

---

## Phase 2.8과의 연결

Phase 2.8 Package Analyzer는 `JavaSourceInfo.source_files`를 입력으로 소비하고 filesystem을 다시 탐색하지 않는다. package 선언, grouping, 경로 정합성 정책은 `phase-02-8-package-analyzer.md`가 소유한다.

Phase 2.7 완료 시점에는 역할 결과 모델, package 결과 모델, count field 또는 placeholder를 만들지 않았다.

---

## Definition of Done

- [x] Phase 2.7 문서가 구현과 일치한다.
- [x] frozen `JavaSourceInfo` 모델이 존재한다.
- [x] `scan_java_sources(project: ValidatedProject) -> JavaSourceInfo` API가 존재한다.
- [x] `src/main/java`와 Java regular file만 탐지한다.
- [x] 제외 directory, symlink, unreadable path 정책이 적용된다.
- [x] source root와 file 결과가 중복 제거되고 deterministic하게 정렬된다.
- [x] Scanner가 Validator와 기존 Detector/Parser 책임을 재수행하지 않는다.
- [x] Analyzer Service와 `ProjectAnalysis`가 Scanner 결과를 조합한다.
- [x] 기존 CLI 출력과 public behavior가 유지된다.
- [x] 요구된 Scanner, Service, CLI 회귀 테스트가 존재한다.
- [x] `ruff check .`, `pytest`, CLI 수동 검증, `git diff --check`가 통과한다.
- [x] 역할 분류와 Package Analyzer가 구현되지 않는다.
- [x] commit과 push가 수행되지 않는다.
