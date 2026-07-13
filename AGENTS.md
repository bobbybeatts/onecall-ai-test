# OneCall AI Agent Development Rules

This file defines the repository operating rules for Codex and other development agents.
It complements `README.md` and the Phase documents; it does not replace them.

## 1. Project Identity

- Project: **OneCall AI Platform**.
- Purpose: a **Local First AI Development Platform** that understands projects before modifying or generating code.
- Repository root: `/Users/bobbykim/Developer/Onecall/AI/onecall-ai`.
- The CLI is an entry point to the platform, not the platform's final purpose.
- Prefer Ollama and local execution. Do not introduce dependencies on paid OpenAI or Claude APIs as a default design choice.
- Preserve tool independence and use open-source, local components where practical.

The long-term product flow is:

```text
Project Analysis
    → Memory Bank
    → RAG
    → Project Style Learning
    → AI Agent
    → Code Generation
    → MCP / IntelliJ Integration
```

Treat this flow as direction, not permission to implement later stages early.

## 2. Current Technical Context

- Python: 3.11 only (`>=3.11,<3.12`).
- CLI: Typer.
- Terminal presentation: Rich.
- Tests: pytest.
- Linting: Ruff.
- Packaging: setuptools with a `src` layout.
- CLI entry point: `onecall-ai = onecall_ai.cli.main:app`.
- Current package version: `0.1.0`.
- Main packages:
  - `onecall_ai.cli`
  - `onecall_ai.analyzer`

### Current Phase — Update This Section as Work Advances

- Active roadmap area: Phase 2 — Project Analyzer.
- Completed: Phase 2.1 — Project Validator.
- Completed: Phase 2.2 — Build Tool Detector.
- Completed: Phase 2.3 — Build Metadata Parser (Project Name).
- Completed: Phase 2.4 — Framework Detector (Spring Boot MVP).
- Completed: Phase 2.5 — Java Version Detector.
- Next: Phase 2.6 — Analyzer Service; scope is not yet confirmed.

Confirm this section against `docs/phase/` before starting a new feature.
If an older roadmap summary conflicts with a dedicated Phase document or explicit user-approved status, do not reconcile it silently: report the conflict and update only files authorized by the task.

## 3. Core Principles

### Local First

Prefer local files, local models, and deterministic local processing. Do not add an external API dependency when the requirement can be satisfied locally.

### Small Increment

Implement only the current Phase scope. Do not pre-build future phases or combine several roadmap items into one change.

### Always Runnable

Keep existing commands and tests working throughout development. Complete the relevant validation commands before handing work back.

### Document First

Create or update the relevant Phase document before feature implementation. The document must define scope, exclusions, policy, tests, and Definition of Done.

### One Feature One Commit

Keep each commit focused on one feature or one coherent correction. Do not mix unrelated documentation, refactoring, and behavior changes.

### YAGNI

Add only the models, modules, and abstractions required by the current behavior. Refactor when a real responsibility or duplication justifies it.

### Platform First

Keep reusable platform logic independent of the CLI. Typer and Rich are adapters for user interaction, not dependencies of analyzer logic.

### Convention over Configuration

Inspect and reuse established repository patterns before introducing a new structure. Future generated code must respect the analyzed project's conventions.

### Memory First

Design analysis results so later Memory Bank and RAG stages can consume them, but do not generate Memory Bank artifacts before their Phase.

### Project Understanding Before Modification

Read the applicable documents, implementation, and tests before editing. Base decisions on verified repository facts and clearly identify assumptions.

## 4. Architecture Rules

- CLI command functions must remain thin.
- Business and analyzer rules must not live in Typer command functions.
- Analyzer logic must not depend on Typer, Rich, Console, or CLI modules.
- Keep validation, detection, scanning, orchestration, and presentation as separate responsibilities.
- Use immutable domain result models where the result represents completed analysis.
- Reuse existing patterns before adding new packages or layers.
- Split files only when responsibility or size justifies the split.
- Avoid premature interfaces, base classes, registries, and dependency-injection frameworks.
- Do not turn this early-stage project into a large layered architecture.

The currently implemented responsibility flow is:

```text
CLI presentation
    → Project Validator
        ├→ Build Tool Detector → BuildInfo
        └→ Build Metadata Parser → BuildMetadata
    → Framework Detector → FrameworkInfo
    → Java Version Detector → JavaVersionInfo
    → CLI presentation
```

