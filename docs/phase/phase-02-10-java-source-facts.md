# Phase 2.10 — Java Source Facts / Top-Level Type Analyzer

## 목적

Phase 2.7의 `JavaSourceInfo`와 Phase 2.8의 `PackageAnalysis`를 입력으로 받아 Java source file의 객관적인 file fact와 top-level type 선언을 결정론적으로 수집한다.

이번 Phase는 Semantic Analysis의 첫 구현 단계이다. 역할이나 framework 의미를 판정하지 않고, Phase 2.11 Role Classifier가 source를 다시 parsing하지 않아도 사용할 수 있는 선언·annotation·import provenance를 반환한다.

---

## 선행 조건

- `JavaSourceInfo.source_files`는 Scanner가 선택한 Java main source file이다.
- `PackageAnalysis`는 source file별 authoritative package 결과를 제공한다.
- Package Analyzer의 warning과 package parsing 정책은 Phase 2.8이 소유한다.
- 기존 `ProjectAnalysis`와 Analyzer Service는 Phase 2.1~2.8 결과만 조합한다.

---

## 책임

- `JavaSourceInfo.source_files`만 결정론적 순서로 처리
- UTF-8 Java source 읽기와 UTF-8 BOM 허용
- comment와 literal을 제외한 lexical token 분석
- top-level class, interface, enum, record, annotation type 선언 추출
- 선언 이름, 종류, package, qualified name, source path와 1-based line 수집
- top-level type에 직접 선언된 최소 modifier 수집
- top-level type에 직접 적용된 annotation 이름과 line 수집
- 정상 import 선언의 객관적인 이름, static/wildcard 여부와 line 수집
- nested type 제외를 위한 brace depth 추적
- file별 `Analyzed`, `Partial`, `Skipped` 상태와 warning 반환
- immutable 결과와 deterministic ordering 제공

---

## 비책임

- 사용자 경로 검증 또는 Java source file 재탐색
- package 선언 parsing 또는 package 값 재판정
- Build Tool, Framework, Java Version 재탐지
- Controller, Service, Repository, Entity, DTO, Configuration, Exception 역할 분류
- Spring/Jakarta annotation 의미 또는 meta-annotation 판정
- API endpoint 분석
- import/type dependency graph와 reference resolution
- method, field, constructor 또는 method-level annotation 분석
- extends/implements와 generic type 해석
- nested, local, anonymous type 분석
- public type/file mismatch 수정 또는 Java compile validation
- 외부 AST dependency 또는 parser framework 도입
- 기존 `ProjectAnalysis` public API 변경
- Analyzer Service 또는 `SemanticAnalysis` 구현
- CLI field와 warning 변경
- Memory Bank, RAG, Ollama/LLM 연동

---

## Public API와 결과 모델

```python
analyze_java_source_facts(
    java_sources: JavaSourceInfo,
    packages: PackageAnalysis,
) -> JavaSourceFacts
```

```python
class JavaTypeKind(StrEnum):
    CLASS = "Class"
    INTERFACE = "Interface"
    ENUM = "Enum"
    RECORD = "Record"
    ANNOTATION = "Annotation"


class JavaTypeModifier(StrEnum):
    PUBLIC = "public"
    ABSTRACT = "abstract"
    FINAL = "final"
    SEALED = "sealed"
    NON_SEALED = "non-sealed"
    STRICTFP = "strictfp"


class JavaFileAnalysisStatus(StrEnum):
    ANALYZED = "Analyzed"
    PARTIAL = "Partial"
    SKIPPED = "Skipped"


@dataclass(frozen=True)
class JavaImportInfo:
    name: str
    is_static: bool
    is_wildcard: bool
    declaration_line: int


@dataclass(frozen=True)
class JavaAnnotationInfo:
    name: str
    declaration_line: int


@dataclass(frozen=True)
class JavaTopLevelTypeInfo:
    name: str
    qualified_name: str
    kind: JavaTypeKind
    package_name: str | None
    source_file: Path
    declaration_line: int
    modifiers: tuple[JavaTypeModifier, ...] = ()
    annotations: tuple[JavaAnnotationInfo, ...] = ()


@dataclass(frozen=True)
class JavaFileFacts:
    source_file: Path
    package_name: str | None
    imports: tuple[JavaImportInfo, ...]
    top_level_types: tuple[JavaTopLevelTypeInfo, ...]
    status: JavaFileAnalysisStatus
    warnings: tuple[str, ...] = ()


@dataclass(frozen=True)
class JavaSourceFacts:
    files: tuple[JavaFileFacts, ...]
    warnings: tuple[str, ...] = ()
```

### 모델 정책

