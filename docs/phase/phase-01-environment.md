# Phase 01 - Development Environment Standardization

> Last Updated : 2026-07-10

---

# 목적

OneCall AI Platform 개발을 위한 표준 개발환경을 구축한다.

본 프로젝트는 **100% Local AI Platform**을 목표로 하며,
Ollama 기반으로 외부 유료 API(OpenAI, Claude 등)에 의존하지 않는 개발환경을 구성한다.

이번 Phase에서는 AI 기능 구현보다 **재현 가능한 개발환경 구축**을 목표로 한다.

---

# 목표

- 누구나 동일한 개발환경을 구축할 수 있어야 한다.
- 프로젝트별 독립적인 Python 환경을 사용한다.
- Java, Node, Ollama 등의 버전을 표준화한다.
- 향후 RAG, Memory Bank, AI Agent 개발의 기반을 마련한다.

---

# 완료된 작업

## 1. 시스템 환경 확인

운영체제

- macOS 26.5.1

CPU

- Apple Silicon (M1)

Shell

- zsh

---

## 2. Homebrew 확인

설치 경로

```text
/opt/homebrew
```

상태

- 정상 동작 확인

---

## 3. Java 환경 구성

버전

```text
OpenJDK 17.0.14
```

JAVA_HOME 설정

```bash
export JAVA_HOME=$(/usr/libexec/java_home -v 17)
```

확인

```bash
java -version
javac -version
```

---

## 4. PATH 정리

중복되던 PATH를 정리하였다.

기존 문제

- OpenJDK 경로 중복
- Android SDK 중복
- Bun 경로 중복
- local/bin 중복

조치

- JAVA_HOME 기반으로 변경
- Android SDK 정리
- Bun 설정 정리
- npm-global 정리

---

## 5. Python 환경

시스템 Python

```text
Python 3.14.6
```

프로젝트 Python

```text
Python 3.11
```

가상환경

```text
.venv
```

생성

```bash
python3.11 -m venv .venv
```

활성화

```bash
source .venv/bin/activate
```

비활성화

```bash
deactivate
```

---

## 6. Node 환경

현재

```text
Node v22.13.0
```

현재 위치

```text
/usr/local/bin/node
```

향후

- fnm으로 버전 관리 예정

---

## 7. Ollama

설치 완료

버전

```text
0.31.2
```

설치 모델

| 모델 | 용도 |
|------|------|
| qwen3.5 | 일반 질의 |
| qwen2.5-coder:7b | 코드 생성 |
| nomic-embed-text | Embedding |
| llama3.1 | 테스트 |

API

```text
http://localhost:11434
```

---

## 8. Docker

현재

미설치

향후 Phase에서 설치 예정

---

# 프로젝트 구조

현재

```text
onecall-ai/
```

생성 완료

Python Virtual Environment

```text
onecall-ai/
└── .venv
```

---

# 현재 개발환경

| 항목 | 상태 |
|------|------|
| macOS | ✅ |
| Homebrew | ✅ |
| Git | ✅ |
| Java17 | ✅ |
| JAVA_HOME | ✅ |
| Python 3.11 | ✅ |
| Python Virtual Environment | ✅ |
| Node | ✅ |
| Ollama | ✅ |
| AI Model | ✅ |
| Docker | ⏳ |

---

# 결정 사항 (Decision)

## Python

시스템 Python은 변경하지 않는다.

프로젝트마다

```text
.venv
```

를 생성하여 사용한다.

---

## Java

Java 17을 표준으로 사용한다.

JAVA_HOME을 통해 관리한다.

---

## Node

Node는 fnm으로 관리할 예정이다.

현재 Node는 유지한다.

---

## Ollama

모든 AI 모델은 Local에서 실행한다.

외부 API(OpenAI, Claude)는 사용하지 않는다.

---

# Phase 01 완료 기준

- [x] Homebrew 확인
- [x] Java 17 확인
- [x] JAVA_HOME 설정
- [x] Python 3.11 설치
- [x] Python Virtual Environment 생성
- [x] Ollama 설치 확인
- [x] AI 모델 설치
- [x] PATH 정리
- [ ] fnm 설치
- [ ] Docker 설치
- [ ] bootstrap.sh 작성
- [ ] verify-environment.sh 작성

---

# 다음 Phase 작업

다음 작업은 Phase 01의 마무리 작업이다.

예정

1. fnm 설치
2. Docker 설치
3. bootstrap.sh 작성
4. verify-environment.sh 작성
5. README 작성
6. Git 초기화
7. 첫 번째 Commit

---

# 회고

현재 OneCall AI Platform 개발을 위한 기본 개발환경은 대부분 구축되었다.

이후부터는 실제 플랫폼 개발을 위한 프로젝트 구조를 만들고,
프로젝트 분석기(Project Analyzer)를 구현할 준비가 완료된 상태이다.

이번 Phase에서는 AI 기능보다 "재현 가능한 개발환경" 구축에 집중하였다.
