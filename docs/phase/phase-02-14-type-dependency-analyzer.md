# Phase 2.14 — Type Dependency Analyzer

## 1. 목적

Phase 2.14는 `JavaSourceFacts`를 입력으로 받아 Java top-level type의
compilation-unit import와 direct `extends`/`implements` 선언에서 확인되는
type dependency fact를 결정론적으로 수집한다.

결과는 이후 Semantic Analysis Service와 Memory Bank가 내부 type 관계와
해석되지 않은 경계를 구분해 사용할 수 있는 독립적인 immutable
`TypeDependencyAnalysis`이다.

## 2. 선행 조건

- `JavaSourceFacts`가 Scanner와 Package Analyzer에서 확정된 source file,
  package, import, top-level type identity와 file status를 제공한다.
- `JavaTopLevelTypeInfo.qualified_name`을 project type의 stable ID로 사용한다.
- Source Facts에는 hierarchy가 없으므로 이 Phase가 represented source만
  제한적으로 재읽는다.
- 기존 `ProjectAnalysis`, Analyzer Service와 CLI는 Phase 2.1~2.8 계약을
  유지한다.

## 3. 책임

- 입력에 존재하는 top-level type로 project type index 구성
- compilation-unit import를 각 top-level type의 import dependency fact로 보존
- known top-level declaration header에서 direct `extends`와 `implements`
  target 및 line 추출
- reference를 `Project`, `External`, `Unresolved`로 구분
- exact import, fully qualified name과 same-package project type 해석
- wildcard, ambiguous import와 duplicate project identity를 임의 연결하지 않음
- dependency stable ID, source type ID, target spelling, project target ID와
  source provenance 반환
- duplicate dependency evidence 병합 및 deterministic ordering
- malformed/unreadable/partial coverage warning과 usable partial result 반환

## 4. 비책임

- Repository, QueryDSL 또는 Spring 의미 판정
- Controller, Service 등 역할 분류
- annotation dependency
- generic argument type dependency
- method signature, field, constructor 또는 method body reference
- method call graph, DI/runtime bean graph, control/data flow
- transitive dependency 또는 package dependency 집계
- external classpath/JAR/JDK symbol solving
- nested, local, anonymous type 분석
- source root 탐색, package 재파싱 또는 project path 검증
- 범용 Java parser/AST framework 또는 외부 dependency 도입
- Semantic Analysis Service, Memory Bank mapper 구현
- `ProjectAnalysis`, Analyzer Service 또는 CLI 변경

Phase 2.9 Architecture의 annotation/signature dependency는 확장 방향으로만
남긴다. 이번 사용자 승인 범위의 dependency kind는 `Import`, `Extends`,
`Implements` 세 가지뿐이다.

## 5. 입력과 출력

```text
JavaSourceFacts
    → analyze_type_dependencies()
    → TypeDependencyAnalysis
```

권장 public model:

```python
class TypeDependencyKind(StrEnum):
    IMPORT = "Import"
    EXTENDS = "Extends"
    IMPLEMENTS = "Implements"


class TypeReferenceResolution(StrEnum):
    PROJECT = "Project"
    EXTERNAL = "External"
    UNRESOLVED = "Unresolved"


@dataclass(frozen=True)
class TypeDependencyEvidence:
    source_file: Path
    declaration_line: int
    reference_name: str


@dataclass(frozen=True)
class TypeDependency:
    dependency_id: str
    source_type_id: str
    target_type_id: str | None
    target_name: str
    kind: TypeDependencyKind
    resolution: TypeReferenceResolution
    evidence: tuple[TypeDependencyEvidence, ...]


@dataclass(frozen=True)
class TypeDependencyAnalysis:
    dependencies: tuple[TypeDependency, ...]
    warnings: tuple[str, ...] = ()
```

`target_name`은 source 또는 exact import에서 확인한 target spelling을 항상
보존한다. `target_type_id`는 project 내부 type이 하나로 해석된 경우에만
stable project ID를 가진다. External/Unresolved fact는 `None`이다.

## 6. Source 재읽기 경계

Import dependency는 `JavaFileFacts.imports`를 그대로 사용한다. Hierarchy만
Source Facts에 없으므로 `SKIPPED`가 아닌 `JavaFileFacts`가 지정한 source
file을 재읽는다. 디렉터리 순회, 다른 Java file 발견 또는 package/type
identity 재판정은 하지 않는다.

Hierarchy extractor는 다음 최소 lexical 단계만 수행한다.

1. comment, string, character literal과 text block을 whitespace로 masking
2. Source Facts의 known top-level type 이름과 line을 declaration anchor로 사용
3. 해당 declaration header의 opening brace까지 token 분석
4. top-level generic/parenthesis depth 밖의 direct `extends`와 `implements`
   목록에서 outer target name과 line만 추출

Generic argument, type-use annotation의 의미, body와 nested declaration은
분석하지 않는다. Repository Analyzer의 private extractor나 결과에
의존하지 않으며 Repository 의미도 재판정하지 않는다.

## 7. Import dependency 정책

Import는 compilation-unit scope이므로 같은 file의 모든 known top-level
type에 적용 가능한 dependency fact로 연결한다. 이는 실제 identifier 사용을
증명하지 않고 “해당 type의 compilation unit에 선언된 import”라는 객관적
사실만 뜻한다.

- exact non-static import가 하나의 project type ID와 일치하면 `Project`
- exact non-static import가 project index에 없으면 `External`
- non-static wildcard import는 특정 target type을 정할 수 없어 `Unresolved`
- static wildcard import는 import owner spelling을 exact type처럼 해석
- exact static import는 project type ID와 일치하는 가장 긴 owner prefix가
  하나일 때만 `Project`; 아니면 member/type 경계를 추측하지 않고
  `Unresolved`
