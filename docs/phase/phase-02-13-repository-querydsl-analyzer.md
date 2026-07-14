# Phase 2.13 — Repository and QueryDSL Analyzer

## 1. Purpose

Phase 2.13 adds a deterministic semantic analyzer that combines
`JavaSourceFacts` and `RoleAnalysis` with a repository-scoped lexical read of
Java source files. It reports Spring Data repository structure, custom
repository interfaces and implementations, domain and ID type arguments, and
QueryDSL evidence as immutable facts for a later Semantic Analysis service and
Memory Bank.

This Phase does not change `ProjectAnalysis` or the CLI.

## 2. Responsibilities

The Analyzer is responsible for:

- recognizing direct and project-local transitive Spring Data repository
  inheritance;
- extracting only the type declaration header facts needed for repository
  analysis: declared type parameters, `extends`, `implements`, and their generic
  arguments;
- classifying repository facts as Spring Data repository, custom repository
  interface, repository implementation, or unknown repository-like type;
- deriving a domain type and ID type when supported inheritance provides them;
- recording Repository annotation, RoleAnalysis, inheritance, and naming
  evidence without treating role classification as the sole gate;
- detecting QueryDSL executor/support inheritance, Q-type imports or lexical
  use, and `JPAQueryFactory` imports or lexical use;
- connecting project-local custom interfaces and implementation types through
  direct implementation or the `Impl` naming convention;
- preserving source path, declaration line, stable identity, evidence, partial
  results, warnings, and deterministic ordering.

## 3. Non-responsibilities

Phase 2.13 does not:

- analyze repository method bodies or derived query method semantics;
- parse `@Query`, JPQL, SQL, or QueryDSL expression trees;
- inspect database schemas, entity fields, runtime beans, call graphs, or the
  complete project dependency graph;
- resolve Java types at compiler fidelity;
- implement a general Java parser or introduce an external AST dependency;
- implement the Semantic Analysis service or Memory Bank serialization;
- change `ProjectAnalysis`, Analyzer Service orchestration, or CLI output;
- reuse the endpoint-specific lexical extractor as a repository parser.

## 4. Input and output

```text
JavaSourceFacts + RoleAnalysis
    → RepositoryQueryDslAnalyzer
    → RepositoryAnalysis
```

`JavaSourceFacts` remains the authoritative inventory and supplies stable type
identity, package, import, annotation, kind, source path, and declaration line.
`RoleAnalysis` supplies prior Repository role evidence when available. The
Analyzer validates neither the project root nor source discovery again.

The result contains:

- deterministically sorted repository facts;
- custom-interface/implementation relations;
- aggregate QueryDSL detection status and provenance-bearing evidence;
- warnings produced by this analysis only.

Each repository ID is the declaring top-level type's existing stable `type_id`.

## 5. Source reread boundary

Inheritance and generic information are absent from `JavaSourceFacts`, so this
Phase may reread only source files represented by analyzable `JavaFileFacts`.
It does not discover files or walk directories.

The internal lexical extraction is deliberately repository-scoped:

1. mask comments, string literals, character literals, and text blocks while
   retaining line positions;
2. locate the known top-level declarations from `JavaSourceFacts`;
3. read the declaration header through its opening brace;
4. extract type parameters and direct `extends`/`implements` type references;
5. collect only QueryDSL marker identifiers from that type's token range.

No methods, fields, constructors, statements, or expressions are modeled.
Lexical occurrence of a QueryDSL marker is evidence of presence, not semantic
proof of its runtime use.

The endpoint Analyzer's private extractor remains endpoint-specific. Shared
parser infrastructure is not introduced until more than these bounded uses
justify it.

## 6. Inheritance and generic extraction

The MVP supports named type references, qualified names, nested generic type
arguments, multiple `extends`/`implements` entries, and project-local generic
substitution through custom base repository interfaces.

For example:

```java
interface BaseRepository<T, ID> extends JpaRepository<T, ID> {}
interface OrderRepository extends BaseRepository<Order, Long> {}
```

The second interface resolves to domain `Order` and ID `Long`. Type variables,
wildcards, raw bases, or unsupported expressions that remain unresolved produce
a partial result. The structural repository fact and its raw inheritance
evidence are retained even when domain or ID cannot be selected.

