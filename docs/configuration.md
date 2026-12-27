# Configuration

Antislop needs no configuration. To change what it checks, use the options of the command or a file called `antislop.toml` at the top of the repository.

## Choose what is checked

| Option | In `antislop.toml` | Effect |
|---|---|---|
| `--on RULE` | `on` in `[rules]` | Turn on an [optional rule](rules.md#optional-rules), or all of them with `optional` |
| `--skip RULE` | `off` in `[rules]` | Turn a rule off |
| `--only RULE` | | Use nothing but this rule |
| | `[[allow]]` | Turn rules off in some files |
| | `[sizes]` | Change what counts as too long or too complex |

A rule can also be one of the groups `tests`, `errors`, `design`, `comments`, `safety`, `project` and `optional`, and every option can be repeated. `antislop --rules` lists the rules by group.

```toml
[rules]
on = ["magic-number", "long-line"]
off = ["narration"]

[[allow]]
rules = ["design", "hardcoded-secret"]
files = ["examples/", "scripts/"]

[sizes]                           # these are the usual values
function-lines = 100
function-nesting = 5
function-decisions = 20
function-inputs = 7
class-functions = 30
file-lines = 1000
line-length = 140                 # for the optional rule long-line
```

For a single place, write a comment on the same line or right above it. It has to give a reason, or it does not count:

```python
raise Exception("stop")  # antislop: allow vague-error - the plugin host only catches this type
```

The report says how many findings were allowed this way or by `[[allow]]`.

## Limits of your project

Agents often overlook what a project asks for in its instructions. Write the limits that matter into the same `antislop.toml` at the top of the repository, and every change is checked against them. All parts are optional.

```toml
[[protect]]                       # existing files that must stay as they are; new files are fine
files = ["migrations/", "*.lock"]
reason = "Migrations have already run in production."

[[forbid]]                        # text that new code must not contain
text = ["print(", "eval("]
files = ["src/", "!src/cli.py"]   # without it: every source file
reason = "Use the logger."

[[together]]                      # files that belong together; one of `change` is enough
when = "src/"
change = ["CHANGELOG.md", "docs/"]

[dependencies]                    # report every new package
allow = ["@types/*"]
```

Paths work as in `.gitignore`: `docs/` is a folder with this name anywhere, `/docs/` only the one at the top, `*.sql` a name in any folder, `**` any folders and `!` an exception. Only `[` and `]` stand for themselves, because some projects use them in file names. The `reason` is shown with the finding.

A change cannot make its own review less strict. Limits, sizes and rules from before the change still count, and loosening one is reported as `loosened-config`. Stricter settings count at once.

`[dependencies]` reads the usual files of every supported language that has them, such as `package.json`, `pyproject.toml`, `go.mod`, `pom.xml` and `Gemfile`. C and C++ are covered through `vcpkg.json`, and Bash has none. A new version of a known package is not reported.
