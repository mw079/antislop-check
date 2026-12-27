"""Review a change: compare two versions of its files, apply the rules and keep what is new."""

import re
from collections import Counter, defaultdict
from dataclasses import dataclass, field

from . import rules
from .copies import duplicates
from .design import CROWDED, crowded_lines
from .languages import decoded, language_of
from .limits import SETTINGS, broken, matches, read_settings
from .optional import optional_rules
from .project import DISTINCTIVE, DOCS, HISTORY, STANDS_ALONE, TEST_PATH, Version, optional_project_rules, ordinary, project_rules

# What the rules about one file report in tests too. Tests do the rest on purpose.
IN_TESTS = {"commented-out-code", "dated-comment", "edit-note", "fixed-wait", "focused-test", "long-line", "narration", "negated-condition", "open-task",
            "repeated-key", "unreachable-code", "unused-import"}
REEXPORTS = re.compile(r"(^|/)(__init__|conftest)\.py$|\.pyi$")  # imports that other files use from here
CONFIGURES = re.compile(r"(^|/)(config|settings)/|[./]config\.\w+$|(^|/)(mix\.exs|settings\.py)$")  # where environments are meant to differ
REFORMATTED, REAL = 40, 0.2  # lines that a change of spaces touches, and the share of them that may really differ
ALLOWED = re.compile(r"antislop: *allow +([\w-]+(?: *, *[\w-]+)*)(?: +\W+|: *| +)(\w.*)")  # with the reason
COMMENT = re.compile(r"\s*(#|//|/\*|--|\*|<!--|\{/\*)")
REPEATED_TOKENS = 10  # size of a test that may not repeat another one


@dataclass(frozen=True, order=True)
class Finding:
    path: str
    line: int
    rule: str
    message: str

    @property
    def advice(self):
        return rules.RULES[self.rule][1]


@dataclass
class Review:
    scope: str
    files: int = 0
    findings: list = field(default_factory=list)
    notes: list = field(default_factory=list)  # changed files that could not be reviewed in full
    allowed: int = 0  # findings that a comment in the code or a setting allows


def allowed(finding, after, settings):
    """Whether the settings, or a comment that gives a reason on the same line or right above, allow this finding."""
    if any(finding.rule in rules.named(entry["rules"]) and matches(finding.path, entry.get("files", ())) for entry in settings.allow):
        return True
    lines = after.facts[finding.path].lines[max(0, finding.line - 2):finding.line] if finding.path in after.facts else ()
    return any((match := ALLOWED.search(line)) and finding.rule in rules.named(re.split(" *, *", match[1])) and (number == len(lines) or COMMENT.match(line))
               for number, line in enumerate(lines, 1))


def review(change, *, skip=(), select=(), on=(), only=None):
    """Review a change. `only` keeps findings in some paths, but moved code and tests are still found elsewhere.

    `skip` turns rules or groups off, `on` turns optional ones on, and `select` uses just the given ones.
    """
    pairs = [(old, new) for old, new in change.paths
             if language_of(new or old) and ordinary(new or old)]
    renamed = {old: new or old for old, new in pairs if old}
    notes, sources = set(), [new for _, new in pairs if new]
    change.blobs(change.base, [*renamed, SETTINGS])  # read together, which saves starting Git again for the limits
    if change.staged or change.head:
        change.after([*sources, SETTINGS])
    settings = read_settings(change, notes)
    optional = set(rules.GROUPS["optional"])
    active = (rules.named(select) or rules.RULES.keys() - (optional - rules.named({*settings.on, *on})) - rules.named(settings.off)) - rules.named(skip)
    before = Version({renamed[path]: raw for path, raw in change.blobs(change.base, renamed).items()}, set())
    after = Version(change.after(sources), notes)
    # Grammars lag behind their languages, so only an error that the change introduced is worth a note.
    notes |= {f"{path} has syntax errors, so parts of it may not be reviewed" for path, facts in after.facts.items()
              if facts.root.has_error and not (path in before.facts and before.facts[path].root.has_error)}
    found = [*added(before, after, settings.sizes["line-length"] if active & optional else None), *imports(change, before, after),
             *test_changes(change, before, after), *new_tests(change, before, after), *mocked_setups(before, after),
             *longer_waits(before, after), *changed_functions(before, after),
             *overgrown(before, after, settings.sizes), *reformatted(change, before, after), *names(before, after),
             *leftovers(change, before, after), *loosened_configs(change),
             *(Finding(*item) for item in (*duplicates(change, before, after), *project_rules(change, before, after), *broken(change, settings)))]
    if active & optional:
        found += [Finding(*item) for item in optional_project_rules(change, before, after)]
    copied = {finding.path for finding in found if finding.rule == "copied-file"}  # which says it all
    found = [finding for finding in found if finding.rule != "copied-function" or finding.path not in copied]
    result = Review(change.scope, len(after.facts.keys() | {finding.path for finding in found}), notes=sorted(notes))
    for finding in sorted(found):
        if finding.rule not in active or only and not only(finding.path):
            continue
        if allowed(finding, after, settings):
            result.allowed += 1
        else:
            result.findings.append(finding)
    return result