- 동일 import가 여러 line에 있으면 한 dependency fact에 evidence를 병합
- import target이 외부라는 이유만으로 warning을 만들지 않음

Import dependency는 사용 여부, nested imported type, static member 또는
annotation 의미를 해석하지 않는다.

## 8. Extends/Implements 정책

- direct outer supertype만 dependency target이다.
- `Base<Domain>`은 `Base` dependency만 만들고 `Domain`은 분석하지 않는다.
- interface의 복수 `extends`, class/record의 복수 `implements`를 각각 보존한다.
- source가 사용한 fully qualified target은 그대로 exact resolution한다.
- simple target은 exact non-static import를 먼저 확인하고, 없으면 같은
  package의 project type을 확인한다.
- external exact import/FQN은 `External`이다.
- simple name만 있고 exact import 또는 same-package project target이 없으면
  JDK implicit import나 classpath를 추측하지 않고 `Unresolved`이다.
- wildcard import가 있어도 simple target을 임의로 project type에 연결하지
  않는다.
- direct declaration만 반환하며 transitive closure와 cycle 분석은 하지 않는다.

## 9. Project type index와 충돌

Index는 모든 입력 `JavaTopLevelTypeInfo.qualified_name`과 provenance로 만든다.

- 한 FQN이 하나의 declaration이면 project target으로 해석 가능
- 동일 FQN이 여러 provenance에 존재하면 그 target은 ambiguous하며
  `Unresolved`
- duplicate stable type ID는 summary warning을 반환
- 다른 package의 같은 simple name은 exact import/FQN 없이 선택하지 않음
- source type ID가 중복돼도 dependency evidence는 source path/line을 보존

Java compile validity를 판정하거나 한 declaration을 임의로 우선하지 않는다.

## 10. Stable ID와 중복 처리

Stable dependency ID:

```text
<kind>:<source-type-id>-><resolution>:<target-identity>
```

Project target identity는 `target_type_id`, 그 외에는 `target_name`이다.
같은 source/kind/resolution/target 관계가 반복되면 하나의 dependency fact로
병합하고 모든 고유 evidence를 정렬해 보존한다. Kind가 다르면 별도 fact다.

## 11. Warning과 partial result

다음은 warning이다.

- hierarchy 재읽기 실패 또는 invalid UTF-8
- known top-level declaration/header를 찾지 못함
- unterminated block comment/text block처럼 hierarchy coverage를 손상하는 syntax
- duplicate stable project type ID
- partial/skipped/reread failure가 존재하는 coverage summary

Ambiguous/wildcard/simple unresolved reference는 구조화된 `Unresolved` fact로
이미 보존하므로 reference마다 warning을 반복하지 않는다. External import도
정상 경계이며 warning이 아니다. Upstream warning 문자열을 복사하지 않는다.

한 file의 hierarchy 추출 실패가 다른 file의 import/hierarchy fact를 폐기하지
않는다. 읽기 실패 file도 Source Facts에 import와 top-level type이 남아 있으면
그 import dependency는 반환할 수 있다.

## 12. 결정론 정책

- 입력 file: source path 순
- type index: type ID, source path, declaration line 순
- dependency: source type ID, target identity, kind, resolution 순
- evidence: source path, declaration line, reference spelling 순
- warning: sorted file/type traversal 순서에서 stable deduplicate
- public collection: tuple

Filesystem order, input tuple order, locale, current time, runtime JDK와 LLM에
의존하지 않는다.

## 13. CLI 및 기존 API 호환성

`analyze_type_dependencies()`는 독립 platform API로 export한다. 기존
`analyze_project()`, `ProjectAnalysis`, Analyzer Service 호출 순서와 CLI
출력에는 연결하지 않는다. Phase 2.16 Semantic Analysis Service가 승인되기
전까지 CLI는 이 결과를 알지 않는다.

## 14. Memory Bank 연결

Phase 3.1 mapper는 `Project` resolution dependency를 internal graph edge로
변환하고 External/Unresolved fact는 analysis-quality 또는 reference boundary로
보존할 수 있다. Mapper는 target FQN이나 source line을 새로 추측하지 않고
Analyzer evidence를 portable relative path로 변환한다.

## 15. 테스트 전략

- same-package, exact import와 FQN project dependency
- external exact import/FQN
- unresolved simple name와 wildcard import
- static exact/wildcard import owner 처리
- class `extends`/`implements`, interface multiple `extends`, record implements
- generic outer target만 수집
- 여러 top-level type에 compilation-unit import 연결
- comments, strings, character literal과 text block 오탐 방지
- duplicate import evidence 병합
- duplicate project type ID와 ambiguous target
- malformed header, invalid UTF-8, partial/skipped coverage
- empty source facts와 no-dependency 정상 결과
- input order와 결과 정렬 결정론
- frozen model
- 기존 전체 테스트와 CLI 회귀

## 16. Definition of Done

- Phase 문서와 구현/public model이 일치한다.
- `JavaSourceFacts` 외 다른 semantic result를 입력으로 요구하지 않는다.
- Import/Extends/Implements fact와 resolution/provenance가 immutable하게 반환된다.
- Repository, QueryDSL, role, member/call/DI 분석이 포함되지 않는다.
- 기존 `ProjectAnalysis`, Service와 CLI가 변경되지 않는다.
- 새 external dependency가 없다.
- `ruff check .`, 전체 `pytest`, CLI regression과 `git diff --check`가 통과한다.