Transitive traversal is limited to top-level types present in the input facts.
Cycles are stopped deterministically and reported. External custom base
repositories are not introspected.

## 7. Exact import and FQN policy

Framework types are recognized only when one of these is true:

- the source uses the supported fully qualified name;
- a simple name has one unambiguous exact, non-static import for that FQN.

Wildcard imports and an unsupported type with the same simple name are not
framework evidence. An unresolved supported simple name produces a warning
instead of an assumption.

Project-local custom bases are resolved by fully qualified name, an exact
import, or the same package. Globally guessing a same-simple-name type in a
different package is not allowed.

Supported Spring Data types are:

- `Repository`;
- `CrudRepository`;
- `PagingAndSortingRepository`;
- `JpaRepository`;
- `JpaSpecificationExecutor`;
- `QuerydslPredicateExecutor`.

Supported QueryDSL integration types are:

- `QuerydslRepositorySupport`;
- `JPAQueryFactory`.

## 8. Repository category policy

Categories are mutually exclusive presentation facts, while evidence remains
multi-valued:

1. **Spring Data Repository** — direct or project-local transitive inheritance
   reaches a supported Spring Data repository/executor type.
2. **Repository Implementation** — a class extends
   `QuerydslRepositorySupport`, directly implements a recognized project-local
   repository interface, or matches a resolvable `*Impl` repository convention.
3. **Custom Repository Interface** — a repository-like interface is supported
   by annotation, RoleAnalysis, naming, custom inheritance, or QueryDSL
   evidence but does not reach a supported Spring Data base.
4. **Unknown Repository-like Type** — repository evidence exists but the
   available structure cannot justify one of the other categories.

Structural evidence selects the category before annotation, RoleAnalysis, or
naming evidence. `@Repository` therefore does not override contradictory or
more specific inheritance; all evidence is preserved. An explicit annotation
on an unsupported type kind is retained with a warning and category Unknown.

RoleAnalysis is never the sole analysis gate. Conversely, Repository role
evidence may create an Unknown or Custom Interface result when no supported
inheritance exists.

## 9. Domain and ID type policy

`Repository`, `CrudRepository`, `PagingAndSortingRepository`, and
`JpaRepository` contribute domain and ID arguments. `JpaSpecificationExecutor`
and `QuerydslPredicateExecutor` contribute only a domain argument.

When multiple supported bases provide values, selection priority is:

```text
JpaRepository
→ PagingAndSortingRepository
→ CrudRepository
→ Repository
→ JpaSpecificationExecutor
→ QuerydslPredicateExecutor
```

Equivalent values are deduplicated. Conflicting domain or ID values retain all
inheritance evidence, select the value from the highest-priority base, and add
a warning. An unresolved or raw generic argument yields `None` for the affected
field and a warning when no usable value exists.

Type names preserve deterministic source-level identity. Exact imports and
project-local same-package references may be qualified; Java compiler-level
resolution is not attempted.

## 10. Custom interface and implementation relations

A project-local implementation relation is recorded when:

- a class directly implements a resolved repository interface; or
- a class name ends in `Impl` and the remaining name resolves to a repository
  interface in the same package or through an exact import.

Direct implementation evidence takes precedence, but both kinds may be
preserved on one deduplicated relation. No link is guessed when the target is
missing or ambiguous. A missing external target is not itself an error.

The stable relation ID is:

```text
<interface repository ID> -> <implementation repository ID>
```

## 11. QueryDSL evidence policy

The following evidence kinds are preserved separately:

- `QuerydslPredicateExecutor` inheritance;
- `QuerydslRepositorySupport` inheritance;
- exact Q-type import, where the imported simple name matches generated Q-type
  naming (`Q` followed by an uppercase Java identifier segment);
- lexical Q-type identifier use inside a known top-level type;
- exact `JPAQueryFactory` import;
- lexical `JPAQueryFactory` identifier use.

Imports are file-scope facts and are associated with each known top-level type
that can use them. Identifier-use evidence is associated with the declaration
whose token range contains it. Import evidence does not claim that an import is
used.

