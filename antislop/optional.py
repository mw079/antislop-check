"""Rules that are off until a project turns them on, because what they report is a matter of taste or often fine."""

import re
from functools import partial

from .design import asked, bare, branches, continues, ifs
from .facts import LONGEST_CODE, line_of, one_line, text_of
from .languages import decoded
from .rules import WAIT

MAX_EXITS, MAX_FLAGS, LONG_TRY = 7, 2, 40  # returns, yes-or-no inputs, and lines that one handler guards
MIN_REPEATED_TEXT, MIN_TEXT, MIN_BARE, MIN_DOCUMENTED = 4, 10, 3, 10  # uses, characters, values in a row and lines of a function
LISTS = re.compile(r"(?!.*type).*argument.*|list_expression")
BARE = re.compile(r"true|false|null|nil|none|undefined", re.IGNORECASE)
NEGATED = re.compile(r"(!(?!=)|not )")
WORD = re.compile(r"\w+")
TEXT = re.compile(r"\"(?:[^\"\\]|\\.)*\"|'(?:[^'\\]|\\.)*'|`[^`]*`")
FIELD = r"(?:\?\.|\.|\[[\"']|\.get\([\"'])([A-Za-z_]\w*)[\"'\])]*"
SPELLINGS = re.compile(rf"(?=(\b[A-Za-z_$][\w$]*){FIELD}\s*(?:\|\||\?\?|\bor\b|\?:)\s*\1{FIELD})")  # user.id_name || user.idName
FLAG = re.compile(r"\b(\w+)\??(?: *: *\w+)? *= *(?:[Tt]rue|[Ff]alse|TRUE|FALSE)\b|\b(?:bool|boolean|Boolean) (\w+)|\b(\w+)\??:? *(?:bool|boolean|Boolean|Bool)\b")
FORWARDS = re.compile(r"(?:return |await )*([\w.:$>-]+)\(([\w$, ]*)\);?")
CHECKED = re.compile(r"\s*(?:\}? ?el(?:se )?s?if|if|while|unless|guard|return|until)\b.*?(?:[<>]=?|[=!]==?| -(?:gt|lt|ge|le|eq)) *(\d[\d_.]*)\b(?!.*(?:status|code))", re.IGNORECASE)
KNOWN_NUMBERS = set("0 1 2 10 100 0.0 1.0 0.5 200 201 204 301 302 304 400 401 403 404 409 422 429 500 502 503".split())  # the last ones are answers of a web server
IN_COMMENTS = {
    "open-task": (re.compile(r"\b(TODO|FIXME|HACK|XXX)\b"), "This says that something is left to do: {}"),
    "dated-comment": (re.compile(r"\b(20\d\d-\d\d-\d\d|\d{1,2}[./]\d{1,2}[./]20\d\d)\b"), "This comment keeps history: {}"),
}
IN_CODE = {
    "double-cast": (re.compile(r"\bas unknown as\b"), "This forces a value into another type"),
    "ignored-exit": (re.compile(r"\|\| *(true|:)(?=[\s;)\"'`]|$)"), "A failing command is ignored here"),
    "local-address": (re.compile(r"https?://(localhost|127\.0\.0\.1|0\.0\.0\.0|192\.168\.\d+|10\.\d+\.\d+)\b"), "This address only works on one computer or network"),
}


def line_rules(facts, length):
    """Rules about comments and single lines."""
    printed = facts.language.fill(r"\s*(<print>)[\s(<]")
    for comment in facts.comments:
        for rule, (pattern, message) in IN_COMMENTS.items():
            if match := pattern.search(comment.text):
                yield rule, comment.line + comment.text.count("\n", 0, match.start()), message.format(match[0]), comment.text
    for number, line in enumerate(facts.lines, 1):
        text = line.strip()
        if len(line) > length:
            yield "long-line", number, f"This line has more than {length} characters", text
        if number in facts.commented or len(line) > LONGEST_CODE:
            continue
        for rule, (pattern, message) in IN_CODE.items():
            if pattern.search(line):
                yield rule, number, message, text
        for match in SPELLINGS.finditer(line):
            if match[2] != match[3] and match[2].replace("_", "").lower() == match[3].replace("_", "").lower() and not match[2].isupper():
                yield "guessed-name", number, f"This tries both {match[2]} and {match[3]}", text
                break
        if facts.language.name != "Bash" and printed.match(line):  # where printing is how a script talks
            yield "plain-print", number, "This prints directly", text
        if (match := CHECKED.match(TEXT.sub("''", line))) and match[1].rstrip(".") not in KNOWN_NUMBERS:
            yield "magic-number", number, f"Nothing says what {match[1]} stands for", text


