# Configuration

`repostyle` reads its settings from a config file: a `repostyle.toml`, which holds them at its top level, or a `pyproject.toml`, which holds them under `[tool.repostyle]`. A directory holding both uses `repostyle.toml`, so a repository without Python packaging, such as a Java service, configures the linter without a `pyproject.toml`. The examples below use the `pyproject.toml` form. An absent or empty table enables every rule.

Each file is linted as part of a project: the directory of the nearest config file above it that holds repostyle settings. A monorepo member whose `pyproject.toml` has no `[tool.repostyle]` table stays part of the project above it for rule selection and package-wide rules, though per-file settings such as `exclude` still come from the member's own file. One run can name files from several projects; each project's files get that project's `select`, `ignore`, and `error` settings, and its package-wide rules, such as RS029, read only that project's tree, leaving out any project nested in it and any symlink into another project. A nested project's own `exclude` and `.gitignore` decide which of its directories a walk enters. Files with no repostyle settings above them use every rule, and their package-wide rules read the tree of the nearest config file above the widest argument that names them, or of that argument when there is none. Every config a run consults, including an ancestor read only to find a file's project, is checked before linting starts, and one that cannot be read, is not UTF-8, or is not valid TOML fails the run with status 2. Each file is checked against its own project's baseline, whatever order the paths arrive in; a file with no repostyle settings above it uses the baseline beside the nearest config file above it.

## Select and promote rules

```toml
[tool.repostyle]
select = ["RS001", "RS004", "RS009", "RS034"]
ignore = ["RS004"]
error = ["RS034"]
warnings-as-errors = false
```

The enabled set is `select` minus `ignore`. `error` promotes selected warnings. `warnings-as-errors` promotes every warning. The command-line `--warnings-as-errors` and `--no-warnings-as-errors` flags override the file.

## Choose languages

```toml
[tool.repostyle]
languages = ["python", "markdown", "toml", "yaml", "shell", "java", "typescript"]
```

`languages` lists every language `repostyle` reads, replacing the default of `python`, `markdown`, `toml`, `yaml`, and `shell`. Java and TypeScript are opt-in while their rules settle, so a release that adds checks for one reaches only repositories that listed it. `typescript` covers `.ts`, `.tsx`, `.mts`, and `.cts` files; exclude generated ones with `exclude`. A file in an unlisted language is skipped whether it was walked or passed explicitly, and an unknown name is a configuration error.

Set `assertion-library` to `truth` (the default), `assertj`, or `junit` to choose the one library RS071 lets Java tests assert with.

Java comments fill to google-java-format's 100 columns rather than 79, a `// style: ignore[RSnnn]` comment suppresses a finding as `#` does, and Maven's `target/` output beside a `pom.xml` is pruned with the other build directories. TypeScript comments fill to Prettier's 80 columns and take the same `//` directive.

## Baseline inherited findings

Create a baseline when a repository adopts rules with existing debt:

```bash
repostyle --write-baseline .
```

The command writes `.repostyle-baseline.json` beside the project's config file, keyed by paths relative to that file's directory. A run over several projects writes one baseline per project. It checks every destination and computes every baseline before writing any, and two projects may not share a destination. It counts findings per file and rule instead of storing line numbers, so ordinary edits do not revive unchanged debt.

After fixes, lower the recorded counts:

```bash
repostyle --update-baseline .
```

An update never raises the count for a known rule, but it can admit findings from rules added after the baseline. A partial scan preserves records for unscanned files. An update exits with status 2 without writing when a baseline it reads lists a file that another project in the run now owns, or when a baseline left beside a removed project config still lists one of the run's files; remove any such leftover file and run `--write-baseline` to re-record the counts. Use `--no-baseline` to audit the full tree.

Set `baseline = "path/to/file.json"` to use another location.

## Opt out of a baseline

A repository that keeps zero findings can refuse a baseline outright:

```toml
[tool.repostyle]
baseline = false
warnings-as-errors = true
```

With `baseline = false`, runs ignore any `.repostyle-baseline.json`, so delete one the repository already holds. The `--write-baseline` and `--update-baseline` flags exit with status 2 without writing when any project the run covers opts out. The baseline sync workflow skips the repository and closes its open refresh pull request, so findings from rules added in a new release fail the build instead of being grandfathered. Any value other than a nonempty path or `false` is a configuration error.

