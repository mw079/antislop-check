"""Find functions and steps of a change that repeat code of the project."""

import re
from collections import Counter, defaultdict
from difflib import SequenceMatcher
from itertools import takewhile

from .facts import COMMENT_MARKS
from .languages import language_of
from .project import STANDS_ALONE, TEST_PATH, Version, ordinary

COPY_STATEMENTS, COPY_TOKENS = 3, 25  # smaller functions are alike by chance
NEAR_TOKENS, NEAR_WORDS = 60, 4  # size of a near copy, and names and texts that may differ
NEAR_FILES, NEAR_LINES = 50, 8  # files of a folder to compare with, and lines of a function that select them in a larger folder
REPEATED_LINES, REPEATED_TEXT = 8, 200  # lines, and characters in them, that two functions may not share
ALIKE, ALIKE_TOKENS = 0.8, range(100, 2000)  # share of the code that a longer near copy has in common, and the sizes to compare
NAME = re.compile(rb"[^\W\d]\w*")
TEXT = re.compile(rb"\w{0,2}[\"'`]")
DOCSTRING = re.compile(rb"\w?(\"{3}|'{3})[\s\S]*?\1")


def same_copies(change, before, after):
    """New functions with the same code as another one anywhere in the project."""
    old = Counter((facts.language.name, function.tokens) for _, facts, function in before.functions)
    places = {(path, function.name): (facts.language.name, function.tokens) for path, facts, function in before.functions}
    new = defaultdict(list)
    for path, facts, function in after.functions:
        if STANDS_ALONE.search(path):
            continue  # examples and migrations are meant to stand alone
        tokens = function.tokens
        previous = places.get((path, function.name))
        if old[previous] > 1 and previous != (facts.language.name, tokens):
            continue  # the same edit in functions that were copies before
        if len(function.statements) >= COPY_STATEMENTS and len(tokens) >= COPY_TOKENS:
            new[facts.language.name, tokens].append((path, function))
    new = {key: items for key, items in new.items() if len(items) > old[key]}  # moved functions are not copies
    if not new:
        return
    # A copy shares the function's longest line, so Git can name the few files worth parsing.
    longest = {max((line.strip() for line in function.text.split("\n")[1:]), key=len, default="")
               for items in new.values() for _, function in items} - {""}
    languages = {name for name, _ in new}
    paths = [path for path in change.grep(sorted(longest))
             if path not in after.facts and (language := language_of(path)) and language.name in languages and ordinary(path, TEST_PATH)]
    existing = {}
    for path, facts, function in Version(change.after(paths), set()).functions:
        existing.setdefault((facts.language.name, function.tokens), f"{function.name} in {path}:{function.line}")
    for key, items in new.items():
        items.sort(key=lambda item: (item[0], item[1].name) not in places)
        path, function = items[0]
        origin = existing.get(key, f"{function.name} in {path}:{function.line}")
        for path, function in items[max(key not in existing, old[key]):]:
            yield path, function.line, "copied-function", f"{function.name} has the same body as {origin}"


def shape(facts, function):
    """The tokens of a function with its names and texts numbered in order, and those words."""
    numbers, shaped, tokens = {}, [], function.tokens
    for token in tokens[TEXT.match(tokens[0]) is not None:]:  # without the documentation at the start
        named, text = NAME.fullmatch(token), TEXT.match(token)
        shaped.append((bool(text), numbers.setdefault(token, len(numbers))) if named or text else token)
    return (facts.language.name, tuple(shaped)), list(numbers)


def likeness(one, other):
    """The share of their code that two functions have in common, or 0 if it is clearly too small."""
    if min(len(one), len(other)) * 2 < ALIKE * (len(one) + len(other)):
        return 0
    matcher = SequenceMatcher(None, one, other, False)
    return matcher.ratio() if matcher.quick_ratio() >= ALIKE else 0