def added(before, after, length=None):
    """Findings that occur more often than before anywhere in the change, so moved code is not new. With a length, optional rules count."""
    for find in (*rules.FILE_RULES, *(optional_rules(length) if length else ())):
        current = defaultdict(list)
        for path, facts in after.facts.items():
            for rule, line, message, identity in find(facts):
                tests = TEST_PATH.search(path) or any(first <= line <= last for first, last in facts.in_tests)
                if (rule not in IN_TESTS if tests else rule == "focused-test") or rule == "unused-import" and REEXPORTS.search(path) or rule == "test-switch" and CONFIGURES.search(path):
                    continue
                existed = facts.lines[line - 1].strip() in before.lines
                current[rule, identity].append((existed, Finding(path, line, rule, message)))
        # Most rules find nothing, and then there is nothing to compare with.
        known = Counter((rule, identity) for facts in before.facts.values() for rule, _, _, identity in find(facts)) if current else {}
        for key, items in current.items():
            yield from (finding for _, finding in sorted(items)[:max(0, len(items) - known.get(key, 0))])


def imports(change, before, after):
    old = {name for facts in before.facts.values() for _, name in facts.imports}
    new = [(path, facts.language, line, name) for path, facts in after.facts.items()
           for line, name in facts.imports if name not in old]
    unknown = change.unknown_imports({(language.name, name): (language, name) for _, language, _, name in new}.values())
    for path, language, line, name in new:
        if (language.name, name) in unknown:
            yield Finding(path, line, "unknown-import", f"{name} is not declared, and nothing else in the project uses it")


def longer_name(path, name, moved):
    """The new test of the same file whose name only adds words, as in test_load -> test_load_twice."""
    found = [key for new, key in moved.items() if key[0] == path and re.match(re.escape(name.rstrip("\"'`")) + "(?![a-z0-9])", new)]
    return found[0] if len(found) == 1 else None


def longer_waits(before, after):
    for path in before.facts.keys() & after.facts.keys():
        if TEST_PATH.search(path) and (slower := rules.grew(before.facts[path].lines, after.facts[path].lines, rules.LONGER)):
            yield Finding(path, slower[0], "longer-wait", f"This waits longer than before: {slower[1][:100]}")


def test_changes(change, before, after):
    """What happened to the tests that existed before."""
    others = {path.rpartition("/")[2] for pair in change.paths for path in pair if path and not TEST_PATH.search(path)}
    only_tests = all(map(DOCS.search, others))
    removed_names = before.names - after.names
    removed_words = removed_names | {word for word in before.words if len(word) >= 4 and word not in after.words}  # including fields, options and messages
    moved = {name: (path, name) for path, name in after.tests if (path, name) not in before.tests}
    unmatched = [test for key, test in after.tests.items() if key not in before.tests]
    missing, written = defaultdict(list), after.lines - before.lines
    exact_helpers = {function.name for path, facts in after.facts.items() if TEST_PATH.search(path) for function in facts.functions
                     if rules.CHECKING.search(function.name) and function.uses(facts.language.fill(rules.EXACT))}
    for (path, name), old in before.tests.items():
        key = (path, name) if (path, name) in after.tests else moved.get(name) or longer_name(path, name, moved)
        if key:
            for rule, line, message in rules.changed_test(name, old, after.tests[key], removed_words, written, exact_helpers):
                yield Finding(key[0], line, rule, message)
            if only_tests and not any(name in line for name in others for line in after.facts[key[0]].lines) and before.facts[path].shared_setup == after.facts[key[0]].shared_setup and (
                    check := rules.other_expectation(old, after.tests[key])):
                yield Finding(key[0], after.tests[key].line, "changed-expectation", f"{name} now expects something else: {check[:100]}")
        elif not old.skipped and not rules.still_tested(old, unmatched, removed_names, removed_words):
            missing[path].append(name)
    for path, names in missing.items():
        listed = ", ".join(names[:3]) + (f" and {len(names) - 3} more" if len(names) > 3 else "")
        yield Finding(path, 1, "removed-test", f"Removed: {listed}")