## Exclude generated and ignored paths

```toml
[tool.repostyle]
exclude = ["*_pb2.py", "vendor/*"]
respect-gitignore = true
```

`exclude` uses `fnmatch` against paths relative to `pyproject.toml`; `*` can span `/`. Excluded files remain visible to package-wide analysis but emit no findings. `respect-gitignore` prunes directories matched by the root `.gitignore`, so their files are absent from package-wide analysis too.

The gitignore reader supports comments, blank lines, directory names, leading root anchors, and `fnmatch` globs. It does not read nested `.gitignore` files. An unbounded negation disables pruning rather than risking an incorrect scan; use `exclude` when exact behavior matters.

Version-control metadata, caches, virtual environments, `node_modules`, build outputs such as `build/` and a Maven `target/` beside its `pom.xml`, and nested Git checkouts are always pruned during directory walks. Explicit file arguments remain lintable.

## Configure scoped rules

```toml
[tool.repostyle]
test-naming-globs = ["tests/unit/test_*.py"]
port-path-globs = ["src/*/application/ports/*.py"]
private-import-test-globs = ["tests/unit/*"]

[tool.repostyle.banned-imports]
"src/*/domain/*.py" = ["django", "requests"]
```

`test-naming-globs` scopes RS002. `port-path-globs` scopes RS006 and sets which application modules RS084 treats as ports. RS048 checks every test module by default; `private-import-test-globs` limits it to the test modules that match, and `private-import-test-globs = []` exempts all of them. List generated code, such as `_grpc` stubs, under `exclude` to silence findings inside it; a test that imports a first-party package's generated `_grpc` subpackage is still checked, so import what it needs through a public module. The `banned-imports` keys scope RS017 and their values name forbidden modules; a ban covers each module's submodules and every absolute `import` and `from ... import` statement, so banning `google.cloud.bigquery` also flags `from google.cloud import bigquery`.

## Configure names and prose

```toml
[tool.repostyle]
acronyms-extra = ["DICOM"]
acronyms-exclude = ["SMART"]
comment-tags = ["TODO", "FIXME", "NOTE"]
comment-ticket-pattern = "PROC-\\d+"
imperative-verbs-extra = ["Deploy"]
imperative-verbs-exclude = ["Cache"]
```

The `extra` lists extend the built-ins; the `exclude` lists remove entries from the combined set. RS001 and RS049 share the acronym configuration. RS022 uses the comment-tag and ticket settings. RS034 uses the imperative-verb settings.

## Configure the public surface

```toml
[tool.repostyle]
public-names = ["handler"]
public-modules = ["src/*/api.py"]
public-decorators = ["fixture"]
```

RS029 and RS077 treat every name a public module defines, imports, or lists in `__all__` as public, along with what a public module re-exports through a star import and the `[project.scripts]` entry points. Public modules are each package `__init__.py` and the `public-modules` globs; an `__all__` in any other module does not count, so a library whose API lives in leaf modules lists them in `public-modules`. `public-decorators` matches the decorator's final attribute, so `fixture` covers both `@fixture` and `@pytest.fixture`.

## Configure filenames

```toml
[tool.repostyle]
filename-case = "kebab"
filename-ignore = ["Makefile"]

[tool.repostyle.filename-extensions]
".yml" = ".yaml"
```

The extension table replaces the default map. Declare it empty to disable the extension check. `filename-case = "none"` disables casing. RS033 always skips Python files and recognizes fixed ecosystem names such as `README.md`, `CHANGELOG.md`, `CLAUDE.md`, and `AGENTS.md`.

## Configure module-size review points

```toml
[tool.repostyle]
max-test-file-lines = 500
max-source-file-lines = 400
```

RS062 and RS066 count physical code lines. Blank lines, comment-only lines, module, class, and function docstrings, and field docstrings do not count. Choose a larger positive limit only when a cohesive registry or matrix would become harder to navigate after a split.

## Configure package width

```toml
[tool.repostyle]
package-module-limit = 30
```