QueryDSL evidence alone does not turn an arbitrary Service or Configuration
class into a repository. It is still retained in aggregate `QueryDslInfo` so
Memory Bank can identify project-level QueryDSL presence. It enriches a type
that is independently repository-like.

A generated Q-type declaration is not classified as a repository merely due to
its name, and its self-name is not counted as Q-type use. Generated Q-types are
not otherwise analyzed as repository artifacts in this Phase.

Aggregate status is:

- `Detected` when at least one QueryDSL evidence item exists;
- `Not detected` when no evidence exists and all eligible files were analyzed;
- `Unknown` when no evidence exists and coverage is partial.

## 12. Duplicate and conflict policy

Evidence is deduplicated by kind, value, declaring type, source path, and line.
Repository facts and relations are deduplicated only when their stable identity
and provenance agree. Duplicate stable type IDs from distinct declarations are
preserved as separate provenance-bearing facts and warned because silently
merging them would lose source truth.

Ambiguous imports, custom base targets, relation targets, generic conflicts,
and cyclic inheritance yield warnings and partial results. No arbitrary target
is selected.

## 13. Warning and coverage policy

Unreadable or invalid UTF-8 files, missing known declarations, malformed type
headers, unresolved supported simple names, unresolved required generic
arguments, conflicts, cycles, and ambiguous resolution produce warnings.

An unreadable file does not abort other files. Files already marked `SKIPPED`
by Source Facts are not reread, and partial coverage is reported once. Upstream
warning strings are not copied into this result.

Warnings are deterministic and ordered by source path, declaration position,
and stable message order.

## 14. Deterministic ordering

- Repository facts: repository ID, source path, declaration line, category.
- Evidence: evidence kind, value, source path, declaration line.
- Relations: interface ID, implementation ID.
- QueryDSL evidence: declaring type ID, evidence kind, source path, line, value.
- Warnings: analysis traversal order based on sorted source path and declaration
  position, with duplicates removed stably.

Input tuple order, filesystem traversal order, and set iteration do not affect
public output.

## 15. CLI compatibility

The Analyzer is a public platform API but is not added to `analyze_project()` or
CLI presentation in this Phase. Existing `ProjectAnalysis` fields, CLI output,
commands, and exit codes remain unchanged. Phase 2.16 may orchestrate semantic
components without moving repository rules into the CLI.

## 16. Memory Bank connection

This Phase provides the repository slice required by the Phase 2.9 semantic
contract:

```text
Repository type identity
    + category
    + domain and ID types
    + QueryDSL evidence
    + custom interface / implementation relation
    + source provenance
```

The future Semantic Analysis service may aggregate this result with role and
endpoint analysis. This Phase does not serialize Memory Bank records or change
the current Analyzer Service.

## 17. Test strategy

Tests use temporary Java files and cover:

- each supported Spring Data base and direct domain/ID extraction;
- multiple inheritance and executor evidence;
- project-local custom base repository generic substitution;
- raw, wildcard, unresolved, conflicting, and cyclic inheritance;
- exact import, fully qualified name, wildcard, and same-simple-name behavior;
- Repository annotation and RoleAnalysis without using either as the sole gate;
- custom interface and implementation categories and relations;
- QueryDSL executor, support, Q-type import/use, and `JPAQueryFactory` evidence;
- generated Q-type exclusion;
- comments, strings, character literals, and text blocks avoiding false
  inheritance/use evidence;
- unreadable, invalid UTF-8, skipped, malformed, duplicate, and partial-result
  behavior;
- immutable models and deterministic sorting;
- no `ProjectAnalysis` or CLI regression.

## 18. Definition of Done

- This Phase document matches implementation and tests.
- Immutable repository and QueryDSL result models exist.
- The Analyzer consumes only `JavaSourceFacts` and `RoleAnalysis` plus bounded
  rereads of represented source files.
- Supported repository structure, relations, QueryDSL evidence, warnings, and
  deterministic ordering are tested.
- No excluded semantic, orchestration, CLI, or parser work is introduced.
- `ruff check .`, `pytest`, relevant CLI regression checks, and
  `git diff --check` pass.
