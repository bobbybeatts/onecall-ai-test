# Phase 2 — Project Analyzer

## 목표

`onecall-ai analyze <project-path>` 명령을 통해 대상 프로젝트의 기본 기술 구성과 소스 구조를 분석한다.

이번 Phase의 핵심 목표는 AI 모델을 사용해 코드를 해석하는 것이 아니라, 이후 Memory Bank와 RAG가 활용할 수 있는 **신뢰 가능한 정적 프로젝트 메타데이터**를 수집하는 것이다.

> 이 문서는 Phase 2의 초기 상위 설계와 전체 MVP 목표를 보존한다. 현재 구현 상태와 세부 Phase 순서는 `docs/architecture/roadmap.md`, 실제 데이터 흐름은 `docs/architecture/analyzer-pipeline.md`, 확정 정책은 Phase 2.1~2.5 전용 문서를 우선한다.

Project Analyzer는 다음 단계의 기반이 된다.

```text
Project Analyzer
    ↓
Memory Bank Generator
    ↓
RAG Indexer
    ↓
AI Agent
    ↓
Code Generation
```

---

## 요구사항

### 1. CLI 명령

다음 명령을 제공한다.

```bash
onecall-ai analyze <project-path>
```

현재 디렉터리를 분석할 수 있어야 한다.

```bash
onecall-ai analyze .
```

절대 경로와 상대 경로를 모두 지원한다.

```bash
onecall-ai analyze ~/Developer/OneCall/PROJECT/onecall-api
onecall-ai analyze ../onecall-api
```

### 2. 프로젝트 경로 검증

분석 전에 다음 항목을 검증한다.

- 입력 경로가 존재하는가
- 입력 경로가 디렉터리인가
- 프로젝트 루트로 판단할 수 있는 파일이 존재하는가
- 읽기 가능한 경로인가

지원하는 프로젝트 루트 판단 파일은 다음과 같다.

- `build.gradle`
- `build.gradle.kts`
- `pom.xml`
- `settings.gradle`
- `settings.gradle.kts`

유효하지 않은 경로는 명확한 오류 메시지와 non-zero exit code를 반환한다.

### 3. 프로젝트 기본 정보 분석

다음 정보를 분석한다.

- 프로젝트명
- Framework
- Build Tool
- Java Version
- QueryDSL 사용 여부

#### 프로젝트명

다음 우선순위로 판별한다.

1. `settings.gradle` 또는 `settings.gradle.kts`의 `rootProject.name`
2. `pom.xml`의 `artifactId`
3. 대상 프로젝트 디렉터리명

#### Framework

MVP에서는 Spring Boot 여부만 판별한다.

다음 중 하나가 발견되면 Spring Boot 프로젝트로 판단한다.

- Gradle plugin의 `org.springframework.boot`
- Maven parent 또는 dependency의 `spring-boot`
- 소스 코드의 `@SpringBootApplication`

출력 값은 다음 중 하나를 사용한다.

- `Spring Boot`
- `Unknown`

#### Build Tool

다음 규칙으로 판별한다.

- `build.gradle` 또는 `build.gradle.kts` → `Gradle`
- Gradle build 파일이 없고 `settings.gradle` 또는 `settings.gradle.kts`만 있음 → 경고와 함께 `Gradle`
- Gradle 관련 파일이 없고 `pom.xml`만 있음 → `Maven`
- 판별 불가 → `Unknown`

Gradle 관련 파일과 `pom.xml`이 모두 존재하면 MVP에서는 `Gradle`을 우선한다. settings 파일은 있지만 Gradle build 파일이 없으면 경고 정보를 추가한다.

#### Java Version

다음 설정을 순서대로 확인한다.

Gradle:

- Java toolchain의 `languageVersion`
- `sourceCompatibility`
- `targetCompatibility`

Maven:

- `maven.compiler.release`
- `java.version`
- `maven.compiler.source`
- `maven.compiler.target`
- `maven-compiler-plugin`의 `release`, `source`, `target`

Java Version Detector의 상세 범위, 정규화, 충돌 및 warning 정책은 `phase-02-5-java-version-detector.md`를 따른다.

버전을 찾지 못하면 `Unknown`으로 출력한다.

#### QueryDSL

다음 중 하나 이상이 발견되면 활성화된 것으로 판단한다.

- `querydsl-jpa`
- `querydsl-core`
- `com.querydsl`
- `Q` 타입 import 또는 QueryDSL 관련 소스 사용

출력 값은 다음과 같다.

- `Enabled`
- `Disabled`

### 4. 프로젝트 구조 분석

Java 소스 파일을 기준으로 다음 개수를 집계한다.

- Controller
- Service
- Repository
- Entity
- DTO

기본 탐색 대상은 다음 디렉터리이다.

```text
src/main/java
```

