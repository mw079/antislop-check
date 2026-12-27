# Antislop

[![CI](https://github.com/mw079/antislop-check/actions/workflows/ci.yml/badge.svg)](https://github.com/mw079/antislop-check/actions/workflows/ci.yml)

Catches the shortcuts that coding agents take: weakened tests, hidden errors, invented packages, copied code and unfinished work.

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

Antislop compares the code before and after a Git change. It uses 94 fixed rules and no language model, and it never runs your code.

## Installation

```sh
pip install antislop-check
```

Requires Python 3.11 or newer and Git. On Windows for ARM, use the x64 version of Python.

## Usage

```sh
antislop                  # check uncommitted changes
antislop --staged         # check what is about to be committed
antislop --base main      # check everything since the branch left main
antislop --rules          # list the rules
antislop init             # connect Claude Code, Codex and Cursor
```

If a finding is wrong, allow it with a comment that gives the reason:

```python
raise Exception("stop")  # antislop: allow vague-error - the plugin host only catches this type
```

## Configuration

Optional, in an `antislop.toml` at the top of the repository:

```toml
[rules]                           # `antislop --rules` lists them
on = ["magic-number"]
off = ["narration"]

[[allow]]                         # turn rules off in some files
rules = ["design"]
files = ["examples/"]

[[protect]]                       # files that must not change
files = ["migrations/"]
reason = "Migrations have already run."

[[forbid]]                        # text that new code must not contain
text = ["print("]
reason = "Use the logger."

[[together]]                      # files that must change together
when = "src/"
change = ["CHANGELOG.md"]

[dependencies]                    # report new packages, except these
allow = ["@types/*"]

[sizes]                           # change what counts as too long
function-lines = 100
```

## Languages

Python, JavaScript, TypeScript, Go, Java, Rust, C#, Ruby, PHP, Kotlin, Swift, C, C++, Scala, Dart, Elixir, Lua, R, Bash and Perl.

## License

MIT

Source code and issues: [GitHub](https://github.com/mw079/antislop-check)