More precisely:

- `onecall_ai.cli.analyze` accepts CLI input, calls analyzer functions, and renders output.
- `onecall_ai.analyzer.validator` normalizes paths, validates project roots, and discovers supported build-file names.
- `onecall_ai.analyzer.detector` consumes `ValidatedProject` and detects the build tool without rescanning the filesystem.
- `onecall_ai.analyzer.build_parser` consumes `ValidatedProject` and parses Project Name from validated metadata-file candidates.
- `onecall_ai.analyzer.framework_detector` consumes the validated project and prior build results to detect Spring Boot from build files.
- `onecall_ai.analyzer.java_version_detector` consumes the validated project and BuildInfo to detect the configured Java version from the selected build tool's files.
- `onecall_ai.analyzer.models` owns immutable analyzer result types.
- `onecall_ai.analyzer.exceptions` distinguishes expected user validation failures.

Scanner and orchestration service modules may be added in later Phases. They are not current architecture until implemented and documented.

## 5. Mandatory Phase Workflow

Every Phase task must follow this order:

1. Read this `AGENTS.md` completely.
2. Read the relevant Phase documents.
3. Inspect the current implementation and tests.
4. Summarize the current architecture before modification.
5. Confirm the exact implementation scope and exclusions.
6. Write or update the Phase document first.
7. Implement the smallest working increment.
8. Add or update tests.
9. Run Ruff.
10. Run pytest.
11. Run relevant CLI manual checks.
12. Review the actual diff.
13. Verify that no future-Phase functionality was introduced.
14. Fix issues found during self-review.
15. Re-run all validation.
16. Report changed files, behavior, tests, limitations, and the next Phase.
17. Commit only when the user explicitly requests a commit.

User authorization to implement a feature does not implicitly authorize a commit or push. This `AGENTS.md` task is an explicit exception because the user requested its commit.

## 6. Implementation Rules

- Use `pathlib.Path` for filesystem paths.
- Use explicit type hints on public functions and meaningful internal boundaries.
- Use `from __future__ import annotations` where consistent with existing modules.
- Prefer small functions with one responsibility.
- Prefer frozen dataclasses for immutable result models.
- Prefer tuples over lists for immutable public result collections.
- Do not add dependencies without explicit justification and user-approved scope.
- Do not leave TODO placeholders.
- Do not silently swallow errors unless a documented policy requires it.
- Do not conflate user input errors with internal contract violations.
- Expected CLI user errors must use friendly messages and non-zero exit codes without tracebacks.
- Preserve existing public behavior unless the active Phase explicitly changes it.
- Do not modify unrelated files.
- Do not perform broad refactoring during feature work.
- Do not read file contents when filename metadata is sufficient for the current requirement.
- Keep deterministic analysis independent of Ollama or other LLMs unless the active Phase explicitly requires them.

## 7. Testing Rules

- Every new behavior requires tests.
- Use pytest and follow the existing test style.
- Use `tmp_path` for temporary project fixtures.
- Do not depend on real user projects, external repositories, or production data.
- Test observable behavior, not only implementation details.
- Include success, failure, boundary, and internal-contract cases as applicable.
- CLI tests must verify output and exit codes.
- Expected CLI failures must verify that no traceback is exposed.
- Existing tests must remain green.
- Use mocking for environment-sensitive checks when filesystem permissions or host state would make tests unstable.
- Do not weaken or delete a valid assertion merely to make a test pass.

Baseline validation commands:

```bash
ruff check .
pytest
onecall-ai version
onecall-ai --help
```

When the virtual environment is not active, use:

```bash
.venv/bin/ruff check .
.venv/bin/pytest
.venv/bin/onecall-ai version
.venv/bin/onecall-ai --help
```

Run additional Phase-specific CLI checks defined in the relevant Phase document. Treat `doctor` failures caused by unavailable Ollama or other host tools as environment results, and distinguish them from command registration errors or tracebacks.

## 8. Review Rules

Before reporting completion, review the complete relevant files and the actual diff for:

