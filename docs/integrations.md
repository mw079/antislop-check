# Integrations

## Coding agents

```sh
antislop init
```

This adds instructions to `AGENTS.md` and hooks for Claude Code, Codex and Cursor. They review each edit, and the whole change before the agent stops. The agent sees the findings and is asked to fix them, at most once per stop. Your other settings are kept.

Options and limits:

- `--agents claude,codex` chooses the agents.
- `--command "uvx antislop-check"` chooses how they start Antislop.
- Codex asks you to review the hooks with `/hooks` first.
- Cursor's command-line agent with `--print` runs no hook before it stops, so it only gets the review of each edit and the instructions.

## GitHub Actions

```yaml
on: pull_request

jobs:
  antislop:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v7
        with:
          fetch-depth: 0          # the review needs the history
      - run: pipx run antislop-check --base "origin/$GITHUB_BASE_REF"
```

## Python

```python
from antislop import Change, review

for finding in review(Change(".", "main")).findings:  # without "main": uncommitted changes
    print(finding.path, finding.line, finding.rule, finding.message, finding.advice)
```

`Change` expects the top folder of a repository.