테스트 코드는 집계하지 않는다.

```text
src/test/java
```

생성 소스도 기본적으로 집계하지 않는다.

```text
build/
target/
generated/
.gradle/
```

### 5. 분류 규칙

MVP에서는 파일명, 패키지 경로, 주요 애너테이션을 조합해 분류한다.

#### Controller

다음 조건 중 하나를 만족하면 Controller로 집계한다.

- 파일명이 `Controller.java`로 끝남
- `@RestController` 사용
- `@Controller` 사용

#### Service

다음 조건 중 하나를 만족하면 Service로 집계한다.

- 파일명이 `Service.java`로 끝남
- 파일명이 `ServiceImpl.java`로 끝남
- `@Service` 사용

#### Repository

다음 조건 중 하나를 만족하면 Repository로 집계한다.

- 파일명이 `Repository.java`로 끝남
- 파일명이 `QueryRepository.java`로 끝남
- `JpaRepository`, `CrudRepository`, `PagingAndSortingRepository` 상속
- `@Repository` 사용

#### Entity

다음 조건 중 하나를 만족하면 Entity로 집계한다.

- `@Entity` 사용
- 프로젝트의 entity 패키지 아래 위치

`@Embeddable`, `@MappedSuperclass`만 사용하는 클래스는 MVP에서 Entity 개수에 포함하지 않는다.

#### DTO

다음 조건 중 하나를 만족하면 DTO로 집계한다.

- 파일명이 `Dto.java`로 끝남
- 파일명이 `Req.java`로 끝남
- 파일명이 `Res.java`로 끝남
- 파일명이 `Request.java`로 끝남
- 파일명이 `Response.java`로 끝남
- `dto`, `request`, `response` 패키지 아래 위치

한 파일이 여러 분류 조건에 일치해도 각 카테고리별로 한 번만 집계한다.

---

## MVP 범위

이번 Phase에서는 다음 기능만 구현한다.

### 포함

- `analyze` CLI 명령
- 프로젝트 경로 검증
- Gradle / Maven 판별
- Spring Boot 판별
- Java 버전 판별
- Controller 개수
- Service 개수
- Repository 개수
- Entity 개수
- DTO 개수
- QueryDSL 사용 여부
- Rich Table 또는 읽기 쉬운 CLI 결과 출력
- 정상/오류 exit code
- 단위 테스트
- Phase 문서 및 README 사용 예시 반영

### 제외

다음 기능은 이번 Phase에 포함하지 않는다.

- Java AST 기반 상세 분석
- 메서드 호출 흐름 분석
- Controller → Service → Repository 연결 분석
- 트랜잭션 패턴 분석
- 예외 처리 패턴 분석
- Swagger 패턴 분석
- 코딩 컨벤션 추론
- Memory Bank 파일 생성
- RAG 인덱싱
- Embedding 생성
- Vector DB 저장
- Ollama 호출
- AI 기반 분석
- 코드 생성
- JSON 파일 저장
- Git 분석
- Kotlin 소스 구조 분석
- Next.js / TypeScript 프로젝트 분석
- 멀티 모듈 프로젝트의 모듈별 상세 통계

이번 MVP의 결과는 화면 출력까지만 제공한다. JSON 저장과 Memory Bank 연계는 후속 Phase에서 추가한다.

---

## 제안 구조

현재 CLI 구조를 유지하면서 분석 로직을 CLI 레이어에서 분리한다.

```text
src/onecall_ai/
├── analyzer/
│   ├── __init__.py
│   ├── detector.py
│   ├── models.py
│   ├── scanner.py
│   └── service.py
└── cli/
    ├── __init__.py
    ├── analyze.py
    ├── doctor.py
    ├── init.py
    └── main.py
```

### 책임

#### `cli/analyze.py`

- CLI 인자 수신
- Analyzer Service 호출
- 결과 출력
- 사용자 오류 메시지 출력
- exit code 처리

#### `analyzer/models.py`

분석 결과 모델을 정의한다.

예시:

```python
@dataclass(frozen=True)
class ProjectAnalysis:
    project_name: str
    framework: str
    build_tool: str
    java_version: str
    controller_count: int
    service_count: int
    repository_count: int
    entity_count: int
    dto_count: int
    querydsl_enabled: bool
```

#### `analyzer/detector.py`

- 프로젝트명 판별
- Framework 판별
- Build Tool 판별
- Java Version 판별
- QueryDSL 판별

#### `analyzer/scanner.py`

- Java 파일 탐색
- 제외 디렉터리 처리
- 소스 유형별 파일 분류 및 개수 집계

#### `analyzer/service.py`

- 경로 검증
- detector와 scanner 조합
- 최종 `ProjectAnalysis` 반환

CLI는 분석 규칙을 직접 가지지 않는다.

