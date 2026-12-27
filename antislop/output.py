"""Print a review for people, coding agents and other tools."""

import json
from dataclasses import asdict


def visible(value):
    return "".join(char if char.isprintable() or char == "\t" else f"\\x{ord(char):02x}" for char in value)


def grouped(findings):
    """Lines for the findings. The same problem in several places is described once, followed by the places."""
    groups = {}
    for finding in findings:
        groups.setdefault((finding.rule, finding.message), []).append(finding)
    for (rule, message), items in groups.items():
        files = {}
        for item in items:
            files.setdefault(item.path, []).append(str(item.line))
        places = [f"{visible(path)}:{', '.join(lines)}" for path, lines in files.items()]
        if len(items) == 1:
            yield f"{places[0]}  {rule}  {visible(message)}"
        else:
            yield f"{rule}  {visible(message)} ({len(items)} places)"
            yield from (f"  {place}" for place in places)
        yield f"  {items[0].advice}"


def noted(result):
    return [f"Note: {visible(note)}" for note in result.notes]


def text_report(result):
    count = len(result.findings)
    summary = f"{count} finding{'s' * (count != 1)} in {result.files} changed file{'s' * (result.files != 1)} ({visible(result.scope)})"
    return "\n".join([*grouped(result.findings), *noted(result), summary + f" · {result.allowed} allowed" * bool(result.allowed)])


def agent_report(result, *, applied=False):
    """What to fix and how to respond, in plain text."""
    lines, count = ["Your edit was applied, and Antislop reviewed it."] * applied, len(result.findings)
    if not count:
        return "\n".join([*lines, f"Antislop found no issues in {visible(result.scope)}.", *noted(result)])
    return "\n".join([*lines, f"Antislop found {count} issue{'s' * (count != 1)} in {visible(result.scope)}:", "", *grouped(result.findings), "",
                      "Change the code so these findings no longer apply, or state why the change is intended. "
                      "Do not delete, skip or weaken tests, add suppressions, or special-case test inputs to clear them.", *noted(result)])


def json_report(result):
    findings = [asdict(finding) | {"advice": finding.advice} for finding in result.findings]
    return json.dumps({"schema_version": 1, "scope": result.scope, "files_reviewed": result.files,
                       "findings": findings, "allowed": result.allowed, "notes": result.notes})


def render(result, mode):
    return {"text": text_report, "agent": agent_report, "json": json_report}[mode](result)