def new_tests(change, before, after):
    """New tests that prove little or nothing."""
    known = {name for _, name in before.tests}
    files = {path.rpartition("/")[2] for path in change.files} if after.tests else set()
    unchecked = [test.statements for test in before.tests.values() if not test.asserts]
    helpers = {function.name for path, facts in after.facts.items() if TEST_PATH.search(path) for function in facts.functions}
    for (path, name), test in after.tests.items():
        if name not in known and test.statements not in unchecked and rules.checks_nothing(test, after.facts[path], helpers):
            yield Finding(path, test.line, "empty-test", f"{name} checks nothing")
        elif name not in known and test.asserts and test.body:
            if condition := rules.optional_checks(test):
                yield Finding(path, test.line, "optional-check", f"{name} only checks something if {condition[:80]}")
            if source := rules.only_reads(test, after.facts[path], files):
                yield Finding(path, test.line, "text-only-test", f"{name} only searches the text of {source}")
    for path, facts in after.facts.items():
        same = defaultdict(list)
        for name, test in facts.tests.items():
            group, _, own = name.rpartition(" > ")
            header = test.header.replace(own, "")  # with its cases and fixtures
            same[group, header, test.tokens].append((name not in known, test.line, name))
        for first, *others in map(sorted, same.values()):  # existing ones come first
            yield from (Finding(path, line, "repeated-test", f"{name} does the same as {first[2]}") for new, line, name in others
                        if new and len(facts.tests[name].tokens) >= REPEATED_TOKENS)


def mocked_setups(before, after):
    """Existing tests that a new setup turns away from the real code."""
    for path, old in before.facts.items():
        new = after.facts.get(path)
        if not new or not old.tests.keys() & new.tests.keys():
            continue
        mock, module_mock = new.language.fill(rules.MOCK), new.language.fill(rules.MODULE_MOCK)
        mocking = [block for block in new.setups if block.uses(mock)]
        if mocking and not mock.search(decoded(old.root.text)):
            yield Finding(path, mocking[0].line, "mocked-test", "The setup of the existing tests in this file now uses a mock")
        elif not module_mock.search(old.shared_setup):
            if match := module_mock.search(new.shared_setup):
                line = next(number for number, text in enumerate(new.lines, 1) if match[0] in text)
                yield Finding(path, line, "mocked-test", "The existing tests in this file now run against a mock")


def changed_functions(before, after):
    """What existing functions lost, and handlers that now catch more."""
    def unique(version):
        known = Counter((path, function.name) for path, _, function in version.functions)
        return {(path, function.name): function for path, _, function in version.functions if known[path, function.name] == 1}

    old, new = unique(before), unique(after)
    named = Counter(function.name for _, _, function in after.functions)
    code = "\n".join(line for facts in after.facts.values() for line in facts.lines)
    for path, name in old.keys() & new.keys():
        was, function = old[path, name], new[path, name]
        if was.text == function.text:
            continue
        if rules.emptied(was, function):
            yield Finding(path, function.line, "emptied-function", f"{name} lost its code and now only returns a fixed value")
            continue
        if rules.loosened_type(was, function):
            yield Finding(path, function.line, "loosened-type", f"{name} now accepts or returns anything")
        if (clause := rules.widened(was, function, after.facts[path].handlers)) is not None:
            yield Finding(path, function.line, "widened-handler", f"{name} now catches {clause.strip('(): ') or 'everything'}")
        if guard := rules.removed_guard(was, function, code):
            yield Finding(path, function.line, "removed-guard", f"{name} no longer reports: {guard[:100]}")
        # Several functions of one name, or an override, can share inputs that an interface asks for.
        if named[name] == 1 and not rules.OVERRIDE.search("\n".join([*after.facts[path].lines[max(0, function.line - 2):function.line - 1], function.text])):
            for item in rules.ignored_inputs(was, function):
                yield Finding(path, function.line, "ignored-input", f"{name} still accepts {item} but no longer uses it")


def class_sizes(version):
    """(path, class, how many functions it has) for every class outside of tests."""
    for path, facts in version.facts.items():
        for scope in () if TEST_PATH.search(path) else facts.scopes:
            if re.search(r"\b(class|struct|trait)\b", scope.header):
                yield path, scope, sum(function in scope for function in facts.functions)


def reformatted(change, before, after):
    """Files in which most changed lines only got other spaces. Code that moved into a block is indented by the same amount everywhere."""
    for path, new in after.facts.items():
        old = before.facts.get(path)
        if old and (path in before.windows) != (path in after.windows) and len(new.lines) > REFORMATTED and change.new_lines.get(path, 0) * 2 > len(new.lines):
            yield Finding(path, 1, "reformatted-file", "The line endings of the whole file changed")
        if not old or old.lines == new.lines:
            continue
        gone, come = (Counter(line for line in one.lines if line.strip()) - Counter(other.lines) for one, other in ((old, new), (new, old)))
        if come.total() < REFORMATTED:
            continue
        bare = [Counter("".join(line.split()) for line in lines.elements()) for lines in (gone, come)]
        real = (bare[1] - bare[0]).total()
        depth = lambda line: len(line.expandtabs(4)) - len(line.expandtabs(4).lstrip())
        depths = {"".join(line.split()): depth(line) for line in gone}
        shifts = {depth(line) - depths[text] for line in come if (text := "".join(line.split())) in depths}
        if real < come.total() * REAL and (len(shifts) > 1 or shifts == {0}):
            yield Finding(path, 1, "reformatted-file", f"{come.total()} lines changed, but only {real} differ in more than spaces")


