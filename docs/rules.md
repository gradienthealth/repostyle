# Rule reference

`repostyle` ships 87 rules. Every rule has an `RSnnn` id and a default severity. Errors describe mechanical defects; warnings identify review points or newer checks whose false-positive rate still needs observation.

A Python file that does not parse gets one `parse-error` finding, and the rules that read its syntax tree skip it. The finding is an error, and no config, suppression, or baseline silences it.

Run `repostyle explain RSnnn` for a rule's full contract, rationale, examples, and references. The check-function docstring under `src/repostyle/rules/` is the canonical implementation specification.

## Naming

| Rule | Default | Check |
| -- | -- | -- |
| RS001 | error | Keep known acronyms uppercase in CapWords names. |
| RS010 | error | Spell out known abbreviations in introduced names. |
| RS011 | error | Name a class for its responsibility, not a vague role. |
| RS024 | warning | Express booleans positively instead of embedding `not` or `no`. |
| RS025 | error | Reserve `make_` for test fixtures. |
| RS026 | warning | Prefix boolean names with `is`, `has`, `can`, or `should`. |
| RS028 | error | Use `exc`, `exc2`, or a descriptive exception alias. |
| RS044 | warning | Name a boolean-returning function as a question. |
| RS051 | warning | Give Google Cloud resource-collection string parameters an `_id` suffix. |
| RS075 | warning | Define each public class or type alias name once per package. |
| RS086 | warning | Define each enum or type alias body once per package, whatever its name. |

## Documentation

| Rule | Default | Check |
| -- | -- | -- |
| RS004 | error | Document dataclass fields beside the fields, not in `Attributes:`. |
| RS018 | warning | Document a non-trivial public callable's contract. |
| RS020 | warning | Replace a definition's summary comment with a docstring. |
| RS021 | warning | Replace a dataclass field's explanatory comment with a field docstring. |
| RS023 | error | Open a docstring with the contract, not filler. |
| RS031 | warning | Put per-argument detail in `Args:`. |
| RS032 | warning | Put return-value detail in `Returns:`. |
| RS034 | warning | Open summaries descriptively, not imperatively. |
| RS041 | warning | Put exception detail in `Raises:`. |
| RS043 | warning | List exceptions that the body raises outright. |
| RS047 | warning | Capitalize Google-section entry descriptions. |
| RS056 | warning | Use only recognized Google docstring sections. |
| RS057 | warning | Keep docstring sections in canonical order. |
| RS058 | warning | Use canonical section names such as `Args:` and `Returns:`. |
| RS059 | warning | Use at most one section from each section family. |
| RS068 | warning | Document a record field beside the field, not in the class docstring. |
| RS069 | warning | Give each Java record component an `@param` tag in the record's Javadoc. |

## Prose and comments

These rules inspect docstrings and comments. Comment checks also cover TOML, YAML, and shell files, and `//` comments in Java and TypeScript files when a repository enables the language, unless the rule says otherwise.

| Rule | Default | Check |
| -- | -- | -- |
| RS005 | error | Use single backticks for code spans. |
| RS009 | error | Fill prose paragraphs to 79 columns. |
| RS022 | error | Format special comments as `TAG(TICKET): message`. |
| RS030 | warning | End each prose unit with terminal punctuation. |
| RS035 | warning | Keep a docstring summary within 79 columns. |
| RS036 | warning | Backtick code names referenced in docstrings. |
| RS037 | warning | End code spans on a word boundary. |
| RS038 | warning | Indent a wrapped tag comment past its tag. |
| RS039 | warning | Backtick sibling code tokens consistently. |
| RS045 | warning | Describe the present contract, not edit history. |
| RS049 | warning | Preserve canonical acronym casing in prose. |
| RS050 | warning | Use current Google Cloud product and brand names. |
| RS053 | warning | Sentence-case multi-sentence bullet items. |
| RS054 | warning | Use the spaced `--` sentence dash. |
| RS055 | warning | Replace banner comments with structure. |
| RS061 | warning | Use one space after sentence-ending punctuation. |
| RS067 | error | Put each numbered list item on its own line. |
| RS072 | warning | Fill prose split across adjacent Python string literals to 79 columns. |

## Tests

