# Contributing

Reports of false alarms are the most useful contribution: [open an issue](../../issues/new/choose) with the smallest change that shows the problem.

## Set up

In your copy of the repository:

```sh
python -m venv .venv && source .venv/bin/activate    # on Windows: .venv\Scripts\activate
pip install -e .
python -m unittest discover -s tests
```

Before you open a pull request, run the tests and `antislop --base main`: Antislop follows its own rules.

## How it works

| File | Purpose |
|---|---|
| `queries/*.scm` | One file per language: its own words, such as `; print: puts\|warn`, and Tree-sitter queries that name its functions, tests, checks, handlers, comments and imports |
| `languages.py` | Each language's grammar, dependency files and standard library |
| `facts.py` | Reads a file into facts that mean the same in every language |
| `rules.py` | The list of all rules, and those about errors, tests, functions and configuration, reading only those facts |
| `design.py` | The rules about conditions, repeated keys, unused variables and vague errors, which read the syntax tree |
| `text.py` | The rules about comments, messages, secrets and paths, which read lines |
| `git.py` | Reads the change and the rest of the project from Git |
| `changes.py` | Compares before with after, applies the rules and keeps what is new |
| `copies.py` | Finds functions and steps that repeat code of the project |
| `optional.py` | The rules that are off until a project turns them on |
| `project.py` | The rules that compare the change with the rest of the project, such as missing, broken and copied files |
| `limits.py` | The settings and limits in `antislop.toml` |
| `__main__.py`, `output.py` | The command line and its reports |
| `setup.py`, `hook.py` | `antislop init`, and the hooks that agents run |

## Add a language

Write one query file, add one entry to `languages.py` and add its samples to `tests/test_languages.py`.

## Add a rule

Write it once in the file above that fits, check it for every language in `tests/test_languages.py`, put special cases in `tests/test_rules.py` and describe it in `docs/rules.md`.

- If a rule would need code for one language, change the rule or leave it out.
- If it needs a word that only one language uses, add the word to that language's file. In a rule, `<print>` stands for the words of the language under review.
- A rule has to be deterministic, and may never run the code under review.
