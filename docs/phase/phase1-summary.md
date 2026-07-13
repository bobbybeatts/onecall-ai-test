# Phase 1 - CLI Foundation

## 목표

OneCall AI Platform 개발을 위한 기본 개발환경과 CLI를 구축한다.

AI 기능을 개발하기 전에 프로젝트를 안정적으로 실행할 수 있는 환경을 만든다.

---

# 완료 내용

## Development Environment

- macOS 26
- Apple Silicon (M1)
- Homebrew
- Python 3.11
- Java 17
- Node.js 22
- npm
- Bun
- pipx
- Git
- Ollama

---

## Ollama

설치 완료

사용 모델

- qwen3.5
- qwen2.5-coder
- nomic-embed-text

---

## Project Workspace

프로젝트 위치를

Documents(iCloud)

에서

~/Developer

로 변경하였다.

최종 Workspace

~/Developer/OneCall/AI/onecall-ai

Documents는 iCloud 동기화로 인해 Python, Node, Git 성능 저하가 발생할 수 있으므로
개발 프로젝트는 Developer 디렉토리에서 관리한다.

---

## Project Structure

생성 완료

onecall-ai/

├── config
├── docs
├── memory-bank
├── prompts
├── rag
├── scripts
├── src
├── storage
├── templates
├── tests
├── workspace
├── README.md
├── LICENSE
├── pyproject.toml
└── .gitignore

---

## Python

Virtual Environment 구성 완료

Editable Install 적용

python -m pip install -e .

---

## CLI

구현 완료

onecall-ai version

현재 버전 출력

onecall-ai doctor

개발환경 검사

- Python
- Java
- Node
- npm
- Bun
- pipx
- Git
- Ollama
- Ollama API
- Ollama Models

onecall-ai init

프로젝트 구조 초기화 및 검사

- 필수 디렉터리가 없으면 생성
- 필수 파일은 존재 여부만 검사하며 자동 생성하지 않음
- 누락된 필수 파일이 있어도 현재는 non-zero exit code를 반환하지 않음

- docs
- memory-bank
- src
- README
- pyproject
- .gitignore

---

## Code Quality

Ruff 적용

pytest 적용

Editable Install 적용

---

# 현재 버전

0.1.0

---

# 다음 목표

Phase 2

onecall-ai analyze

Spring Boot 프로젝트 분석

- 프로젝트 경로 검증
- Spring Boot 탐지
- Gradle / Maven 탐지
- Java 버전 탐지
- Controller
- Service
- Repository
- Entity
- DTO
- QueryDSL 탐지
- CLI 결과 출력

이번 MVP에서는 다음 기능을 제외한다.

- Memory Bank 파일 생성
- RAG 인덱싱
- Ollama 또는 LLM 호출
- 코드 생성
- JSON 파일 저장
- Git 분석
- 멀티모듈 상세 분석
