# Lint gate suite

The repository distributes three related layers:

- `ruff-base.toml` defines the shared ruff rule and formatter baseline.
- `oxlint-base.json` defines the shared oxlint rules for React and TypeScript.
- The `repostyle-*` hooks and `repostyle[gates]` extra pin third-party tools at one version for every consuming repository.

## Extend the ruff base

```toml
[tool.ruff]
extend = "path/to/ruff-base.toml"
target-version = "py311"
```

Keep only repository-specific settings, such as the Python target and per-file ignores, in the consuming repository.

## Extend the oxlint base

Copy `oxlint-base.json` to the repository root. Copy `docs/typescript.md` too if the repository should carry the guide. Then add the repository to the `STYLE_SYNC_REPOS` variable. The sync workflow always writes `ruff-base.toml`, and updates the other shared files only where the repository already has a copy.

Extend the base from the web package's `.oxlintrc.json`:

```json
{
  "extends": ["../oxlint-base.json"]
}
```

Pin oxlint to 1.97 or later. The base turns on whole rule categories, so an upgrade can add new findings.

The base enforces the conventions marked **oxlint** in the [TypeScript guide](typescript.md). Configure these in the consuming repository, because they depend on its paths, framework, or test setup:

- Import boundaries, through `eslint/no-restricted-imports`.
- `react/only-export-components`, which suits Vite but conflicts with the exports a Next.js page needs.
- Exemptions for generated code, such as shadcn components in `components/ui/`.
- `react/rules-of-hooks` turned off for Playwright fixture files, whose `use` callback it mistakes for a hook.
- `import/no-default-export`, for a repository whose framework does not require default exports.
- `vitest/no-restricted-vi-methods` with `mock` and `doMock`, for a repository that tests with fakes.

List the files that already exceed `complexity`, `max-lines`, or `max-params` in an override that turns that one rule off, so new files meet the limit:

```json
{
  "overrides": [
    { "files": ["src/App.tsx"], "rules": { "eslint/max-lines": "off" } }
  ]
}
```

Remove a file from the list once it meets the limit.

Where a loop must await each step in order, suppress `no-await-in-loop` on that line and give the reason. The base already allows it in `.spec` files, where Playwright steps run in order. `complexity` counts branches (cyclomatic complexity), so its scores differ from RS012's cognitive complexity.

## Pair Java with its build-tool gates

`repostyle` reads Java only for what a compiler plugin cannot judge: prose, naming conventions, durations, test discipline, and the reason behind an empty `catch`. The mechanical layer belongs to the tools that already run in a Maven or Gradle build:

| Tool | Owns |
| -- | -- |
| google-java-format, through Spotless | Layout, import order, and Javadoc wrapping to 100 columns |
| Error Prone | Javadoc tag validity: `MissingSummary`, `InvalidParam`, `InvalidThrows`, `EmptyBlockTag`, `InvalidInlineTag`, `AlmostJavadoc`; and `MissingOverride` and `EqualsHashCode` |
| Checkstyle | Javadoc layout: `JavadocParagraph`, `AtclauseOrder`, `NonEmptyAtclauseDescription`, `SummaryJavadoc`; and `IllegalCatch` and `OverloadMethodsDeclarationOrder` |

Promote the Error Prone Javadoc checks to errors with `-Xep:MissingSummary:ERROR` and its siblings, so a summary-free comment fails the build rather than warning. Leave Checkstyle's `AbbreviationAsWordInName` off, since RS001 already enforces the same acronym convention.

## Use exported pre-commit hooks

```yaml
repos:
  - repo: https://github.com/gradienthealth/repostyle
    rev: repostyle-vX.Y.Z
    hooks:
      - id: repostyle
      - id: repostyle-bandit
      - id: repostyle-vulture
      - id: repostyle-deptry
      - id: repostyle-codespell
      - id: repostyle-shellcheck
      - id: repostyle-shfmt
```

One `rev` update moves the complete suite. Python tools read their own tables from the consuming repository's `pyproject.toml`:

```toml
[tool.bandit]
exclude_dirs = ["tests"]

[tool.vulture]
paths = ["src", "vulture_whitelist.py"]
min_confidence = 80
ignore_decorators = ["@pytest.fixture", "@pytest.mark.parametrize"]
ignore_names = ["model_config", "exc_type", "exc_val", "exc_tb"]

[tool.deptry]
known_first_party = ["your_package"]

[tool.codespell]
skip = "uv.lock,*.svg,.git"
ignore-words-list = "datas,ehr,fo,hist"
```

Shellcheck reads `.shellcheckrc`. The exported shfmt hook runs `shfmt -d -i 2 -ci`; a repository can override the indentation with later hook arguments.

## Use the package extra

A repository that already installs its lint environment can use the same pins without exported hooks:

```toml
[dependency-groups]
lint = ["repostyle[gates]>=X.Y.Z"]
```

Keep local pre-commit hooks that run each tool through that environment. Give shfmt the same `-d -i 2 -ci` arguments if the repository wants the house default.

## Keep environment-dependent gates local

The suite does not export mypy, pyright, or pip-audit. Type checkers need the consuming project's installed dependencies, and pip-audit needs its resolved dependency graph. Run those tools in the consuming repository's environment.

Pydoclint also stays consumer-side when a project wants signature-to-docstring validation; ruff and repostyle enforce the docstring form but do not compare every section with a callable's signature.

## Configure local type checkers

Consuming repositories running mypy or pyright should enable these settings in `pyproject.toml`:

```toml
[tool.mypy]
enable_error_code = ["explicit-override", "exhaustive-match", "redundant-expr"]

[tool.pyright]
reportImplicitOverride = "error"
reportCallInDefaultInitializer = "error"
reportUnusedCallResult = "error"
reportImplicitStringConcatenation = "error"
reportImportCycles = "error"
```

- `explicit-override` and `reportImplicitOverride` require `@override` on every overriding method; once it is there, renaming the base method makes the checker report the override that no longer matches.
- `exhaustive-match` catches a `match` missing a case.
- `redundant-expr` catches conditions and expressions whose outcome is already fixed.
- `reportCallInDefaultInitializer` catches default arguments that evaluate a call once at definition time.
- `reportUnusedCallResult` makes a discarded return value explicit (`_ = call()`) or makes a command return `None`.
- `reportImplicitStringConcatenation` catches adjacent string literals silently joined by a missing comma.
- `reportImportCycles` catches circular imports before they break module initialization.