RS085 counts each directory's direct `.py` modules, leaving out `__init__.py`, excluded modules, file symlinks, and subpackage modules, and warns on every counted module of a directory over the limit. The limit comes from the config file above the directory and must be a positive integer.

## Configure parallel construction

```toml
[tool.repostyle]
parallel-construction-min-pairs = 8
```

`parallel-construction-min-pairs` sets how many identical `keyword=value` pairs two constructions of one class in different modules must share before RS074 reports them. The value must be a positive integer.

## Configure type-name scopes

```toml
[tool.repostyle]
type-name-scopes = ["components/*"]
```

RS075 compares type names, and RS086 enum and type alias bodies, within a scope, by default each top-level package. Each directory inside a package that matches a `type-name-scopes` glob is a scope of its own, so a repository whose subpackages ship independently can reuse a name such as `InputData` in each.

## Suppress a finding

Use the narrowest directive that carries a durable reason:

```python
value = parse(raw)  # style: ignore[RS010]

# style: ignore-block[RS012]
def parse_bundle(raw: str) -> Bundle:
    ...

# style: ignore-file[RS066]
```

Omit the brackets to suppress every rule in the directive's scope. A block directive covers the next Python, Java, or TypeScript statement, including its decorators or annotations and its body, or the next YAML folded scalar. TypeScript statements are found by their braces and semicolons rather than parsed, so write the semicolons, as Prettier does, and use a line directive where the block covers the wrong lines. In other file types the directive falls back to its own line.

## Fix safe findings

```bash
repostyle --fix .
```

In TypeScript, `--fix` edits only a comment that starts its own line, and only in a file whose brackets, strings, and templates all close as repostyle reads them. repostyle does not parse TypeScript, so this keeps a construct it misreads from becoming an edit to code; the finding is still reported.

A file that holds a line break other than a newline, such as a form feed or a Unicode line separator, is left alone.

The fixer supports these rules:

| Rule | Rewrite |
| -- | -- |
| RS005 | Converts double-backtick code spans to single backticks. |
| RS009 | Refills prose at its existing hanging indent. |
| RS030 | Adds terminal punctuation. |
| RS049 | Restores canonical acronym casing. |
| RS050 | Uses the current Google Cloud term. |
| RS054 | Uses the spaced `--` sentence dash, or `—` in Javadoc and JSDoc. |
| RS058 | Uses the canonical docstring section header. |
| RS061 | Collapses double spaces after sentence-ending punctuation. |
| RS072 | Refills prose split across adjacent string literals, keeping the string's value. |
| RS081 | Annotates public module-level constants with `Final` and adds a runtime import. |

RS009 skips code fences, doctests, tables, preformatted lines, YAML literal scalars, expressions, and suppressed prose. It can reflow a YAML folded scalar when that scalar reads as prose and ends in terminal punctuation.

## Set the worker count

```bash
repostyle --jobs 4 .
```

The `repostyle` command, and `python -m repostyle.cli`, lints files in up to one worker process per CPU. With four or more workers, each project's whole-package rules are queued ahead of the files as two tasks that each read the whole project, so the workers that take them run them while the others start linting files; with fewer workers, the main process runs the whole-package rules while the workers lint. `--jobs N` caps the workers at N, and `--jobs 1` runs the whole-package rules and lints every file in the main process. A call to `repostyle.cli.main` from Python lints in its own process unless its arguments pass `--jobs`, since a worker re-runs the calling script. A batch of fewer than 16 files always lints in the main process, since starting workers would cost more than it saves. The findings, their order, and the exit code do not depend on the worker count. Workers run under the caller's warning filters, so a `SyntaxWarning` that Python raises while parsing a linted file can print more than once with workers, once for each group of whole-package rules and once more for the file itself. Under context-aware warnings (`-X context_aware_warnings`, the default on free-threaded builds), or with a filter whose warning category a new process cannot import, such as one defined in `__main__`, every file lints in the main process. `--fix` always fixes and lints the files one at a time in the main process, in order, after the whole-package rules finish, since a rule can read another file the fix rewrites.

## Explain findings

```bash
repostyle explain RS010
repostyle explain --all
```

The card expands the short finding into its contract, rationale, examples, and references. Use `--no-explain-hint` to hide the pointer printed after findings.
