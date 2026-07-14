# Phase 2.11 — Spring Semantic Role Classifier

## 목적

Phase 2.10의 `JavaSourceFacts`를 입력으로 받아 Java top-level type의 Spring/JPA 역할 후보와 그 판단 근거를 결정론적으로 분류한다.

이번 Phase는 하나의 primary role이나 확률을 단정하지 않는다. 명시 annotation, 제한적인 type 구조, package와 type-name convention을 독립 evidence로 보존해 이후 Endpoint Analyzer와 Repository Analyzer가 같은 source를 다시 읽지 않고 재사용할 수 있게 한다.

---

## 선행 조건

- `JavaSourceFacts`는 Scanner와 Package Analyzer가 선택한 Java main source만 포함한다.
- 각 `JavaFileFacts`는 import, file status와 top-level type fact를 제공한다.
- 각 `JavaTopLevelTypeInfo`는 stable `qualified_name`, package, type kind, modifier, annotation, source path와 declaration line을 제공한다.
- Phase 2.10 warning과 file status가 source parsing coverage의 authoritative 결과이다.

---

## 책임

- `JavaSourceFacts`에 포함된 top-level type만 분류
- 지원 Spring/JPA annotation을 exact import 또는 fully qualified name으로 해석
- 역할별 explicit, structural, convention evidence 생성
- Controller, Service, Repository, Entity, DTO, Configuration, Exception, Component 역할 후보 생성
- 여러 역할 후보와 각 provenance 보존
- evidence가 없는 type을 `Unknown`으로 표현
- annotation resolution ambiguity, 명시 역할 충돌과 source coverage 부족 warning 반환
- stable type identity, source path와 declaration line 보존
- immutable model과 deterministic ordering 제공

---

## 비책임

- Java source file 읽기 또는 재파싱
- source root, source file 또는 package 재탐색
- Build Tool, Framework 또는 Java Version 재판정
- Java compiler 수준의 import, classpath 또는 symbol resolution
- custom meta-annotation과 composed annotation 의미 해석
- annotation argument 분석
- method, field, constructor 또는 nested type 분석
- constructor injection, API endpoint 또는 Repository method 분석
- QueryDSL, inheritance, dependency graph 또는 call graph 분석
- 역할별 primary role 강제 또는 숫자 confidence 계산
- 기존 `ProjectAnalysis`, Analyzer Service 또는 CLI 변경
- `SemanticAnalysis` Service 구현
- 외부 AST dependency 추가

---

## 입력과 Public API

```python
classify_spring_roles(source_facts: JavaSourceFacts) -> RoleAnalysis
```

Classifier는 `JavaSourceFacts`만 입력받는다. `PackageAnalysis`, `FrameworkInfo`, project path 또는 source file을 별도로 받지 않는다.

- package와 type identity는 top-level type fact를 그대로 신뢰한다.
- import는 해당 type이 속한 `JavaFileFacts.imports`만 사용한다.
- Framework가 Spring Boot인지 다시 확인하지 않는다.
- file을 열거나 Scanner, Package Analyzer, Source Facts Analyzer를 호출하지 않는다.

---

## 결과 모델

```python
class SemanticRole(StrEnum):
    CONTROLLER = "Controller"
    SERVICE = "Service"
    REPOSITORY = "Repository"
    ENTITY = "Entity"
    DTO = "DTO"
    CONFIGURATION = "Configuration"
    EXCEPTION = "Exception"
    COMPONENT = "Component"
    UNKNOWN = "Unknown"


class EvidenceStrength(StrEnum):
    EXPLICIT = "Explicit"
    STRUCTURAL = "Structural"
    CONVENTION = "Convention"


class RoleEvidenceKind(StrEnum):
    QUALIFIED_ANNOTATION = "Qualified annotation"
    IMPORTED_ANNOTATION = "Imported annotation"
    TYPE_KIND = "Type kind"
    PACKAGE_NAME = "Package convention"
    TYPE_NAME = "Type name convention"


@dataclass(frozen=True)
class RoleEvidence:
    role: SemanticRole
    kind: RoleEvidenceKind
    value: str
    strength: EvidenceStrength
    source_file: Path
    declaration_line: int


@dataclass(frozen=True)
class TypeRoleInfo:
    type_id: str
    source_file: Path
    declaration_line: int
    roles: tuple[SemanticRole, ...]
    evidence: tuple[RoleEvidence, ...]


@dataclass(frozen=True)
class RoleAnalysis:
    types: tuple[TypeRoleInfo, ...]
    warnings: tuple[str, ...] = ()
```