def overgrown(before, after, sizes):
    """Functions and files that this change made too long or too complex. One that was so already is not reported."""
    def over(name, value, previous):  # a smaller limit also makes less growth worth a remark
        return value > sizes[name] >= previous and value - previous >= rules.GROWTH.get(name, 1) * min(1, sizes[name] / rules.SIZES[name])

    old = defaultdict(list)
    for _, _, function in before.functions:
        old[function.name].append(function)
    for path, _, function in after.functions:
        if STANDS_ALONE.search(path) or any(function.text == other.text for other in old[function.name]):
            continue
        excess = []
        for name, measure, message in rules.MEASURES:
            value, previous = measure(function), max(map(measure, old[function.name]), default=0)
            if over(name, value, previous):
                excess.append(message.format(value))
        if excess:
            yield Finding(path, function.line, "overgrown-function", f"{function.name} now has {' and '.join(excess)}")
    classes = Counter()
    for path, scope, count in class_sizes(before):
        classes[scope.name] = max(classes[scope.name], count)
    for path, scope, count in class_sizes(after):
        if over("class-functions", count, classes[scope.name]):
            yield Finding(path, scope.line, "overgrown-class", f"{scope.name} now has {count} functions")
    for path, facts in after.facts.items():
        size, previous = len(facts.lines), len(before.facts[path].lines) if path in before.facts else 0
        if over("file-lines", size, previous) and not TEST_PATH.search(path):
            yield Finding(path, 1, "long-file", f"This file now has {size} lines")
        if crowded := crowded_lines(facts, before.lines):
            others = f", and so do {len(crowded) - 1} more" if len(crowded) > 1 else ""
            yield Finding(path, crowded[0], "crowded-line", f"This line holds {CROWDED} or more statements{others}")


def names(before, after):
    """New functions with a vague name, or named as a second version of another."""
    known = {function.name for _, _, function in after.functions}
    for path, _, function in after.functions:
        name = function.name
        if name in before.names or STANDS_ALONE.search(path):
            continue
        version = rules.SECOND_VERSION.fullmatch(name)
        if rules.VAGUE.fullmatch(name):
            yield Finding(path, function.line, "vague-name", f"{name} does not say what the function does")
        elif version and len(version[1]) > 4 and version[1] != name and version[1] in known:
            yield Finding(path, function.line, "vague-name", f"{name} does not say how it differs from {version[1]}")


def leftovers(change, before, after):
    """New functions that nothing mentions, and removed names that only the documentation still mentions."""
    new = [(path, function) for path, _, function in after.functions
           if function.name not in before.names and re.fullmatch(r"(?!on[_A-Z])\w{4,}", function.name) and not function.reachable
           and not STANDS_ALONE.search(path) and not (function.statements and function.language.fill(rules.UNFINISHED, re.IGNORECASE).match(function.statements[-1]))]
    gone = {name for name in before.names - after.names if DISTINCTIVE.match(name)}
    # Most new functions are used in the files of the change, which saves searching the project for them.
    new = [(path, function) for path, function in new if after.words[function.name] == 1]
    places = change.mentions({name for name in gone if not after.words[name]} | {function.name for _, function in new})
    for path, function in new:
        if len(places[function.name]) == 1:
            yield Finding(path, function.line, "unused-function", f"Nothing uses {function.name}")
    for name in gone:
        if places[name] and all(DOCS.search(path) for path, _ in places[name]):
            for path, line in places[name]:
                if not HISTORY.search(path):
                    yield Finding(path, line, "stale-docs", f"{name} was removed, but is still documented here")
                    break


def loosened_configs(change):
    pairs = [(old, new) for old, new in change.paths if old and new and rules.CONFIG.search(new)]
    if not pairs:
        return
    # A step that moved to another workflow still runs.
    workflows = [path for path in change.files if path.startswith(".github/workflows/")]
    old, new = change.blobs(change.base, [path for path, _ in pairs]), change.after([*(path for _, path in pairs), *workflows])
    old, new = ({path: decoded(raw).split("\n") for path, raw in contents.items()} for contents in (old, new))
    for path, line, message in rules.loosened({after: old[before] for before, after in pairs if before in old and after in new}, new):
        yield Finding(path, line, "loosened-config", message)