- `JavaFileFacts`는 Scanner가 제공한 source file마다 하나 존재한다. package mapping이 없거나 file을 읽지 못해도 `Skipped` 결과로 provenance를 유지한다.
- `qualified_name`은 named package이면 `<package>.<name>`, default package이면 선언 이름이다.
- source path는 입력의 절대 `Path`를 유지한다. portable 상대 경로 변환은 Memory Bank mapper의 책임이다.
- line은 source의 1-based declaration 시작 line이다.
- import와 annotation은 의미를 판정하지 않은 source spelling fact이다.
- role, endpoint, inheritance, member 또는 미래 결과 placeholder를 추가하지 않는다.
- 모든 결과 모델과 public collection은 immutable이다.

---

## Parsing 전략 검토와 결정

### 검토 fixture

MVP 결정에는 다음 source 형태를 사용한다.

- comment와 literal 안의 `class`, `interface`, `record`, `@interface`
- text block 안의 여러 줄 type 유사 문자열
- type annotation과 annotation argument
- generic record header
- 한 file의 여러 top-level 선언
- top-level type 내부 nested type
- malformed type name과 unbalanced brace

### Regex 단독

장점은 구현이 작지만 brace context를 유지하지 못한다. nested type, comment/literal, annotation argument와 여러 선언에서 false positive 또는 복잡한 보정이 필요하므로 전체 file parser로 사용하지 않는다.

### Lexical analysis

comment/literal을 동일 길이 whitespace로 masking하고 token position과 brace/parenthesis depth를 추적하면 이번 범위의 top-level 경계, declaration line과 annotation/import fact를 결정론적으로 수집할 수 있다. Java grammar 전체를 구현하지 않고도 fixture 범위를 충족한다.

### AST

AST는 full grammar와 malformed recovery에 유리하지만 외부 dependency, Java version compatibility와 adapter 책임이 추가된다. 이번 Phase는 method/member, inheritance, nested type, symbol resolution을 요구하지 않으므로 비용이 범위를 초과한다.

### 결정

Phase 2.10은 작은 lexical tokenizer와 depth tracking을 사용한다. regex는 tokenization과 이미 경계가 정해진 lexical pattern에만 사용한다. 외부 AST parser를 도입하지 않는다.

AST 재검토 gate는 `docs/architecture/semantic-analysis.md`를 유지한다. 후속 Phase의 실제 fixture가 lexical 방식의 안정적 범위를 넘을 때 별도 Phase/ADR에서 다시 결정한다.

---

## Lexical masking 정책

다음 영역은 원본과 같은 길이의 whitespace로 바꾸고 newline은 보존한다.

- line comment (`//`)
- block comment (`/* ... */`)
- string literal (`"..."`)
- character literal (`'...'`)
- text block (`"""..."""`)

따라서 해당 영역의 type keyword, annotation, import와 brace는 fact나 depth 근거가 아니다. masking은 source offset과 line 계산을 보존한다.

---

## Top-level type 정책

지원 선언:

```java
class Sample {}
interface SamplePort {}
enum SampleState {}
record SampleValue(String value) {}
@interface SampleMarker {}
```

- brace depth 0에서 시작한 선언만 top-level type이다.
- type body 안의 nested type은 결과에서 제외한다.
- 하나의 file에 여러 top-level 선언이 있으면 모두 반환한다.
- 선언 이름은 지원 ASCII Java identifier 형태를 사용하고 reserved keyword는 이름으로 인정하지 않는다.
- annotation type은 `@` token 다음 `interface` token으로 인식하며 일반 interface와 구분한다.
- package name은 source에서 다시 읽지 않고 `PackageAnalysis` 값을 사용한다.
- extends, implements, type parameter, record component와 body는 해석하지 않는다.
- 지원 type이 없는 정상 file은 `Analyzed`, 빈 `top_level_types`이며 warning이 아니다. `package-info.java`와 `module-info.java`도 이 정책을 따른다.

---

## Modifier 정책

명시적으로 선언된 다음 top-level modifier만 source 순서대로 보존한다.

- `public`
- `abstract`
- `final`
- `sealed`
- `non-sealed`
- `strictfp`

Java가 암시하는 modifier를 추론하지 않는다. 예를 들어 interface를 자동으로 `abstract`, record를 자동으로 `final`로 표시하지 않는다. 역할이나 접근성 의미를 판정하지 않는다.

---

## Annotation fact 정책