def function_rules(facts):
    """Rules about whole functions."""
    documented = {line for comment in facts.comments for line in (comment.line, comment.last + 1)}
    explained = documented | {line - 1 for line in documented}
    inner = {text for function in facts.functions for text in function.inner}
    for function in facts.functions:
        name, first = function.name, function.statements[0] if function.statements else ""
        head = function.line + function.header.count("\n")
        if function.code_lines >= MIN_DOCUMENTED and function.text not in inner and first[:1] not in ("\"", "'") and documented.isdisjoint(
                range(function.line, head + 2)):
            yield "undocumented-function", function.line, f"{name} has no comment that says what it is for", name
        call = FORWARDS.fullmatch(first) if len(function.statements) == 1 else None
        if call and function.parameters and [item.strip(" $") for item in call[2].split(",")] == function.parameters and not function.reachable:
            yield "forwarding-function", function.line, f"{name} only calls {call[1]}", name
        exits = len(re.findall(r"\breturn\b", function.text)) - sum(len(re.findall(r"\breturn\b", text)) for text in function.inner)
        if exits > MAX_EXITS:
            yield "many-exits", function.line, f"{name} returns in {exits} places", name
        flags = list(dict.fromkeys(item for match in FLAG.finditer(function.header.partition("(")[2]) for item in match.groups() if item and item != name))
        if len(flags) > MAX_FLAGS:
            yield "many-flags", function.line, f"{name} takes {', '.join(flags)}", name
        for number, match in function.waits(facts.language.fill(WAIT)):
            if number not in explained and re.search(r"[1-9]", match[0]):
                yield "fixed-pause", number, f"This waits for a fixed time: {match[0]}", match[0]
        used = {decoded(token).lstrip("$@") for token in function.tokens}
        used |= set(WORD.findall(" ".join(token for token in used if token[:1] in "\"'`f")))  # values inside a text
        for item in function.parameters if len(function.statements) > 1 and not function.reachable else ():
            if item not in used and not item.startswith("_") and not BARE.fullmatch(item):
                yield "unused-input", function.line, f"{name} does not use {item}", f"{name} {item}"
    for handler in facts.handlers:
        if (size := sum(1 + step.count("\n") for step in handler.tried)) >= LONG_TRY:
            yield "long-try", handler.line, f"This handler covers {size} lines", handler.text


def tree_rules(facts):
    """Rules that read the syntax tree."""
    texts = {}
    for node in (node for kind, group in facts.nodes.items() if "string" in kind for node in group):
        if "string" not in node.parent.type and node.end_byte - node.start_byte > MIN_TEXT + 1 and "import" not in node.parent.type:
            texts.setdefault(node.text, []).append(line_of(node))
    for node in (node for node in ifs(facts) if not continues(node)):
        found = list(branches(node))
        text, count = asked(node, found)
        if len(found) == 2 and found[1][0] is None and NEGATED.match(bare(text)) and not count["and"] + count["or"]:
            yield "negated-condition", line_of(node), f"The first branch is for the opposite: {bare(text)[:60]}", bare(text)
    for node in facts.named(LISTS):
        if node.named_child_count >= MIN_BARE and (node.type != "list_expression" or "call" in node.parent.type):
            row = "".join("x" if BARE.fullmatch(text_of(item)) else " " for item in node.named_children if item.type != "comma")
            if "x" * MIN_BARE in row:
                yield "bare-values", line_of(node), f"Nobody can tell what these values mean: {one_line(node)[:60]}", text_of(node.parent)
    for text, lines in texts.items():
        if len(lines) >= MIN_REPEATED_TEXT and re.search(rb"\w{3}", text):
            yield "repeated-text", sorted(lines)[MIN_REPEATED_TEXT - 1], f"{decoded(text)[:60]} is written {len(lines)} times", text


def optional_rules(length):
    return partial(line_rules, length=length), function_rules, tree_rules
