# Phase 2.5 — Java Version Detector

## 목적

Phase 2.1 Project Validator가 반환한 `ValidatedProject`와 Phase 2.2 Build Tool Detector가 반환한 `BuildInfo`를 이용해 프로젝트 빌드 설정에 선언된 Java 버전을 결정론적으로 탐지한다.

이번 단계는 루트 Gradle/Maven 빌드 파일의 대표적인 리터럴 선언만 지원하는 MVP이다. 탐지 결과는 이후 Analyzer Service가 조합할 수 있는 독립적인 불변 모델로 반환한다.

---

## 책임

- `BuildInfo.tool`에 따라 Gradle 또는 Maven 탐지 경로 선택
- `ValidatedProject.build_files`에 포함된 선택된 Build Tool의 루트 빌드 파일만 읽기
- 지원하는 Java 버전 선언 수집과 우선순위 적용
- Java 버전을 정규화된 문자열로 반환
- 선택된 탐지 근거 반환
- 충돌 또는 관련 파일 파싱 실패 경고 반환
- `analyze` CLI에 Java Version과 Java Version 경고 반영

---

## 비책임

- 프로젝트 경로 검증 또는 빌드 파일 탐색
- Build Tool 또는 Framework 재탐지
- Project Name 파싱
- Java 소스 파일 탐색
- `java -version` 또는 로컬 JDK 탐지
- Gradle/Maven 명령 실행
- 범용 Gradle DSL 또는 Maven 모델 파서 구현
- 변수, property reference, version catalog, convention plugin 해석
- 멀티모듈 프로젝트의 하위 모듈 탐색
- Analyzer Service, Source Scanner, QueryDSL 탐지 구현
- Memory Bank, RAG, Ollama 또는 외부 API 연동

---

## 입력과 출력

공개 API는 다음 형태이다.

```python
detect_java_version(
    project: ValidatedProject,
    build: BuildInfo,
) -> JavaVersionInfo
```

입력:

- `ValidatedProject.path`: Validator가 정규화한 프로젝트 루트
- `ValidatedProject.build_files`: Validator가 확인한 루트 빌드 파일명
- `BuildInfo.tool`: 앞 단계에서 선택한 Build Tool

출력:

```python
class JavaVersionSource(StrEnum):
    ...


@dataclass(frozen=True)
class JavaVersionInfo:
    version: str | None
    source: JavaVersionSource | None
    warnings: tuple[str, ...] = ()
```

탐지 실패는 `version=None`, `source=None`으로 표현하며 CLI에서 `Unknown`으로 출력한다. 경로와 빌드 파일은 기존 입력 모델과 중복 저장하지 않는다.

---

## Gradle 탐지 정책

`BuildTool.GRADLE`이면 `ValidatedProject.build_files`에 포함된 파일만 다음 고정 순서로 검사한다.

1. `build.gradle`
2. `build.gradle.kts`

지원 선언:

```text
java {
    toolchain {
        languageVersion = JavaLanguageVersion.of(17)
    }
}
java {
    toolchain {
        languageVersion.set(JavaLanguageVersion.of(17))
    }
}
sourceCompatibility = '17'
targetCompatibility = '17'
sourceCompatibility = JavaVersion.VERSION_17
targetCompatibility = JavaVersion.VERSION_17
```

할당문은 줄 시작의 선택적 공백 뒤에 나타나는 직접 선언만 인식한다. `java { ... }` 블록 안팎은 구분하지 않지만 주석을 제거한 뒤 검사한다. 문자열 안의 설명이나 이름이 유사한 다른 식별자는 근거로 사용하지 않는다.

Gradle은 정규식과 단순 텍스트 분석만 사용한다. 변수 참조, 계산식, convention plugin, 외부 script와 전체 DSL 의미 평가는 지원하지 않는다.

### Gradle 우선순위

1. toolchain `languageVersion`
2. `sourceCompatibility`
3. `targetCompatibility`

같은 우선순위 후보가 여러 개면 고정 파일 순서와 파일 내 등장 순서에서 첫 번째 값을 선택한다.

---

## Maven 탐지 정책

`BuildTool.MAVEN`이고 `pom.xml`이 `ValidatedProject.build_files`에 포함되어 있으면 Python 표준 `xml.etree.ElementTree`로 XML을 파싱한다. 기본 namespace 유무와 관계없이 최상위 `<project>` 구조를 기준으로 검사한다.

지원 선언:

- 최상위 `<properties>`의 `<maven.compiler.release>`
- 최상위 `<properties>`의 `<java.version>`
- 최상위 `<properties>`의 `<maven.compiler.source>`
- 최상위 `<properties>`의 `<maven.compiler.target>`
- 최상위 `<build>/<plugins>`의 `maven-compiler-plugin` 직접 `<configuration>` 아래 `<release>`, `<source>`, `<target>`

다른 plugin의 configuration, `pluginManagement`, profile, parent POM, 하위 module은 검사하지 않는다. property reference와 표현식은 리터럴 버전이 아니므로 탐지하지 않는다.

### Maven 우선순위

1. `maven.compiler.release`
2. `java.version`
3. `maven.compiler.source`
4. `maven.compiler.target`
5. `maven-compiler-plugin` configuration `release`
6. `maven-compiler-plugin` configuration `source`
7. `maven-compiler-plugin` configuration `target`

