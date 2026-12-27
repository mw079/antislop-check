# Antislop

[![PyPI](https://img.shields.io/pypi/v/antislop-check)](https://pypi.org/project/antislop-check/)
[![Python](https://img.shields.io/pypi/pyversions/antislop-check)](https://pypi.org/project/antislop-check/)
[![CI](https://github.com/mw079/antislop-check/actions/workflows/ci.yml/badge.svg)](https://github.com/mw079/antislop-check/actions/workflows/ci.yml)
![License: MIT](https://img.shields.io/badge/license-MIT-blue)

**A code reviewer for the shortcuts that coding agents take: weakened tests, hidden errors, invented packages, copied code and unfinished work.**

Antislop compares the code before and after a Git change and reports what got worse. It supports 20 languages and works for code written by agents and by people.

```console
$ antislop
shop/prices.py:4  unknown-import  fastretry is not declared, and nothing else in the project uses it
  Confirm that the package exists and is needed, then declare it, or use what the project has.
shop/prices.py:11  hidden-error  This handler replaces the error with an empty result
  Handle the error, let it propagate, or catch only the expected one and say why it is safe.
tests/test_prices.py:4  weakened-test  test_load_prices now checks less than: assert prices == {"tea": 3, "milk": 2}
  Restore the check and fix the code it tests.
3 findings in 2 changed files (uncommitted changes)
```

- **Deterministic.** It uses 94 fixed rules, no language model and no network. The same change always gives the same result.
- **Safe.** It reads your code and never runs it.
- **Focused on the change.** Existing problems are not reported, so you can add it to any project.
- **Made for agents.** One command connects it to Claude Code, Codex and Cursor, which are then asked to fix what it finds.

## Installation

```sh
pip install antislop-check
```

This installs the command `antislop`. It requires Python 3.11 or newer and Git. `uv tool install` and `pipx install` work too, and `uvx antislop-check` runs it without installing it.

On Windows for ARM, use the x64 version of Python, because one dependency has no ARM build.

## Usage

Run it anywhere in a Git repository:

```sh
antislop                  # uncommitted changes, including new files
antislop --staged         # what is about to be committed
antislop --base main      # everything since the branch left main, committed or not
antislop src/ app.py      # only report findings in these places
antislop --rules          # list all rules
```

The exit status is 0 if there are no findings, 1 if there are, and 2 if the review could not run. Use `-o json` for machine-readable output and `--exit-zero` to report findings without failing.

## Rules

72 rules are always on, and 22 are optional.

| Group | Reports, for example |
|---|---|
| `tests` | Tests that were removed, skipped or check less than before |
| `errors` | Discarded errors, missing implementations, undeclared packages |
| `design` | Copied code, functions that grew too long or complex, unused code |
| `comments` | Outdated documentation, text left over from a chat, comments that repeat the code |
| `safety` | Hardcoded secrets, disabled protections, personal file paths |
| `project` | Violations of limits your project sets, such as protected files |
| `optional` | Matters of taste, such as unexplained numbers and long lines |

See [all rules](https://github.com/mw079/antislop-check/blob/main/docs/rules.md) for details and differences between languages.

**Supported languages:** Python, JavaScript, TypeScript, Go, Java, Rust, C#, Ruby, PHP, Kotlin, Swift, C, C++, Scala, Dart, Elixir, Lua, R, Bash and Perl.

A finding is not always a mistake. If the code is intended, allow it with a comment that gives the reason:

```python
raise Exception("stop")  # antislop: allow vague-error - the plugin host only catches this type
```

## Integrations

### Coding agents

```sh
antislop init
```

This adds instructions to `AGENTS.md` and hooks for Claude Code, Codex and Cursor. The hooks review each edit, and the whole change before the agent finishes. Your other settings are kept.

### pre-commit

Add this to `.pre-commit-config.yaml`:

```yaml
repos:
  - repo: https://github.com/mw079/antislop-check
    rev: v0.0.1
    hooks:
      - id: antislop
```

See [integrations](https://github.com/mw079/antislop-check/blob/main/docs/integrations.md) for GitHub Actions, the Python API and more agent options.

## Configuration

No configuration is needed. To choose rules or set limits for your project, add an `antislop.toml` at the top of the repository:

```toml
[rules]
on = ["magic-number"]             # an optional rule
off = ["narration"]

[[protect]]                       # existing files that must stay as they are
files = ["migrations/"]
reason = "Migrations have already run in production."
```

A change cannot loosen its own review: the settings from before the change still apply. See [configuration](https://github.com/mw079/antislop-check/blob/main/docs/configuration.md) for all settings.

## Antislop and linters

A linter looks at the code as it is now. Antislop also knows how it was before, so it can tell that a test checks less, a setting became looser or a function lost its content. It complements your linter and does not replace it.

## Contributing

Contributions are welcome, especially reports of false alarms. See the [contributing guide](https://github.com/mw079/antislop-check/blob/main/CONTRIBUTING.md).

## License

Antislop is released under the MIT License.