| Rule | Default | Check |
| -- | -- | -- |
| RS002 | error | Name unit tests `test_StateUnderTest_ExpectedBehavior`. |
| RS003 | error | Use fakes instead of `unittest.mock` or `mock`. |
| RS013 | error | Keep a test's asserted path straight-line. |
| RS014 | error | Do not sleep in tests. |
| RS015 | warning | Review tests that construct more than three mocks. |
| RS016 | warning | Assert state, not only call choreography. |
| RS060 | warning | Do not restate literals read from one repository file. |
| RS062 | warning | Review test modules over their configured code-line limit. |
| RS063 | warning | Consolidate matching substantial helpers across test files. |
| RS064 | warning | Parametrize scalar cases that share one named contract and structure. |
| RS065 | warning | Consolidate repeated call-bearing test setup. |
| RS071 | warning | Assert with the repository's one Java assertion library. |

## Structure and imports

| Rule | Default | Check |
| -- | -- | -- |
| RS006 | error | Keep implementation out of port modules. |
| RS012 | warning | Keep cognitive complexity at or below 15. |
| RS017 | error | Honor configured import-layer bans. |
| RS019 | warning | Order members by dependency, then alphabetically. |
| RS027 | warning | Take at most five positional parameters. |
| RS029 | warning | Make package-internal names private. |
| RS040 | warning | Name types nested deeper than two generic levels. |
| RS042 | error | Define `__eq__` and `__hash__` as a pair. |
| RS046 | warning | Iterate a sequence directly when an index adds no value. |
| RS048 | warning | Import another package through its public surface. |
| RS052 | warning | Keep an exception tuple within one failure family. |
| RS070 | warning | Explain an empty Java `catch` block in a comment inside it. |
| RS066 | warning | Review source modules over their configured code-line limit. |
| RS073 | warning | Accept a collaborator instead of building it from forwarded parameters. |
| RS074 | warning | Build a class once instead of from the same settings in two modules. |
| RS077 | warning | Delete production names that only tests reference. |
| RS078 | warning | Return a new value or keep state on a class instead of mutating arguments or enclosing locals. |
| RS080 | warning | Use read-only container types for public returns and frozen dataclass fields. |
| RS081 | warning | Annotate public module-level constants with `Final`. |
| RS082 | warning | Remove unused parameters or prefix them with `_` instead of discarding them with a leading `del`. |
| RS083 | warning | Import standard-library modules at module level, not under `if TYPE_CHECKING:`, on Python 3.14 or later. |
| RS084 | warning | Declare an application `Protocol` in a port module. |
| RS085 | warning | Group a package's direct modules into subpackages once they exceed the configured limit. |
| RS087 | warning | Drop `from __future__ import annotations` on Python 3.14 or later. |

Run the repository's formatter and import sorter after `repostyle --fix` for RS081: adding `: Final` can push a line past the wrap width, and an inserted `from typing import Final` is left for the sorter to place.

## Values and files

| Rule | Default | Check |
| -- | -- | -- |
| RS007 | error | Represent module-level durations with `timedelta`. |
| RS008 | error | Do not attach tracebacks to PHI-safe logger calls. |
| RS033 | warning | Follow configured filename extension and casing conventions. |
| RS076 | warning | Hash an ordered list of values, not a mapping keyed by attribute names. |
| RS079 | warning | Pass or compare a record directly instead of unpacking every field into a tuple. |

## Scope-dependent rules

Most rules are safe in any repository. Three assume a project layout:

| Rule | Assumption | Configuration |
| -- | -- | -- |
| RS002 | Unit tests live under `tests/unit/`. | `test-naming-globs` |
| RS003 | Fakes live under `tests/fakes/`. | Leave the rule disabled if the convention does not apply. |
| RS006 | Ports live under `application/ports/`. | `port-path-globs` |

RS017 stays inert until `[tool.repostyle.banned-imports]` defines a ban.

## Java coverage

A repository that lists `java` under `languages` gets these rules on its Java sources:

- **Every comment rule** reads `//` comments, filling to google-java-format's 100 columns rather than 79.
- **RS023, RS030, RS034, RS045, RS049, RS050, RS054, and RS061** read Javadoc the way they read a docstring. A `{@code}` or `{@link}` tag counts as a code span, and a `<pre>` block holds no prose. RS054's Javadoc dash is the spaced em dash `—`, since Javadoc renders as HTML and `--` would show as two hyphens; `//` comments keep the house `--`.
- **RS030 and RS047** hold Javadoc block tags to the JDK convention. An `@param`, `@return`, `@throws`, or `@deprecated` description is a lowercase phrase with no period. Once any tag in a comment runs to more than one sentence, every tag in it ends with a period. RS047 flags a description opening on a capitalized article or similar sentence opener, and `--fix` repunctuates for RS030.
- **RS033** exempts a Java file, whose name is its class.
- **RS001, RS007, RS010, RS011, RS012, RS018, RS027, and RS031** have Java implementations that follow Java's conventions. RS001 writes an acronym as a word (`DicomScp`, not `DICOMScp`), as Google Java style does, rather than in capitals. RS007 asks for a `java.time.Duration` constant. RS012 and RS018 score a method body's cognitive complexity, and RS018 asks for Javadoc on a non-private method that is complex. RS027 counts every parameter, since Java has no keyword parameters. RS031 moves a parameter described in Javadoc prose into its `@param` tag.
- **RS002, RS003, RS013, and RS014** hold a JUnit 5 test to the Python test contracts. A test is named `stateUnderTest_expectedBehavior`, imports no mock library, keeps its assertions out of control flow, and does not sleep. A test is a method a JUnit test annotation marks, in a file under `src/test/` or named for the `Test`, `Tests`, or `IT` suffix. A try-with-resources block, like a Python `with`, is not control flow.
- **RS069, RS070, and RS071** apply to Java alone. A documented record tags each component with `@param`, an empty `catch` block gives the reason it ignores the exception, and every test asserts with one library, Truth unless `assertion-library` names another.

The other rules read Python syntax and do not read Java.

## TypeScript coverage

A repository that lists `typescript` under `languages` gets these rules on its TypeScript and TSX sources. They cover the prose that oxlint does not read; [the TypeScript guide](typescript.md) covers the rest.

- **RS009, RS022, RS030, RS037, RS038, RS045, RS049, RS050, RS053, RS054, RS055, and RS061** read `//` comments, filling to Prettier's 80 columns rather than 79. Block comments, including `{/* */}` between JSX elements, are not read. The prose rules skip a run of comments with a line that looks like commented-out code, in Java as well. The match is by pattern, so check a `--fix` diff that touches one. RS022 and RS055 still read those runs.

- **RS023, RS030, RS034, RS045, RS049, RS050, RS054, and RS061** read JSDoc the way they read a docstring. A `{@link}` tag counts as a code span, while fenced code, `#` headings, tables, and block tags such as `@example` that hold no prose are skipped. RS054's JSDoc dash is the spaced em dash `—`, since editors render JSDoc as Markdown; `//` comments keep the house `--`.

- **RS033** exempts a TypeScript file, since each repository chooses its own file names.

- **RS001 and RS010** read the variables, functions, types, and parameters a file declares. RS001 writes an acronym as a word (`userId`, not `userID`), as Google TypeScript style does. A DICOM attribute keyword keeps the standard's spelling: `studyInstanceUID`, `sopInstanceUID`, and `selectedPatientID` pass, while `displaySetUID`, which the standard does not define, is reported. Properties, methods, and imports are skipped, since an API or a library may have fixed them. repostyle does not parse TypeScript, so it misses some names, such as the second one in `const a = 1, b = 2`.

- **RS030 and RS047** also hold a JSDoc `@param`, `@returns`, or similar description to a full sentence: a capital and closing punctuation.

- **RS020** asks for `/** */` in place of a `//` comment directly above an exported declaration, since editors show only `/** */` where the export is used.

- **RS014** rejects `page.waitForTimeout(...)` and an awaited `setTimeout` promise in a file named `*.test.*` or `*.spec.*` or under a `__tests__` directory.

RS009 does not fill JSDoc, and `--fix` does not repair these TypeScript-only findings.

## Severity

Under the defaults, 20 rules hard-fail and the other 67 report warnings. Those 20 are the mechanical rules:

```text
RS001 RS002 RS003 RS004 RS005 RS006 RS007 RS008 RS009 RS010
RS011 RS013 RS014 RS017 RS022 RS023 RS025 RS028 RS042
RS067
```

A warning does not fail a run unless the repository promotes it with `error` or `warnings-as-errors`. A tolerated run prints its warning count to stderr.

## Ruff overlap

RS027 mirrors ruff's preview-gated `PLR0917`. Remove RS027 when that rule becomes stable and the shared ruff base can select it without enabling preview globally.

RS042 includes ruff's preview-gated `PLW1641` and also checks the reverse case, `__hash__` without `__eq__`. When `PLW1641` becomes stable, ruff can own its half while repostyle retains the reverse check.