- Scope compliance.
- Responsibility separation.
- Model correctness and immutability.
- Error handling and user-facing messages.
- Success, failure, and boundary test coverage.
- CLI compatibility and exit codes.
- Dead or unused code.
- TODO markers.
- Unnecessary abstraction or duplication.
- Future-Phase implementation.
- Documentation consistency.
- Changes outside the intended file set.

Do not merely report a problem found during self-review. Fix it within the current Phase scope, then re-run all required validation. If a fix requires broader scope or a new user decision, stop and report the blocker instead.

## 9. Git Rules

- One feature, one commit.
- Do not mix unrelated documentation, refactoring, tests, and feature work.
- Review `git status` and `git diff` before staging.
- Stage only intended files and review `git diff --cached` before committing.
- Never push unless the user explicitly requests it.
- Never amend, rebase, reset, or otherwise rewrite history unless explicitly requested.
- Do not commit generated caches, virtual environments, build artifacts, or temporary fixtures.
- Use concise Conventional Commit messages.

Examples:

```text
feat: add project validator
feat: detect project build tool
docs: add agent development rules
test: add analyzer boundary tests
fix: handle invalid project path
```

After a requested commit, verify the commit and final working-tree status. A request to commit does not authorize a push.

## 10. AI Collaboration Rules

The default collaboration split is:

### ChatGPT

- Architecture design.
- Phase scope.
- Long-term direction.
- Final design review when requested.

### Codex

- Repository inspection.
- Phase document updates.
- Implementation and tests.
- Quality validation and manual checks.
- Self-review and change reporting.

### User

- Execution approval where required.
- Environment validation.
- Commit and push approval.
- Final operational decisions.

This split is a default collaboration model, not an absolute authority boundary. Explicit user instructions and repository policies govern each task.

## 11. Lessons Learned

Only record lessons verified by completed work.

### Phase 2.1 — Project Validator

- Validator owns path normalization and supported build-file discovery.
- CLI must not duplicate validation logic.
- Validation errors are user-facing and must return non-zero without a traceback.
- On macOS, `Path.resolve()` may normalize `/tmp` to `/private/tmp`.

### Phase 2.2 — Build Tool Detector

- Detector consumes `ValidatedProject` instead of scanning the filesystem again.
- Gradle takes precedence over Maven when both are present.
- A settings-only project is Gradle with a warning.
- Internal contract violations must not reuse user validation errors.
- String warnings are sufficient until structured warning metadata is actually needed.

### Phase 2.3 — Build Metadata Parser

- Parser consumes `ValidatedProject` and reads only validated metadata-file candidates.
- Maven Project Name comes only from the top-level `project/artifactId`, not nested parent or dependency metadata.
- Missing, unreadable, empty, or malformed metadata falls back deterministically to the project directory name.

### Phase 2.4 — Framework Detector

- Framework detection follows the already selected Build Tool instead of reclassifying mixed projects.
- Gradle comments and unrelated Maven nesting must not become Spring Boot evidence.
- Missing or malformed Framework evidence returns `Unknown`; it is not a project validation error.

### Phase 2.5 — Java Version Detector

- Java Version detection follows `BuildInfo.tool` and reads only matching files recorded by `ValidatedProject`.
- Gradle toolchain and Maven compiler release declarations take precedence over compatibility fallbacks.
- Literal `1.8` and `VERSION_1_8` normalize to `8`; dynamic expressions remain unsupported.
- Conflicting declarations return the selected value with a deterministic warning instead of failing analysis.

## 12. Current Phase

### Completed

- Phase 1 — CLI Foundation.
- Phase 2.1 — Project Validator.
- Phase 2.2 — Build Tool Detector.
- Phase 2.3 — Build Metadata Parser (Project Name).
- Phase 2.4 — Framework Detector (Spring Boot MVP).
- Phase 2.5 — Java Version Detector.

### Next

- Phase 2.6 — Analyzer Service scope must be confirmed and documented before implementation.

## 13. Definition of Done for Any Phase

A Phase increment is done only when:

- Its Phase document exists and matches the implementation.
- Scope and exclusions are respected.
- New observable behavior is tested.
- Ruff passes.
- pytest passes.
- Relevant CLI checks pass.
- Existing commands remain functional.
- The actual diff has been self-reviewed.
- No unrelated changes are included.
- The final report records behavior, tests, and limitations.
- A commit is created only under explicit user instruction.
