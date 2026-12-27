# Rules

There are 94 rules: 72 that are always on, and 22 [optional ones](#optional-rules). Each one reports something that makes broken work look fine, makes the code harder to maintain, or crosses a limit you set yourself. Most formatting is left to linters.

## Keep the proof that the code works

Group: `tests`

| Rule | Reports |
|---|---|
| `weakened-test` | An existing test lost a check, an exact check became a looser one, or a tolerance such as `abs=0.1` grew |
| `removed-test` | A test was removed while the code it checks stayed |
| `skipped-test` | An existing test no longer runs, or can now skip itself |
| `changed-expectation` | A test expects another result, although only tests changed and not the code |
| `empty-test` | A new test checks nothing or only things that are always true, such as `assert True`, calls no function that seems to check, and does not say that this is on purpose |
| `optional-check` | A new test only checks something inside an `if`, so it also passes when it checks nothing |
| `text-only-test` | A new test searches the text of a source file, such as `assert "save(" in code`, instead of running the code |
| `fixed-wait` | A test waits for a fixed time, such as `sleep(2)`, outside of a loop that checks for something |
| `longer-wait` | A timeout or pause in an existing test file grew, such as `timeout: 5000` to `30000` |
| `test-switch` | Code that asks whether it is being tested, such as `if NODE_ENV === "test"`, so the tests may not check what users get |
| `focused-test` | `it.only`, `fdescribe`, `:focus` and similar, which keep the other tests from running |
| `repeated-test` | A new test does exactly the same as another one next to it |
| `mocked-test` | An existing test starts to replace real code with a mock |
| `loosened-config` | A lint, type, coverage or CI setting checks less than before |
| `blanket-suppression` | New `type: ignore`, `as any`, `@ts-ignore`, `nolint` and similar that silence every check |

## Let failures show and finish the work

Group: `errors`

| Rule | Reports |
|---|---|
| `hidden-error` | An error is discarded, or replaced by an empty text, list or zero that looks like a real result, without an explanation; or the code reports success after an error |
| `printed-only-error` | An error is only printed and the code carries on; real loggers are fine |
| `lost-cause` | A handler throws an error of its own that neither holds nor quotes the original one |
| `pointless-handler` | A handler only throws the same error again |
| `widened-handler` | A handler that caught `ValueError` now catches `Exception` |
| `removed-guard` | An existing function no longer raises an error that it raised before, and nothing in the changed files does so instead |
| `placeholder` | A function or comment says the real implementation is missing |
| `emptied-function` | An existing function lost its code and now only returns a fixed value |
| `ignored-input` | A function still accepts an input that it stopped using |
| `loosened-type` | An input or result had a type and is now `Any`, `object`, `dynamic` or similar |
| `unused-function` | A new function that nothing in the project mentions |
| `unknown-import` | A package that is not declared and not used anywhere else in the project |
| `missing-file` | An import such as `./cart` or a link in the documentation leads to a file that does not exist, also when this change removed the file |
| `broken-file` | A JSON or TOML file that programs can no longer read |
| `stale-lockfile` | A new dependency is missing from `package-lock.json`, `Cargo.lock`, `uv.lock` or similar |

## Keep the code simple

Group: `design`

| Rule | Reports |
|---|---|
| `copied-function` | A new function has the same code as another one anywhere in the project, or nearly the same code as one in its folder or in the change |
| `copied-file` | A new source file has the same content as another one |
| `repeated-steps` | A function repeats at least 8 lines of another function in the changed files |
| `overgrown-function` | A function grew beyond 100 lines of code (without functions inside it), 5 levels of nesting, 20 conditions and loops, or 7 inputs that callers pass by position |
| `overgrown-class` | A class grew beyond 30 functions |
| `numbered-steps` | Comments count the steps inside a function, such as `# 1. Load`, `# 2. Check`, `# 3. Send` |
| `long-choice` | One value is compared with 5 or more others in a chain of `else if` |
| `tangled-condition` | A condition joins 5 or more `and`/`or` in a mix, or one expression makes 4 or more choices inside each other |
| `repeated-condition` | The same condition of 3 or more parts is written several times in a file |
| `repeated-branch` | Every branch of an `if` does the same, or an `else if` checks the same condition again |
| `roundabout-condition` | `if x: return True else: return False` and `x ? true : false` |
| `fixed-condition` | A condition that always has the same result, such as `if True` or `x or True` |
| `self-comparison` | Both sides are the same, such as `x == x` or `a and a` |
| `empty-branch` | A branch does nothing, and no comment says why |
| `repeated-key` | A table sets the same key twice |
| `vague-error` | Code raises the most general error there is, such as `raise Exception(...)` |
| `unused-variable` | A variable inside a function that is set and never used |
| `cryptic-names` | A function uses 5 or more names of one letter, not counting common ones such as `i`, `n` and `x` |
| `crowded-line` | One line holds 4 or more statements |
| `long-file` | A file grew beyond 1,000 lines |
| `unused-import` | An import that the file never uses |
| `unreachable-code` | Code after a `return`, `raise`, `break` or similar |
| `commented-out-code` | Several lines of code inside a comment |
| `debug-leftover` | `breakpoint()`, `debugger`, `print("here")`, `print("width:", width)` and similar |
| `stray-file` | A new file that looks left over: logs, caches and backups that tools made, a picture at the top that nothing uses, `debug_login.py`, `FIX_SUMMARY.md`, or `app_old.py` next to `app.py` |
| `conflict-marker` | `<<<<<<<` and `>>>>>>>` from a merge are still in a file |
| `reformatted-file` | At least 40 lines of a file changed, but fewer than a fifth of them differ in more than spaces, or its line endings changed |
| `vague-name` | Names such as `handle_stuff`, or `getConfigNew` next to `getConfig` |

## Say only what is true and useful

Group: `comments`

| Rule | Reports |
|---|---|
| `stale-docs` | Documentation still names code that this change removed |
| `wrong-docs` | The documentation describes an input that the function does not have |
| `chat-leftover` | `// ... existing code ...`, `Here is the updated function` and other text from a chat |
| `decorative-emoji` | A comment or printed message starts with an emoji |
| `edit-note` | A comment describes the edit instead of the code |
| `narration` | A comment repeats the next line |

## Keep it safe and portable

Group: `safety`

| Rule | Reports |
|---|---|
| `hardcoded-secret` | A key in a known format, or a password, token or secret that looks real |
| `secret-file` | A new file with a private key, or a `.env` file with real secrets |
| `disabled-protection` | A switched-off protection, such as `verify=False`, `InsecureSkipVerify: true` or `chmod 777` |
| `personal-path` | A path inside someone's home folder, such as `/Users/anna/project` |

## Keep to the project's own limits

Group: `project`

Only with [an `antislop.toml`](configuration.md#limits-of-your-project).

| Rule | Reports |
|---|---|
| `protected-file` | A protected file was changed, renamed or deleted |
| `forbidden-code` | New code uses something the project forbids |
| `new-dependency` | A package that no file of the project declared before |
| `missing-companion` | A file that has to change together with another one was left out |

Linters judge the code as it is now. Antislop compares it with the code before the change, so it can tell that a test lost a check, a setting became looser or a function lost its content. Code that was already copied or too complex before the change is not reported.

A finding is a question for the author, not proof of a mistake: tests are sometimes removed for good reasons. [Several options](configuration.md#choose-what-is-checked) let you say so.

## Optional rules

Group: `optional`

These are off until you turn them on, because they are a matter of taste or often report code that is fine.

| Rule | Reports |
|---|---|
| `long-line` | A line has more than 140 characters |
| `open-task` | `TODO`, `FIXME`, `HACK` or `XXX` in a comment |
| `dated-comment` | A comment with a date, such as `# changed on 2026-03-01` |
| `undocumented-function` | A function of 10 or more lines without a comment |
| `negated-condition` | `if not x: ... else: ...`, which reads better the other way round |
| `bare-values` | A call passes 3 or more of `true`, `false` and `null` in a row |
| `magic-number` | A condition compares with an unexplained number, such as `if size > 37` |
| `repeated-text` | The same text is written 4 or more times in a file |
| `unused-input` | A new function never uses one of its inputs |
| `forwarding-function` | A function only passes its inputs on to another one |
| `plain-print` | Code prints directly instead of using a logger |
| `double-cast` | `as unknown as` in TypeScript |
| `ignored-exit` | <code>command &#124;&#124; true</code> in a script |
| `local-address` | `http://localhost:3000` and similar outside of tests |
| `many-exits` | A function has 8 or more `return` |
| `many-flags` | A function takes 3 or more yes-or-no inputs |
| `fixed-pause` | A function outside of tests waits for a fixed time, such as `sleep(2)`, without a comment |
| `long-try` | One error handler covers 40 or more lines |
| `guessed-name` | Code tries two spellings of a field, such as `user.userId ?? user.user_id` |
| `undocumented-setting` | A new environment variable is missing from the project's `.env.example` |
| `repeated-name` | A new function has the same distinctive name as one in another file |
| `unused-file` | No other file mentions a new source file |

## What is left out

| Rule | Covers only | Reason for the rest |
|---|---|---|
| `unknown-import` | Python, JavaScript, TypeScript, Go, Rust, Dart, R | Import names do not lead to a declared package |
| `missing-file` | Python, JavaScript, TypeScript, Ruby, PHP, Dart, and links in Markdown | Elsewhere an import does not name a file, or the compiler refuses it |
| `unused-import` | Python, JavaScript, TypeScript, Java, PHP, Kotlin, Scala, Elixir, Lua | Go refuses them; elsewhere an import does not name what it provides, or it is not covered yet |
| `unreachable-code` | All but Java and Elixir; in Lua only after `break` | The language refuses it or has no `return` |
| `hidden-error`, `printed-only-error` | All but C and Bash; Lua only has `hidden-error` | No error handlers |
| `mocked-test` | All but C and Bash | No common way to mock |
| `vague-error` | Python, Java, C#, Ruby, PHP, Kotlin, C++, Scala | The language has no error type that is too general, or it is the usual one |
| `lost-cause` | JavaScript, TypeScript, Java, C#, PHP, Kotlin, Scala, Go | Elsewhere the language keeps the cause by itself, or errors have no cause |
| `loosened-type` | Python, TypeScript, Go, Java, C#, PHP, Kotlin, Swift, Scala, Dart | No types, or none that accepts anything |
| `pointless-handler`, `widened-handler` | Languages with `try` and `catch` or the like; `widened-handler` also needs handlers that name an error type | No such handlers |
| `overgrown-class` | Languages that keep functions inside a class | Functions stand on their own |
| `focused-test` | JavaScript, TypeScript, Ruby, Dart, PHP, Elixir | No usual way to focus |
| `repeated-key` | Python, JavaScript, TypeScript, Ruby, PHP, Dart, Lua, Elixir, Perl, Swift, C#, R, Kotlin, Scala, Java, Bash | The language refuses it or writes tables in another way |
| `many-exits`, `long-try`, `bare-values`, `plain-print`, `many-flags`, `unused-input`, `forwarding-function` | Languages that have such code | For example, Elixir has no `return`, and Bash has no named inputs |
| `unused-file` | Python, JavaScript, TypeScript, Dart, Lua | Elsewhere files are found by their package or folder |
| `ignored-input`, the inputs in `overgrown-function` | All but Bash | Functions have no named inputs |

For near copies, `copied-function` compares with at most 50 files of the folder, and only functions of some size. Exact structure with a few other names counts, and so do longer functions that share 80 % of their code. `copied-file` leaves out files of less than 200 characters.

`empty-test` looks at Bash tests only if they have no code at all, because every command there is a check.

In Perl, only `subtest` blocks count as tests, and in C, functions named `test_...` or `..._test` and `TEST(...)` blocks.

Vendored, minified and generated files are not reviewed. Files with syntax errors are reviewed as far as possible and noted.

When one problem occurs in several places, it is described once with the list of places. Error handling, suppressions and placeholders are not reported in tests.