---

## 출력 형식

성공 시 다음과 같이 출력한다.

```text
Project Analysis

Project      : onecall-api
Framework    : Spring Boot
Build        : Gradle
Java         : 17
Controllers  : 128
Services     : 214
Repositories : 91
Entities     : 185
DTOs         : 632
QueryDSL     : Enabled

Analysis completed.
```

Rich를 사용한다면 두 열의 Table로 표현한다.

오류 예시는 다음과 같다.

```text
Error: Project path does not exist: /invalid/project
```

```text
Error: No supported build file was found in: /path/to/project
```

---

## 구현 순서

### Step 1. Phase 문서 작성

- 본 문서 작성
- MVP 범위 확정
- 제외 범위 명시

### Step 2. 분석 결과 모델 작성

- `ProjectAnalysis` dataclass 작성
- 결과 필드와 타입 확정

### Step 3. 프로젝트 경로 검증 작성

- 경로 존재 여부
- 디렉터리 여부
- 지원 빌드 파일 여부
- 사용자 친화적 예외 정의

### Step 4. 기본 기술 감지 작성

- 프로젝트명
- Build Tool
- Spring Boot
- Java Version
- QueryDSL

### Step 5. 소스 스캐너 작성

- `src/main/java` 탐색
- 제외 경로 처리
- Controller / Service / Repository / Entity / DTO 집계

### Step 6. Analyzer Service 작성

- 검증
- 감지
- 집계
- 분석 결과 반환

### Step 7. CLI 연결

- `onecall-ai analyze <project-path>` 등록
- Rich 출력
- 오류 exit code 처리

### Step 8. 테스트 작성

임시 샘플 프로젝트 fixture를 생성해 다음 케이스를 검증한다.

- Gradle Spring Boot 프로젝트
- Maven Spring Boot 프로젝트
- Java 버전 감지
- QueryDSL 활성화 감지
- 각 소스 유형 개수 집계
- 존재하지 않는 경로
- 파일 경로 입력
- 빌드 파일이 없는 디렉터리
- 생성 파일 및 테스트 파일 제외

### Step 9. 문서 갱신

- `README.md` 명령 예시 추가
- 필요 시 `docs/installation` 또는 CLI 문서 갱신

### Step 10. 전체 검증

```bash
ruff check src tests
pytest
onecall-ai version
onecall-ai doctor
onecall-ai init
onecall-ai analyze <sample-project-path>
```

### Step 11. Commit

권장 Commit 메시지:

```text
feat: add project analyzer command
```

문서만 먼저 별도 Commit하지 않고, `analyze` MVP 구현과 테스트 및 문서를 하나의 기능 Commit으로 묶는다.

---

## Definition of Done

다음 조건을 모두 만족하면 Phase 2 MVP가 완료된 것으로 판단한다.

- [ ] `docs/phase/phase-02-project-analyzer.md`가 존재한다.
- [ ] `onecall-ai analyze <project-path>`가 실행된다.
- [ ] 상대 경로와 절대 경로를 지원한다.
- [ ] 존재하지 않는 경로에 대해 명확한 오류를 출력한다.
- [ ] 빌드 파일이 없는 경로를 거부한다.
- [ ] Gradle과 Maven을 판별한다.
- [ ] Spring Boot 여부를 판별한다.
- [ ] Java 버전을 판별하거나 `Unknown`으로 출력한다.
- [ ] Controller 개수를 출력한다.
- [ ] Service 개수를 출력한다.
- [ ] Repository 개수를 출력한다.
- [ ] Entity 개수를 출력한다.
- [ ] DTO 개수를 출력한다.
- [ ] QueryDSL 사용 여부를 출력한다.
- [ ] 테스트 및 생성 소스를 집계에서 제외한다.
- [ ] 주요 분석 규칙에 대한 테스트가 존재한다.
- [ ] `ruff check src tests`가 통과한다.
- [ ] `pytest`가 통과한다.
- [ ] 기존 `version`, `doctor`, `init` 명령이 정상 동작한다.
- [ ] README에 analyze 사용법이 반영된다.
- [ ] 기능 구현 후 하나의 Commit으로 기록한다.

---

## 향후 확장 계획

### 후속 확장 — Structured Output

분석 결과를 JSON 파일로 저장한다.

```bash
onecall-ai analyze <project-path> --output analysis.json
```

향후 Memory Bank Generator가 동일한 분석 모델을 재사용할 수 있도록 한다.

### 후속 확장 — Multi-module Support

Gradle 및 Maven 멀티 모듈 프로젝트를 분석한다.

- 루트 프로젝트
- 하위 모듈
- 모듈별 Framework
- 모듈별 소스 통계
- 모듈 의존 관계

### 후속 확장 — Package Analysis

