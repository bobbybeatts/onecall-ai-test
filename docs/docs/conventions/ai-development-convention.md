# OneCall AI Development Convention

> 이 문서는 프로젝트 철학의 초기 배경을 보존한다. Codex의 현재 운영 절차와 품질 기준은 프로젝트 루트 `AGENTS.md`, 시스템 구조와 roadmap은 `docs/architecture/`를 기준으로 한다. 아래 원칙의 반복 가능한 실행 규칙은 `AGENTS.md`에 통합되어 있다.

## 목적

OneCall AI Platform은

"AI를 사용하는 프로젝트"

가 아니라

"AI 개발 플랫폼"

을 만드는 프로젝트이다.

Cursor, Codex와 같은 수준의 개발 경험을 목표로 하지만

특정 AI Tool에 종속되지 않는 구조를 유지한다.

---

# 개발 철학

## 1. Local First

모든 기능은

가능하면

100%

로컬에서 실행한다.

우선순위

Ollama

↓

Local RAG

↓

Open Source

↓

External API

외부 API는 최후의 수단이다.

---

## 2. Small Increment

기능은

항상

작게

개발한다.

좋은 예

doctor

↓

init

↓

analyze

↓

memory

↓

rag

↓

generate

나쁜 예

모든 기능을 한 번에 개발

---

## 3. Always Runnable

언제든지

프로젝트는

실행 가능한 상태를 유지한다.

새로운 기능 추가 후

반드시

onecall-ai doctor

onecall-ai version

ruff check

pytest

를 통과해야 한다.

---

## 4. One Feature One Commit

기능 하나

=

커밋 하나

예시

feat: add doctor command

feat: add init command

feat: add spring analyzer

---

## 5. Document First

기능을 추가하면

반드시

docs

도 함께 수정한다.

코드와 문서는 함께 성장해야 한다.

---

## 6. Memory First

AI는

대화를 기억하는 것이 아니라

프로젝트를 이해해야 한다.

모든 분석 결과는

memory-bank

에 저장된다.

---

## 7. Convention over Configuration

새로운 기능은

기존 스타일을

자동으로

따라야 한다.

Spring Boot 프로젝트라면

Controller

↓

Service

↓

Repository

↓

Entity

↓

DTO

↓

QueryDSL

패턴을 분석하여

동일한 스타일을 유지한다.

---

## 8. Refactoring Rule

처음부터

큰 구조를 만들지 않는다.

중복이

명확해질 때

리팩터링한다.

YAGNI 원칙을 따른다.

---

## 9. Platform First

이 프로젝트의 목적은

CLI를 만드는 것이 아니다.

개발 플랫폼을 만드는 것이다.

CLI는

Platform의 진입점일 뿐이다.

---

## 10. AI Goal

최종 목표는

코드를 생성하는 AI가 아니다.

프로젝트를 이해하는 AI이다.

AI가

프로젝트를 읽고

↓

구조를 이해하고

↓

Convention을 학습하고

↓

Memory를 구축하고

↓

새로운 코드를

기존 스타일 그대로 생성할 수 있어야 한다.