### 모델 정책

- `type_id`는 Phase 2.10의 `qualified_name`을 그대로 사용한다. named package는 fully qualified name이고 default package는 simple name이다.
- `source_file`과 `declaration_line`은 type 결과와 개별 evidence에 provenance로 보존한다.
- `roles`는 모든 확인된 후보를 보존하며 primary role field를 두지 않는다.
- `Unknown`은 evidence가 전혀 없는 type에만 단독으로 사용하고 다른 역할과 함께 반환하지 않는다.
- `Unknown`에는 조작된 evidence를 만들지 않는다.
- annotation resolution 방식은 evidence kind로 구분한다. 별도 confidence percentage는 만들지 않는다.
- 미래 endpoint, repository 또는 dependency field를 placeholder로 추가하지 않는다.

---

## 지원 Annotation 정책

MVP에서 지원하는 canonical annotation과 역할은 다음과 같다.

| Annotation | Role |
|---|---|
| `org.springframework.web.bind.annotation.RestController` | Controller |
| `org.springframework.stereotype.Controller` | Controller |
| `org.springframework.stereotype.Service` | Service |
| `org.springframework.stereotype.Repository` | Repository |
| `jakarta.persistence.Entity` | Entity |
| `javax.persistence.Entity` | Entity |
| `jakarta.persistence.Table` | Entity |
| `javax.persistence.Table` | Entity |
| `org.springframework.context.annotation.Configuration` | Configuration |
| `org.springframework.stereotype.Component` | Component |

- `@Table` 단독도 persistence Entity 후보의 explicit evidence로 취급하지만 `@Entity`와 별개 evidence로 보존한다.
- `@Service`가 Spring meta-annotation상 component라는 이유로 `Component` 후보를 자동 추가하지 않는다. 역할 중복은 source에 실제 `@Component`도 있을 때만 보존한다.
- DTO와 Exception은 이번 MVP에서 지원 explicit annotation이 없다.
- `MappedSuperclass`, `Embeddable`, `ConfigurationProperties`, `ControllerAdvice`와 custom stereotype은 이번 범위에 추가하지 않는다.

---

## Simple Name과 Fully Qualified Name 해석

annotation resolution은 다음 순서로 수행한다.

1. annotation source spelling이 지원 canonical fully qualified name이면 `Qualified annotation` explicit evidence를 생성한다.
2. simple annotation name과 정확히 일치하는 non-static, non-wildcard import가 하나이고 그 import가 지원 canonical name이면 `Imported annotation` explicit evidence를 생성한다.
3. 정확한 import가 하나이지만 지원하지 않는 type이면 사용자 또는 다른 library annotation으로 보고 역할 evidence를 생성하지 않는다.
4. 같은 simple name의 정확한 import가 둘 이상이면 임의 선택하지 않고 warning을 반환한다.
5. exact import가 없는 simple name, static import와 wildcard import는 Spring annotation으로 단정하지 않는다.

따라서 source에 `@Service`만 있고 `org.springframework.stereotype.Service` exact import fact가 없으면 explicit Service evidence가 아니다. wildcard import가 있어도 classpath와 같은-package symbol을 확인할 수 없으므로 해석하지 않는다. 이는 false positive를 줄이고 같은 simple name의 사용자 annotation을 Spring/JPA annotation으로 단정하지 않기 위한 정책이다.

해석되지 않은 모든 annotation을 warning으로 만들지는 않는다. 지원 annotation과 같은 simple name이지만 exact resolution이 불가능해 역할 결과가 불완전할 수 있을 때만 type별 warning을 반환한다.

---

## Convention 정책

Convention evidence는 explicit annotation보다 약한 후보이며 annotation이 없어도 독립적으로 역할 후보를 만든다.

### Package segment

package를 `.` segment로 나누고 ASCII lowercase exact match만 사용한다.

| Segment | Role |
|---|---|
| `controller`, `controllers` | Controller |
| `service`, `services` | Service |
| `repository`, `repositories` | Repository |
| `entity`, `entities` | Entity |
| `dto`, `dtos` | DTO |
| `config`, `configuration` | Configuration |
| `exception`, `exceptions` | Exception |
| `component`, `components` | Component |

default package에는 package convention evidence가 없다. `api`, `web`, `domain`, `model`, `usecase`처럼 의미가 넓은 segment는 MVP에서 역할을 단정하지 않는다.