- top-level type 선언 바로 앞에 적용된 annotation의 source spelling과 line을 보존한다.
- qualified annotation name도 입력 spelling대로 보존한다. 예: `org.example.Marker`.
- annotation argument는 Phase 2.10 결과에 저장하지 않고 balanced parenthesis 범위만 건너뛴다.
- annotation의 Spring/Jakarta 의미, import resolution, meta-annotation과 target validity는 판정하지 않는다.
- package annotation, method/member annotation과 nested type annotation은 top-level type annotation 결과에 포함하지 않는다.
- malformed annotation argument 때문에 declaration 경계를 확정하지 못하면 file은 `Partial`이고 warning을 반환한다.

---

## Import fact 정책

지원 형식:

```java
import com.example.Marker;
import static com.example.Constants.VALUE;
import com.example.*;
```

- 정상 import의 normalized dotted name, `is_static`, `is_wildcard`, line을 보존한다.
- wildcard이면 trailing `.*`는 `name`에서 제거하고 `is_wildcard=True`로 표현한다.
- import의 대상이 type, member 또는 external dependency인지 해석하지 않는다.
- dependency edge를 만들지 않는다.
- malformed import는 해당 import를 제외하고 file을 `Partial`로 표시한다.

---

## 여러 선언과 Nested type 정책

- top-level type은 qualified name과 declaration line 기준으로 정렬한다.
- file 안 선언 순서에 관계없이 동일 입력은 같은 tuple 순서를 반환한다.
- type body의 opening brace부터 matching closing brace까지의 선언 keyword는 nested이므로 무시한다.
- enum constant body, anonymous body, method body와 annotation argument의 brace도 top-level type 근거가 아니다.
- closing brace가 opening brace보다 먼저 나타나거나 file 끝에서 brace가 닫히지 않으면 file은 `Partial`이고 warning을 반환한다.
- 불균형 이전에 확정된 top-level type은 partial result로 유지한다.

---

## Public type과 Filename 불일치

- 명시적 `public` modifier가 있는 top-level type의 기대 filename은 `<TypeName>.java`이다.
- 실제 filename이 다르면 warning을 반환하지만 type fact는 유지한다.
- 이는 source fact 손실이 아니므로 다른 parse 문제가 없다면 file status는 `Analyzed`이다.
- package-private type과 filename 불일치는 warning이 아니다.
- 여러 public top-level type이 있으면 각 불일치를 declaration 순서로 warning 처리한다.
- Analyzer는 compile error를 발생시키거나 filename/type을 수정하지 않는다.

---

## Malformed declaration 정책

다음 경우 지원 type keyword가 top-level에 있지만 유효한 선언 이름을 확정하지 못한 것으로 본다.

- 이름이 없음
- 이름 위치가 reserved keyword임
- annotation type에 이름이 없음

file을 `Partial`로 표시하고 malformed declaration warning을 반환한다. 같은 file에서 이미 또는 이후에 확인되는 valid top-level type은 유지한다.

전체 Java grammar validation은 수행하지 않는다. 이름 이후 header나 body가 Java compiler 기준으로 유효한지는 이번 Phase에서 판단하지 않는다.

---

## Unreadable와 Invalid UTF-8 정책

- 각 source file은 UTF-8 with optional BOM으로 독립적으로 읽는다.
- `OSError` 또는 Unicode decoding 실패이면 file status는 `Skipped`이다.
- imports와 top-level types는 빈 tuple이고 warning을 반환한다.
- package mapping이 있으면 skipped file에도 package provenance를 보존한다.
- 한 file 실패는 다른 file 분석을 중단하지 않는다.

---

## PackageAnalysis 불일치 정책

`PackageAnalysis`가 package name의 authoritative source이다. Phase 2.10은 source의 package declaration을 다시 parsing하거나 비교하지 않는다.

- `JavaSourceInfo.source_files`의 file이 package 결과에 없으면 `Skipped`와 warning을 반환한다.
- 같은 file이 서로 다른 package group에 있으면 `Skipped`와 conflict warning을 반환한다.
- 같은 file이 같은 package group에 반복되면 하나로 취급한다.
- package 결과에만 있고 `JavaSourceInfo.source_files`에 없는 file은 분석하지 않고 aggregate warning을 반환한다.
- named/default package와 source path 불일치는 Phase 2.8 warning 책임이므로 반복하지 않는다.
- `PackageAnalysis.warnings`는 이번 결과에 복사하지 않는다.

이 정책은 다른 분석 snapshot이 잘못 조합된 경우에도 source discovery나 package parsing을 재수행하지 않고 partial result를 제공한다.

---

## File status와 Warning 정책

### `Analyzed`

- file을 읽고 지원 lexical 범위를 끝까지 처리함
- valid top-level type이 없어도 가능
- public type/filename 불일치 warning이 있어도 fact 손실이 없으면 `Analyzed`

### `Partial`

