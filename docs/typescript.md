# TypeScript guide

Conventions for TypeScript and React code. They follow the [Google TypeScript Style Guide](https://google.github.io/styleguide/tsguide.html) and the house Python style, and this page wins where they differ. Each repository decides where files go and what they are called.

A convention marked **oxlint** fails lint in a repository that extends [`oxlint-base.json`](https://github.com/gradienthealth/repostyle/blob/main/docs/gates.md#extend-the-oxlint-base). Reviewers check the rest, with help from repostyle where a repository [enables it for TypeScript](https://github.com/gradienthealth/repostyle/blob/main/docs/rules.md#typescript-coverage). Prettier handles formatting.

## Doc comments

- Document an export whose name and types leave something unsaid: a unit, a side effect, a failure, or a constraint. Skip a comment that would restate the signature.
- Write the comment as `/** */`, which editors show at the call site. They ignore `//`, so use that for notes about the implementation.
- Open with a third-person verb: "Returns the visible boxes.", not "Return the visible boxes."
- Describe what the code does now. History belongs in the commit message.
- Add `@param` only for a parameter that needs explaining, written `@param name - Description.` (the hyphen is **oxlint**). Leave types out of tags, since the signature has them.
- Document a prop or field beside its declaration, not in the component's or type's comment.

```ts
/**
 * Returns the boxes that touch `side`, nearest first.
 *
 * @param tolerance - Distance in image pixels that still counts as touching.
 */
export function boxesTouchingEdge(
  boxes: readonly Box[],
  side: EdgeSide,
  tolerance: number,
): Box[] {
```

## Other comments

- Write a to-do as `TODO(PROC-123): message`, and always name a ticket.
- Split a file or name a function instead of adding a `// -----` divider.
- Put a comment in an empty `catch` and a description after every `@ts-expect-error` (**oxlint**). Give the reason in each; reviewers check it.

## Names

- Use `camelCase` for values and functions, `PascalCase` for types and components, and `CONSTANT_CASE` for module-level constants.
- Treat an acronym as a word: `parseSseLines` and `userId`, not `parseSSELines` and `userID`. A DICOM attribute keeps the standard's spelling, as in `studyInstanceUID` and `patientID`.
- Spell words out: `index`, `message`, and `response`, not `idx`, `msg`, and `resp`. Common short names stay: `props`, `ref`, `x` and `y`, and `e` for an event in a short handler.
- Put the unit in a number's name: `POLL_INTERVAL_MS`, not `POLL_INTERVAL`.
- Name a function that returns a boolean as a question or a statement: `isLocked`, `hasEdits`, `boxTouchesEdge`. React state and props may use plain adjectives such as `open` and `loading`.
- Use `fetch` for a remote call that can fail, and `get` for a cheap local lookup. `build` assembles a value in memory, and `create` may write or register something.
- Name an event prop `onSave` and the function that handles it `handleSave`.

## Functions and modules

- Take an options object instead of a positional boolean or more than five parameters (the limit of five is **oxlint**). `openQueue(name, { reload: true })` shows what `true` means, and `openQueue(name, true)` does not.
- Declare a named module-level function with `function`. Use arrow functions for callbacks and nested functions.
- Export by name. Use a default export only where a framework or tool requires one, such as a Next.js page or a Vite config.
- Put a module's main exports near the top and its private helpers below them. Declare a constant before the code that reads it at load time.
- Keep a function's complexity at or below 15 and a module at or below 500 code lines, or 800 for tests (**oxlint**).

## React

- Compute a value during render when props and state determine it. Use an effect only to synchronize with something outside React, and an event handler to respond to a user action.
- Follow the rules of hooks and list exactly the reactive values an effect reads in its dependency array (**oxlint**).

## Types

- Do not write `any` (**oxlint**). Use `unknown` and narrow it.
- Validate data from a server, storage, or a URL where it enters the program. An `as` assertion checks nothing at run time.
- Check for a missing value instead of asserting with `!` (**oxlint**, outside tests).
- Mark type-only imports with `type` (**oxlint**).
- Use `interface` for an object's shape, and `type` for unions, tuples, and mapped types.
- Model mutually exclusive states as a discriminated union rather than several booleans or optional fields.
- Take `readonly` arrays as parameters, and return a new value instead of changing an argument.

## Tests

- Name a test for the behavior it checks, as a present-tense phrase: `it("closes the dialog after a successful upload")`. Leave out "should", "correctly", and "properly" (**oxlint**, in Vitest tests).
- Name `describe` for the function, component, or state under test.
- Keep assertions out of branches and `catch` blocks, where they can be skipped (**oxlint**, in Vitest tests). For a union, match the whole shape: `expect(hit).toMatchObject({ kind: "resize", handle: "se" })`.
- Prefer a fake passed in as an argument to `vi.mock`. Mock a module only when the code under test gives no other way to replace the dependency. When an API client cannot be passed in, fake the network response with a tool such as MSW.
- Find an element by role, then by label or text. Use a test ID only when the element has none of these.
- Wait for a condition, not a fixed delay. In Playwright, `await expect(dialog).toBeVisible()` retries. In Testing Library, use `await screen.findByRole("dialog")`, or `waitFor` around an assertion that must become true.
- To check that nothing happens, use fake timers, or wait for a later event that the unwanted one would have preceded.