### Type name suffix

type name의 case-sensitive suffix를 사용한다.

| Suffix | Role |
|---|---|
| `Controller` | Controller |
| `Service` | Service |
| `Repository` | Repository |
| `Entity` | Entity |
| `Dto`, `DTO`, `Request`, `Response` | DTO |
| `Configuration`, `Config` | Configuration |
| `Exception` | Exception |
| `Component` | Component |

suffix는 type 전체가 suffix와 같아도 일치한다. 더 넓은 contains/prefix pattern이나 plural guessing은 사용하지 않는다.

---

## Structural Evidence 정책

Phase 2.10에는 inheritance와 member shape가 없으므로 type kind만 제한적으로 사용한다.

- Repository 후보가 explicit 또는 convention으로 이미 존재하고 type kind가 `Interface`이면 Repository structural evidence를 추가한다.
- DTO 후보가 convention으로 이미 존재하고 type kind가 `Record`이면 DTO structural evidence를 추가한다.
- type kind만으로 새로운 역할 후보를 만들지 않는다.
- class, enum, annotation type 또는 modifier만으로 Controller, Service, Entity, Configuration, Exception, Component를 추론하지 않는다.
- Exception inheritance를 확인할 수 없으므로 `Exception` suffix/package convention만 반환한다.

이 정책은 구조 fact를 보존하면서 record 전체를 DTO, interface 전체를 Repository로 과분류하지 않는다.

---

## Evidence 우선순위와 정렬

우선순위는 선택이나 제거가 아니라 결과 정렬과 해석 강도를 의미한다.

```text
exact explicit annotation
→ limited structural evidence
→ package convention
→ type-name convention
```

- explicit 안에서는 fully qualified spelling과 exact imported annotation을 같은 `Explicit` strength로 취급하고 kind 고정 순서로 정렬한다.
- role은 `Controller → Service → Repository → Entity → DTO → Configuration → Exception → Component → Unknown` 고정 순서이다.
- evidence는 strength/kind 우선순위, role 순서, source line, value 순으로 정렬한다.
- type 결과는 `type_id`, source path POSIX 문자열, declaration line 순으로 정렬한다.
- 동일한 immutable evidence는 중복 제거한다.

---

## 복수 역할과 충돌 정책

- explicit, structural, package와 type-name evidence가 서로 다른 역할을 가리켜도 후보를 모두 반환한다.
- explicit 역할이 convention보다 강하더라도 convention evidence를 삭제하지 않는다.
- primary role이나 winner를 선택하지 않는다.
- `Component`는 넓은 stereotype이므로 다른 explicit 역할과 함께 있어도 그 자체로 충돌 warning을 만들지 않는다.
- `Component`를 제외한 서로 다른 explicit 역할이 한 type에 둘 이상이면 후보를 모두 유지하고 explicit role conflict warning을 반환한다.
- convention끼리 또는 explicit과 convention 사이의 다중 역할은 약한 분류 근거를 투명하게 보여주는 정상 결과이므로 warning이 아니다.
- 같은 `type_id`가 여러 declaration에 존재하면 모든 provenance를 유지하고 duplicate identity warning을 반환한다.

---

## Warning과 Coverage 정책

Classifier warning은 다음 경우에만 생성한다.

- 지원 simple annotation 이름을 exact import/FQN으로 해석할 수 없음
- 같은 simple name의 exact import가 여러 개라 annotation을 결정할 수 없음
- `Component`를 제외한 서로 다른 explicit 역할이 한 type에 존재함
- duplicate stable `type_id`가 입력에 존재함
- 입력 `JavaSourceFacts`에 `Partial` 또는 `Skipped` file이 있어 role coverage가 불완전함

Phase 2.10의 warning 문자열을 복사하거나 재작성하지 않는다. source parsing 원인은 `JavaSourceFacts`, 그로 인한 role coverage 부족은 Classifier의 aggregate warning이 소유한다.

Coverage는 다음처럼 해석한다.

- 모든 입력 `top_level_types`에는 정확히 하나의 `TypeRoleInfo`를 반환한다.
- evidence가 없는 분석 완료 type도 `Unknown`으로 반환해 type-level coverage를 보존한다.
- `Partial` file에서 확보된 top-level type도 분류하되 aggregate coverage warning을 반환한다.
- `Skipped` file에는 분류할 type fact가 없으므로 결과를 합성하지 않고 aggregate coverage warning을 반환한다.
- file별 status와 count는 `JavaSourceFacts.files`에서 이미 결정론적으로 계산 가능하므로 Phase 2.11 결과에 중복 coverage model을 추가하지 않는다. Phase 2.16 전체 coverage가 이를 집계한다.
- 빈 `JavaSourceFacts`는 빈 type 결과이며 warning이 아니다.