- 루트 패키지
- 패키지별 파일 개수
- 레이어 구조
- 도메인별 패키지 구조

### 후속 확장 — AST Analysis

정규식과 파일명 기반 분석을 Java Parser 또는 Tree-sitter 기반 분석으로 확장한다.

- 클래스 종류
- 애너테이션
- 상속 및 구현 관계
- 메서드 시그니처
- 생성자 주입 패턴
- Controller endpoint
- Repository interface

### Phase 2.5 — Java Version Detector

- Gradle toolchain과 source/target compatibility 탐지
- Maven compiler property와 plugin configuration 탐지
- Java 버전 정규화, 우선순위 및 충돌 warning
- 독립적인 `JavaVersionInfo` 결과

### Phase 2.6 — Analyzer Service

- Phase 2.1~2.5 분석 단계 orchestration
- 최종 Project Analysis 결과 모델 구성
- CLI와 재사용 가능한 플랫폼 분석 흐름 분리

상세 범위와 완료 상태는 `phase-02-6-analyzer-service.md`를 따른다.

### Phase 2.7 — Java Source Scanner

- `src/main/java` source root 탐지
- Java source file discovery
- 제외 directory, symlink, unreadable path 처리
- immutable `JavaSourceInfo`와 Analyzer Service 연결

상세 범위와 완료 상태는 `phase-02-7-java-source-scanner.md`를 따른다.

### Phase 2.8 — Package Analyzer

- `JavaSourceInfo.source_files`에서 package 선언 추출
- default package와 malformed/unreadable source 처리
- package별 source file grouping과 경로 정합성 warning
- immutable `PackageAnalysis`와 Analyzer Service 연결

상세 범위와 완료 상태는 `phase-02-8-package-analyzer.md`를 따른다.

### Phase 2.9 — Semantic Analysis Architecture

- 기존 `ProjectAnalysis`와 별도의 Semantic Analysis 계층 설계
- top-level type, 역할, endpoint, Repository/QueryDSL, dependency와 convention 결과 구조
- partial result, deterministic evidence와 coverage 정책
- Memory Bank 입력 경계와 Phase 2.10 이후 구현 순서
- 구현, AST library 선정과 dependency 추가는 제외

상세 범위와 완료 상태는 `phase-02-9-semantic-analysis-architecture.md`, 장기 구조는 `docs/architecture/semantic-analysis.md`와 `docs/architecture/memory-bank.md`를 따른다.

### Phase 2.10 — Java Source Facts / Top-Level Type Analyzer

- `JavaSourceInfo`와 `PackageAnalysis`를 입력으로 소비
- class, interface, enum, record, annotation type의 top-level 선언 추출
- import, top-level annotation, modifier, source path와 line provenance 보존
- file별 `Analyzed`, `Partial`, `Skipped` 상태와 warning
- lexical masking과 depth tracking, 외부 AST dependency 제외
- 기존 `ProjectAnalysis`와 Analyzer Service 미변경

상세 범위와 완료 상태는 `phase-02-10-java-source-facts.md`를 따른다.

### 후속 확장 — Architecture Flow

- Controller → Service 연결
- Service → Repository 연결
- QueryRepository 사용 관계
- DTO 입출력 관계
- Entity 참조 관계

### Phase 3 연계 — Memory Bank Generation

분석 결과로 다음 문서를 생성한다.

```text
memory-bank/
├── project-overview.md
├── architecture.md
├── package-structure.md
├── api-patterns.md
├── querydsl-patterns.md
└── coding-conventions.md
```

### 후속 확장 — Additional Project Types

- Next.js
- React
- TypeScript
- Python
- 복합 모노레포

---

## 설계 원칙

### Local First

Project Analyzer는 외부 네트워크나 AI API를 사용하지 않는다.

### Deterministic First

파일 시스템과 빌드 설정에서 확인 가능한 정보는 LLM이 아니라 결정론적 코드로 분석한다.

### Small Increment

이번 Phase에서는 프로젝트의 기본 구조만 분석한다. 패턴 학습과 코드 생성은 추가하지 않는다.

### Always Runnable

기능 추가 중에도 기존 CLI와 테스트는 항상 실행 가능한 상태를 유지한다.

### Platform First

분석 로직은 CLI에 종속시키지 않는다. 향후 IntelliJ Plugin, MCP Server, Web API가 동일한 Analyzer Service를 사용할 수 있어야 한다.

### Memory First

이번 결과는 화면 출력으로 시작하지만, 데이터 모델은 향후 Memory Bank와 RAG 입력으로 재사용할 수 있게 설계한다.

### Convention over Configuration

초기에는 OneCall의 Java/Spring Boot 프로젝트 구조를 우선 지원하되, 특정 회사 프로젝트 경로나 패키지명을 코드에 하드코딩하지 않는다.