def near_copies(change, before, after):
    """New functions that repeat another one of the change or of their folder with small differences."""
    def large(version, known=frozenset()):
        return [(path, facts, function) for path, facts, function in version.functions
                if len(function.statements) >= COPY_STATEMENTS and function.name not in known
                and len(function.tokens) >= NEAR_TOKENS and not STANDS_ALONE.search(path)
                and not any(test.start == function.start for test in facts.tests.values())]

    def shaped(version):
        return [(path, function, *shape(facts, function)) for path, facts, function in large(version)]

    if not large(after, before.names):
        return
    old, current = Counter(key for _, _, key, _ in shaped(before)), shaped(after)
    new = [item for item in current if item[1].name not in before.names]
    folders = {(path.rpartition("/")[0], language_of(path)) for path, *_ in new}
    beside = [path for path in change.files if (path.rpartition("/")[0], language_of(path)) in folders and path not in after.facts
              and ordinary(path, TEST_PATH)]
    if len(beside) > NEAR_FILES:  # a near copy shares some of the longest lines
        lines = {line for _, function, *_ in new for line in sorted({line.strip() for line in function.text.split("\n")[1:]}, key=len)[-NEAR_LINES:]}
        sharing = set(change.grep(sorted(lines - {""}), among=beside))
        beside = [path for path in beside if path in sharing][:NEAR_FILES]
    known = [*(item for item in current if item[1].name in before.names), *shaped(Version(change.after(beside), set())), *new]
    pool = defaultdict(list)
    for item in known:
        pool[item[2]].append(item)
    removed = [function.tokens for _, _, function in large(before) if function.name not in after.names]
    counts = Counter(key for _, _, key, _ in current)
    for position, (path, function, key, names) in enumerate(new, len(known) - len(new)):
        others = pool[key][:next(i for i, item in enumerate(pool[key]) if item[1] is function)]
        if counts[key] <= old[key] or any(names == other[3] for other in others):
            continue
        near = next((item for item in others if sum(a != b for a, b in zip(names, item[3])) <= NEAR_WORDS), None)
        if near:
            yield path, function.line, "copied-function", f"{function.name} is {near[1].name} in {near[0]}:{near[1].line} with a few other names or texts"
        elif len(function.tokens) in ALIKE_TOKENS and not any(likeness(tokens, function.tokens) for tokens in removed):
            # A function inside another one is part of it, not a copy.
            alike = [(likeness(other.tokens, function.tokens), other.name, origin, other.line) for origin, other, (language, _), _ in known[:position]
                     if language == key[0] and not (origin == path and other.start < function.end and function.start < other.end)]
            share, name, origin, line = max(alike, default=(0, "", "", 0))
            if share >= ALIKE:
                yield path, function.line, "copied-function", f"{function.name} is {share:.0%} the same as {name} in {origin}:{line}"


def steps(version):
    """Every run of lines inside a function that is long enough to be shared: (path, function, its lines, position of the first)."""
    found = defaultdict(list)
    for path, facts, function in version.functions:
        if STANDS_ALONE.search(path):
            continue
        docs = DOCSTRING.match(facts.source, function.start)
        first, last = (facts.source.count(b"\n", 0, offset) for offset in (docs.end() if docs else function.start, function.end))
        lines = [(number, " ".join(line.split())) for number, line in enumerate(facts.lines[first:last + 1], first + 1)]
        lines = [(number, line) for number, line in lines if re.search(r"\w", line) and not line.startswith(COMMENT_MARKS)]
        for position in range(len(lines) - REPEATED_LINES + 1):
            run = tuple(line for _, line in lines[position:position + REPEATED_LINES])
            # Lists of fields, inputs or options are not steps.
            if sum(map(len, run)) >= REPEATED_TEXT and len(set(run)) > REPEATED_LINES / 2 and sum(line.endswith(",") for line in run) < REPEATED_LINES / 2:
                found[facts.language.name, run].append((path, function, lines, position))
    return found


def repeated_steps(before, after, copied):
    """Functions of the change that share steps with another place in the changed files, apart from copied functions."""
    old, reported = steps(before), set()
    for key, places in steps(after).items():
        if len(places) <= max(1, len(old.get(key, ()))):
            continue
        known = {(path, function.name) for path, function, *_ in old.get(key, ())}
        places.sort(key=lambda place: (place[0], place[1].name) not in known)
        (path, function, lines, position), (origin, other, others, start) = places[-1], places[0]
        line, first = lines[position][0], others[start][0]
        same_place = path == origin and abs(line - first) < REPEATED_LINES
        if same_place or (path, function.line) in reported or {(path, function.line), (origin, other.line)} & copied:
            continue
        reported.add((path, function.line))
        size = len(list(takewhile(lambda pair: pair[0][1] == pair[1][1], zip(lines[position:], others[start:]))))
        yield path, line, "repeated-steps", f"{function.name} repeats {size} lines of {other.name} in {origin}:{first}"


def duplicates(change, before, after):
    """Yield (path, line, rule, message) for copied functions and steps, each place once."""
    found = {}
    for item in (*same_copies(change, before, after), *near_copies(change, before, after)):
        found.setdefault(item[:2], item)
    yield from (*found.values(), *repeated_steps(before, after, found.keys()))
