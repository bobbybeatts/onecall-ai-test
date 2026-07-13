# OneCall AI Platform

> Local First AI Development Platform for OneCall

---

# Overview

OneCall AI Platform은 **100% 로컬(Local First)** 환경에서 동작하는 AI 개발 플랫폼입니다.

이 프로젝트의 목표는 단순한 Chat AI를 만드는 것이 아니라,

**프로젝트를 이해하고, 기존 코드 스타일을 유지하면서 개발을 지원하는 AI Agent Platform**을 구축하는 것입니다.

모든 AI 기능은 가능한 한 **Ollama 기반 로컬 모델**을 사용하며, OpenAI API, Claude API 등 외부 유료 API에는 의존하지 않는 것을 원칙으로 합니다.

---

# Goals

본 프로젝트의 최종 목표는 다음과 같습니다.

- 프로젝트 구조 자동 분석
- 프로젝트 Memory Bank 생성
- Coding Convention 자동 분석
- Spring Boot 패턴 분석
- QueryDSL 패턴 분석
- RAG 기반 문서 검색
- 프로젝트를 이해하는 AI Agent
- IntelliJ 연동
- Local AI Development Environment 구축

---

# Philosophy

OneCall AI Platform은 다음 원칙을 따릅니다.

- **Local First**
- **Open Source First**
- **Tool Independent**
- **Architecture First**
- **Project Understanding Before Code Generation**

AI는 단순한 코드 생성기가 아니라,

**프로젝트를 이해하는 개발 파트너**를 목표로 합니다.

---

# Technology Stack

## AI

- Ollama
- qwen3.5
- qwen2.5-coder
- nomic-embed-text

## Backend

- Python 3.11
- Java 17
- Spring Boot 3

## Frontend

- Next.js
- React
- TypeScript

## Database

- Oracle
- SQLite (Metadata)
- Vector DB (Phase 4)

---

# Project Structure

```text
onecall-ai
│
├── config/
├── docs/
├── memory-bank/
├── prompts/
├── rag/
├── scripts/
├── src/
│   └── onecall_ai/
├── storage/
├── templates/
├── tests/
└── workspace/
```

---

# Development Roadmap

## Phase 1

CLI Foundation

- Environment Standardization
- Python Environment
- Ollama
- Project Bootstrap
- CLI Commands (`version`, `doctor`, `init`)

---

## Phase 2

Project Analyzer

- Project Path Validation
- Spring Boot Detection
- Gradle / Maven Detection
- Java Version Detection
- Controller / Service / Repository / Entity / DTO Counting
- QueryDSL Detection
- CLI Result Output

Phase 2 MVP does not include:

- Memory Bank File Generation
- RAG Indexing
- Ollama or LLM Calls
- Code Generation
- JSON File Output
- Git Analysis
- Detailed Multi-module Analysis

---

## Phase 3

Memory Bank

- project-overview
- architecture
- coding-conventions
- api-patterns
- querydsl-patterns

---

## Phase 4

RAG

- Document Indexing
- Embedding
- Vector Search
- Knowledge Retrieval

---

## Phase 5

Project Style Learning

- Package Patterns
- Coding Conventions
- Spring Boot Patterns
- QueryDSL Patterns

---

## Phase 6

AI Agent

- Planning
- Search
- Refactoring
- Review

---

## Phase 7

Code Generation

- Convention-aware Code Generation
- Human Approval Before Changes

---

## Phase 8

MCP Server

- Analyzer Service Integration
- Tool-independent AI Integration

---

## Phase 9

IntelliJ Plugin

- IDE Integration
- Project Analysis Access

---

## Phase 10

Production Ready

- Stability
- Security
- Distribution

---

# Development Rules

- Local AI Only
- No External Paid APIs
- AI Never Modifies Production Data Directly
- AI Must Respect Existing Project Conventions
- AI Must Explain Generated Code
- Human Approval Before Automatic Changes

---

# Current Status

| Phase | Status |
|--------|--------|
| Phase 1 | ✅ Completed |
| Phase 2 | ⏳ Planned |
| Phase 3 | ⏳ Planned |
| Phase 4 | ⏳ Planned |
| Phase 5 | ⏳ Planned |
| Phase 6 | ⏳ Planned |
| Phase 7 | ⏳ Planned |
| Phase 8 | ⏳ Planned |
| Phase 9 | ⏳ Planned |
| Phase 10 | ⏳ Planned |

---

# Future Vision

OneCall AI Platform aims to become an AI-powered development environment capable of:

- Understanding enterprise projects
- Maintaining coding conventions
- Searching project knowledge
- Assisting software development
- Generating production-ready code
- Running entirely on local infrastructure

---

# License

This project is currently under development.

License will be determined before the first stable release.