- file을 읽었고 일부 fact를 반환했지만 malformed declaration/import/annotation 또는 unbalanced brace로 일부 결과가 불완전할 수 있음

### `Skipped`

- file read/decode 실패
- package mapping 누락 또는 충돌로 package provenance를 확정할 수 없음

각 `JavaFileFacts.warnings`는 해당 file warning만 가진다. `JavaSourceFacts.warnings`는 file 정렬 순서의 warning을 합산한 뒤 package-only extra file warning을 정렬해 추가한다. warning 문자열을 deduplicate하거나 다른 component warning과 합치지 않는다.

---

## 결정론적 정렬과 중복 제거

- 입력 source file은 `Path.as_posix()` 오름차순으로 중복 제거 후 처리한다.
- `JavaFileFacts`는 source file 순이다.
- import는 declaration line, name, static, wildcard 순이다.
- annotation은 declaration line과 name 순이다.
- top-level type은 qualified name, declaration line, kind 순이다.
- modifier는 source declaration 순서이다.
- warning은 file 처리 순서와 file 내 source 위치 순서이다.
- filesystem iteration, locale, 현재 시간과 random 값에 의존하지 않는다.

---

## 기존 Analyzer와 CLI 영향

- 기존 `analyze_project()`는 Phase 2.10 Analyzer를 호출하지 않는다.
- `ProjectAnalysis`에 `JavaSourceFacts` field를 추가하지 않는다.
- 기존 Analyzer Service warning에 Source Facts warning을 합산하지 않는다.
- 새 모델과 함수만 `onecall_ai.analyzer` package root에서 public export한다.
- 기존 CLI field, warning count, success/error output과 exit code를 변경하지 않는다.

Semantic Analysis Service 연결은 Phase 2.16 책임이다.

---

## 테스트 전략

### Type declaration

- class, interface, enum, record, annotation type
- 여러 top-level type
- nested type 제외
- package/default package와 qualified name
- declaration line
- supported modifier와 source order

### Lexical false positive

- line/block comment 안 type keyword
- string, character literal과 text block 안 type keyword/brace
- annotation argument 안 class literal과 brace
- annotation type과 type annotation 구분

### Partial와 warning

- malformed class/annotation type declaration
- unbalanced opening/closing brace
- public type과 filename 불일치
- malformed import/annotation argument
- unreadable file
- invalid UTF-8 file
- 한 file 실패 후 다른 file 분석 지속

### Input contract와 ordering

- package mapping 누락
- conflicting package mapping
- package-only extra file
- source file 중복 제거
- file/import/type/warning deterministic ordering
- Scanner/Package Analyzer/Validator 재호출 없음

### Model, public API와 regression

- result model immutability
- package root public export
- `ProjectAnalysis` field와 Analyzer Service 호출 순서 불변
- CLI 출력과 warning count 불변
- Phase 2.1~2.9 전체 테스트 유지

pytest와 `tmp_path`를 사용하며 unreadable file은 mocking으로 안정화한다.

---

## Phase 2.11과의 연결

Phase 2.11 Spring Semantic Role Classifier는 `JavaSourceFacts`의 top-level type, declared modifier, annotation, import와 package provenance를 소비한다. source file을 다시 parsing하거나 package/Framework를 재판정하지 않는다.

Phase 2.10은 role enum, annotation 의미, evidence strength 또는 classifier placeholder를 만들지 않는다. Phase 2.11 전용 문서가 exact role evidence와 import/annotation resolution 정책을 확정한다.

---

## Definition of Done

- [x] Phase 2.10 문서가 구현과 일치한다.
- [x] immutable Source Facts 결과 모델과 public API가 존재한다.
- [x] 지원 top-level type과 annotation type이 추출된다.
- [x] package, qualified name, source path, line과 최소 modifier가 보존된다.
- [x] import와 top-level annotation이 의미 판정 없이 보존된다.
- [x] comment/literal/text block과 nested type false positive를 방지한다.
- [x] multiple type, malformed, unreadable, invalid UTF-8과 package mismatch 정책이 적용된다.
- [x] file status, partial result, warning과 deterministic ordering이 적용된다.
- [x] 외부 AST dependency가 추가되지 않는다.
- [x] 역할, endpoint, dependency graph, member, inheritance와 Semantic Service가 구현되지 않는다.
- [x] 기존 `ProjectAnalysis`, Analyzer Service와 CLI public behavior가 유지된다.
- [x] 요구된 단위 및 회귀 테스트가 존재한다.
- [x] `ruff check .`, `pytest`, CLI 수동 검증, `git diff --check`가 통과한다.
- [x] commit과 push가 수행되지 않는다.