같은 우선순위 후보가 여러 개면 XML 문서 순서에서 첫 번째 값을 선택한다.

---

## 버전 정규화 정책

- 정수 리터럴은 선행 0을 제거한 문자열로 반환한다. 예: `017` → `17`.
- 구형 Java 표기 `1.N`은 `N`으로 반환한다. 예: `1.8` → `8`.
- Gradle enum의 `VERSION_N`과 `VERSION_1_N`도 각각 `N`으로 정규화한다.
- 공백을 제거한 뒤 위 형태에 정확히 일치하는 양의 정수 버전만 지원한다.
- `17.0.1`, `${java.version}`, 변수명, 범위, vendor 이름은 지원하지 않는다.

---

## 충돌 처리

지원 위치에서 둘 이상의 서로 다른 정규화 버전이 발견되면 우선순위에 따라 하나를 선택하고 탐지는 성공으로 반환한다. 선택된 `version`과 `source`는 유지하며, 다른 값이 존재했음을 하나의 결정론적 warning으로 알린다.

충돌 해결을 위해 빌드 의미를 추론하거나 source/target을 합성하지 않는다. 같은 버전이 여러 위치에 반복된 경우에는 충돌 warning을 만들지 않는다.

---

## Warning 정책

다음 경우 warning을 반환한다.

- 서로 다른 지원 Java 버전 선언이 발견됨
- 선택된 Build Tool의 관련 빌드 파일을 읽거나 디코딩할 수 없음
- Maven `pom.xml`이 malformed XML이거나 최상위 요소가 `<project>`가 아님

선언이 없거나 지원하지 않는 동적 표현식만 있는 경우는 정상적인 미탐지로 보고 warning 없이 `Unknown`을 반환한다. 기존 `BuildInfo.warnings`는 수정하지 않으며 CLI에서 두 결과의 warning을 순서대로 합쳐 표시한다.

---

## CLI 반영

기존 출력에서 Framework 다음에 Java Version을 추가한다.

```text
Project Path : /absolute/path/to/project
Build Files  : build.gradle
Build Tool   : Gradle
Project Name : sample-project
Framework    : Spring Boot
Java Version : 17
Warnings     : 0
```

미탐지 시 다음과 같이 출력한다.

```text
Java Version : Unknown
```

경고 개수와 상세 목록은 `BuildInfo.warnings` 뒤에 `JavaVersionInfo.warnings`를 합친 결과를 사용한다.

---

## 테스트 전략

pytest의 `tmp_path`로 독립적인 루트 프로젝트를 구성한다.

### Gradle

- 문자열 `sourceCompatibility`
- `JavaVersion.VERSION_17`
- Kotlin DSL 선언
- toolchain `languageVersion` 할당 및 Kotlin `set` 형식
- toolchain/source/target 우선순위
- source/target 충돌 선택과 warning
- 선언 없음의 `Unknown`
- line/block comment와 유사 식별자 오탐 방지

### Maven

- `java.version`
- `maven.compiler.release`
- `maven.compiler.source`와 `maven.compiler.target`
- `maven-compiler-plugin` configuration
- namespace가 있는 POM
- 우선순위와 충돌 warning
- 선언 없음의 `Unknown`
- malformed XML의 `Unknown`과 warning
- 다른 plugin 및 `pluginManagement` 무시

### 공통 및 CLI

- Gradle 선택 시 Maven 파일을 사용하지 않음
- Maven 선택 시 Gradle 파일을 사용하지 않음
- `BuildInfo.tool`과 `ValidatedProject.build_files`로 검사 경로를 제한
- Validator를 다시 호출하거나 파일시스템 전체를 탐색하지 않음
- `JavaVersionInfo` 불변성
- CLI의 탐지 버전과 `Unknown` 출력
- CLI의 기존 Build/Framework 결과와 warning 출력 유지
- 기존 Phase 2.1~2.4 테스트 유지

---

## 다음 Phase Analyzer Service와의 연결

Phase 2.6 Analyzer Service는 Validator, Build Tool Detector, Build Metadata Parser, Framework Detector, Java Version Detector를 정해진 순서로 조합하고 최종 Project Analysis 모델을 반환한다.

Phase 2.5에서는 이 orchestration service나 최종 통합 모델을 미리 구현하지 않는다. 현재 CLI는 기존 방식대로 각 단계를 순서대로 호출하는 얇은 어댑터로 유지한다.

---

## Definition of Done

- [x] 본 Phase 문서가 구현 정책과 일치한다.
- [x] frozen `JavaVersionInfo`와 탐지 근거 enum이 존재한다.
- [x] `detect_java_version()` 공개 API가 존재한다.
- [x] 지원 Gradle/Maven 선언과 우선순위가 적용된다.
- [x] 버전 정규화와 충돌 warning이 적용된다.
- [x] 미탐지가 `Unknown`으로 CLI에 출력된다.
- [x] Detector가 검증, Build Tool 재탐지, 소스 탐색을 수행하지 않는다.
- [x] 요구된 단위 및 CLI 테스트가 존재한다.
- [x] `ruff check .`과 `pytest`가 통과한다.
- [x] 실제 임시 Gradle/Maven 프로젝트 CLI 검증이 통과한다.
- [x] Phase 2.6 기능이 구현되지 않는다.