Warning 순서는 type 처리 순서의 annotation resolution warning과 explicit conflict warning, duplicate identity warning, 마지막 aggregate coverage warning 순이다.

---

## 기존 Analyzer와 CLI 영향

- 기존 `analyze_project()`는 Role Classifier를 호출하지 않는다.
- `ProjectAnalysis`에 role field를 추가하지 않는다.
- Analyzer Service warning에 role warning을 합산하지 않는다.
- CLI 출력, warning count와 exit code를 변경하지 않는다.
- 새 model과 `classify_spring_roles()`만 `onecall_ai.analyzer` package root에서 public export한다.

전체 semantic orchestration은 Phase 2.16 책임이다.

---

## 테스트 전략

### Explicit annotation

- fully qualified `RestController`
- exact imported `Controller`, `Service`, `Repository`, `Entity`, `Table`, `Configuration`, `Component`
- Jakarta와 Javax persistence annotation
- 지원하지 않는 exact imported same-simple-name annotation false positive 방지
- exact import 없는 simple annotation과 wildcard import 미해석
- 같은 simple name exact import 충돌

### Convention과 structural evidence

- package segment별 role
- type suffix별 role
- default package
- Repository interface supporting evidence
- DTO record supporting evidence
- type kind 단독 과분류 방지
- annotation type/modifier만으로 역할을 추론하지 않음

### Multiple role, Unknown과 warning

- 한 type의 여러 role/evidence 보존
- explicit role conflict warning과 Component 예외
- evidence 없는 type의 Unknown
- partial/skipped file aggregate coverage warning
- duplicate type identity warning

### Contract, ordering과 regression

- source file을 읽지 않고 Scanner/Package/Source Facts Analyzer를 호출하지 않음
- type/role/evidence/warning deterministic ordering
- immutable model
- package root public export
- 기존 `ProjectAnalysis` field와 Analyzer Service 호출 순서 불변
- CLI output과 warning count 불변
- Phase 2.1~2.10 전체 테스트 유지

pytest fixture는 `JavaSourceFacts` immutable model을 직접 구성한다. classifier test는 실제 Java source file 생성이나 parsing에 의존하지 않는다.

---

## Phase 2.12와 이후 연결

Phase 2.12 API Endpoint Analyzer는 Controller 후보와 explicit annotation evidence를 재사용하되 Controller role 하나를 유일한 gate로 강제하지 않는다. Phase 2.13 Repository Analyzer도 Repository 후보와 provenance를 재사용하고 inheritance나 generic fact가 필요한 경우 별도 승인된 source fact 확장을 사용한다.

Phase 2.16 Semantic Analysis Service가 `JavaSourceFacts`와 `RoleAnalysis`를 같은 snapshot으로 조합하고 warning/coverage를 합산한다. Phase 3.1 Memory Bank mapper는 absolute `Path`를 project-relative POSIX path로 변환한다.

---

## Definition of Done

- [x] 전용 Phase 문서가 구현과 일치한다.
- [x] `JavaSourceFacts` 단일 입력의 독립 Classifier가 존재한다.
- [x] immutable 역할, evidence와 결과 모델이 존재한다.
- [x] 지원 Spring/JPA annotation의 exact resolution 정책이 적용된다.
- [x] same-simple-name false positive와 ambiguity를 임의 해석하지 않는다.
- [x] package, type-name과 제한적인 structural evidence가 적용된다.
- [x] 여러 역할과 evidence를 보존하고 primary/confidence를 만들지 않는다.
- [x] Unknown, conflict, warning, coverage와 deterministic ordering 정책이 적용된다.
- [x] source file 재읽기 또는 재파싱이 없다.
- [x] Endpoint, Repository/QueryDSL, dependency와 Semantic Service가 구현되지 않는다.
- [x] 기존 `ProjectAnalysis`, Analyzer Service와 CLI behavior가 유지된다.
- [x] 요구된 단위 및 회귀 테스트가 존재한다.
- [x] `ruff check .`, `pytest`, CLI 수동 검증, `git diff --check`가 통과한다.
- [x] commit과 push가 수행되지 않는다.
