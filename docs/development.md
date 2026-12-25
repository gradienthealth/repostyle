# Development

## Set up the repository

```bash
python3 -m venv .venv
.venv/bin/pip install -e ".[dev]"
.venv/bin/pytest
```

Run the same local checks as pre-commit:

```bash
pre-commit run --all-files
PYTHONPATH=src python3 -m repostyle.cli --no-baseline .
```

The second command bypasses the baseline and proves that the repository meets the complete current suite.

## Find the source of truth

A rule's check-function docstring under `src/repostyle/rules/` defines its contract and rationale. The top level of `rules/` holds the shared core: ids, `Violation`, dispatch, the catalog, and the public exports. Each check lives in one theme subpackage:

| Package | Checks |
| -- | -- |
| `rules/naming/` | Identifier, type-name, and filename conventions |
| `rules/prose/` | Comment and docstring prose, and the doc-block model the other prose rules read |
| `rules/fill/` | Wrapping docstrings, comments, and prose strings |
| `rules/contracts/` | Docstrings that explain a callable's or record's values |
| `rules/testing/` | Test naming, mocks, control flow, file literals, and reuse |
| `rules/records/` | Records, containers, annotations, and collaborator plumbing |
| `rules/structure/` | Layout, layering, encapsulation, ports, visibility, size, and complexity |
| `rules/idioms/` | Constants, durations, digests, equality, errors, logging, mutation, and `TYPE_CHECKING` imports |
| `rules/java/` | Java-only checks |
| `rules/typescript/` | TypeScript-only checks |

A theme package imports the core and public modules of other theme packages. It reaches another package's private modules only through names that package's `__init__.py` re-exports, as `prose` and `contracts` do. `tests/` mirrors these packages, with tests that span several themes at its top level.

Supporting surfaces have separate owners:

| Surface | Owner |
| -- | -- |
| Rule ids and `Violation` | `rules/_violation.py` |
| Dispatch and severity | `rules/_registry.py` |
| Explanation cards | `rules/_catalog.py` |
| Public rule imports | `rules/__init__.py` and `rules/_exports_*.py` |
| Configuration and file dispatch | `runner.py` |
| CLI behavior | `cli.py`, `_reporting.py` |
| Worker processes and `--jobs` | `_parallel.py` |
| Baselines | `baseline.py` |
| Suppressions | `suppressions.py` |

`languages/` owns what repostyle knows about each language's syntax: how its comments are written, which spans a block directive covers, and where its tests live. Helpers that several packages share live in top-level private modules named for their concern, such as `_config_globs.py` for `exclude` globs and `_prose_text.py` for code spans and dashes in prose.

## Support another language

A language reaches the rules through three layers, each owning one question:

| Layer | Owns | Example |
| -- | -- | -- |
| `languages/` | What the syntax is: comments, block spans, test layout, fill column | `_java.py` and `_typescript_lexer.py` lex their languages and yield `//` comments |
| `rules/prose/_doc_blocks.py` | How a doc comment divides into prose units | `_javadoc.py` and `_jsdoc.py` segment a comment into summary, body, and tag units |
| A rule module | Whether the prose or code is good | RS034 grades every block's summary |

To add a language:

1. Register a `Language` record in `languages/_registry.py` with `is_default=False`, so only a repository that lists it under `languages` reads it.
1. Supply the hooks it has. A `comments` scanner reaches every comment rule at once.
1. If it has doc comments, segment them into `ProseUnit` records and add a branch to `doc_blocks`, which reaches every prose rule that reads doc blocks.
1. Dogfood it against a real repository, then list the rules it reaches in a coverage section of `docs/rules.md`, as Java's section does.

A rule that inspects code rather than prose reads one language's syntax and states which language in its docstring.

## Add or change a rule

Read the existing check's docstring before changing behavior. A new rule needs each of these pieces:

1. Define the `RSnnn` id in `_violation.py`.
1. Implement the check in the subject module of its theme package.
1. Register its checker in the per-file table that fits (`_python_rules.py`, `_documentation_rules.py`, or `_testing_rules.py`), in `PACKAGE_RULES` and one group of `PACKAGE_RULE_GROUPS` in `_registry.py` for a whole-package rule, or in `rules/java/__init__.py` or `rules/typescript/__init__.py` for a rule of that language. A warning also goes in `RULE_SEVERITY` in `_registry.py`.
1. For a fixable rule, add `(rule_id, fixer)` to `FIXERS` in `_fixers.py` at the position it must run in.
1. Re-export the public surface with explicit same-name aliases in the matching `rules/_exports_*.py` module (`_exports_core.py` for the core API and fixers, `_exports_ids.py`, or `_exports_checks.py` for checks); `rules/__init__.py` star-imports them and derives `__all__` from them. Raise the export count in `tests/test_rules.py` to match.
1. Add its explanation metadata to `rules/catalog.toml`.
1. Add focused behavior tests under the matching `tests/` subdirectory. In `docs/rules.md`, add its row and update the rule total and severity counts; a fixable rule also gets a row in `docs/configuration.md`.

Prefer a test that survives a behavior-preserving refactor. Use fakes instead of mock choreography, and parametrize scalar variations that exercise one contract.

## Preserve compatibility

The package is stdlib-only and runs on Python 3.14 and later; the code it lints can target older versions, but must also be valid Python 3.14, or repostyle reports `parse-error`. Public imports from `repostyle.rules` are stable. A leading-underscore module or name is private to its package; code outside that package uses the public re-export.

Do not edit the version in `pyproject.toml`. Release Please owns it.

## Release flow

Pull requests use Conventional Commit titles with the ticket in the scope, for example `feat(PROC-123): add the rule`. Use `NO-ISSUE` when no ticket exists. The repository squash-merges, so the pull request title becomes the release input.

Merging the Release Please pull request creates the version tag, GitHub release, changelog entry, and PyPI publication. A workflow dispatch can republish the current `main` to TestPyPI or PyPI.
