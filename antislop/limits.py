"""What a project sets in antislop.toml: its rules, sizes and limits, and the changes that break them."""

import json
import re
import tomllib
from collections import Counter
from dataclasses import dataclass

from .languages import decoded, language_of
from .rules import GROUPS, RULES, SIZES, named

SETTINGS = "antislop.toml"
KEYS = {"protect": {"files"}, "forbid": {"text"}, "together": {"when", "change"}, "allow": {"rules"}, "dependencies": set(), "rules": set(), "sizes": set()}  # and the keys each one needs
OPTIONAL = {"forbid": {"files"}, "allow": {"files"}, "dependencies": {"allow"}, "rules": {"on", "off"}, "sizes": set(SIZES)}
TABLES_ONCE = ("dependencies", "rules", "sizes")  # written with single brackets

# Files that declare dependencies, and the lines or tables that name them.
TABLES = re.compile(r"(^|/)(package\.json|composer\.json|vcpkg\.json|pyproject\.toml|Cargo\.toml|Pipfile|libs\.versions\.toml)$")
TABLE = re.compile(r"[\w-]*dependencies|dependency-groups|require(-dev)?|(dev-)?packages|libraries", re.IGNORECASE)
LINES = {re.compile(rf"(^|/)({files})$"): re.compile(line, re.MULTILINE) for files, line in {
    r"[\w.-]*requirements[\w.-]*\.(txt|in)": r"^([A-Za-z0-9][\w.-]*)",
    r"go\.mod": r"^(?:require)?\s+([\w-]+\.[\w./~-]+) v(?!.*// indirect)",
    r"pom\.xml": r"<dependency>\s*(?:<(?!artifactId)[^>]*>[^<]*</[^>]*>\s*|<!--.*?-->\s*)*<artifactId>\s*([^<\s]+)",
    r"[\w.-]+\.gradle(?:\.kts)?": r"[\"']([\w.-]+:[\w.-]+)(?::[^\"']*)?[\"']",
    r"Gemfile|[\w.-]+\.gemspec": r"^\s*(?:gem|\w+\.add_\w*dependency)[ (]+[\"']([\w.-]+)",
    r"[\w.-]+\.(?:cs|fs|vb)proj|Directory\.Packages\.props": r"<Package(?:Reference|Version)\s[^>]*Include=\"([^\"]+)",
    r"Package\.swift": r"\.package\([^)]*url:\s*\"([^\"]+)",
    r"pubspec\.yaml": r"(?<=dependencies:\n)((?:[ \t].*\n|\n)+)",
    r"mix\.exs": r"\{:(\w+), *(?:\"|git|github|\[)",
    r"[\w.-]+\.sbt": r"%%?%? *\"([\w.-]+)\" *%",
    r"DESCRIPTION": r"^(?:Imports|Depends|Suggests|LinkingTo):((?:.*\n)(?:[ \t]+.*\n)*)",
    r"cpanfile": r"^\s*(?:\w+_)?requires[ (]+[\"']([\w:]+)",
    r"[\w.-]+\.rockspec": r"^\s*(?:build_|test_)?dependencies *= *\{([^}]*)",
}.items()}
LISTS = {"pubspec.yaml": r"^  (\w+):", "DESCRIPTION": r"([A-Za-z][\w.]+)(?: *\([^)]*\))?(?:,|\s*$)", "rockspec": r"[\"']([\w.-]+)"}  # names inside one match
LOCAL = re.compile(r"^(workspace|file|link|portal|path):|^\.{0,2}/")


def parse(raw):
    """Limits as {kind: [entry]}. Raises ValueError with an explanation that names the entry."""
    try:
        data = tomllib.loads(raw.decode("utf-8-sig"))
    except ValueError as error:
        raise ValueError(f"{SETTINGS} could not be read: {error}") from error
    found = {}
    for kind, entries in data.items():
        entries = [entries] if kind in TABLES_ONCE else entries
        if kind not in KEYS or not isinstance(entries, list) or not all(isinstance(entry, dict) for entry in entries):
            raise ValueError(f"{SETTINGS}: expected [rules], [sizes], [dependencies], [[allow]], [[protect]], [[forbid]] or [[together]], not {kind}")
        for entry in entries:
            if missing := KEYS[kind] - entry.keys():
                raise ValueError(f"{SETTINGS}: {kind} needs {' and '.join(sorted(missing))}")
            if unknown := entry.keys() - KEYS[kind] - OPTIONAL.get(kind, set()) - {"reason"}:
                raise ValueError(f"{SETTINGS}: {kind} does not know {', '.join(sorted(unknown))}")
            for key, value in entry.items():
                if key in SIZES:
                    if type(value) is not int or value < 1:
                        raise ValueError(f"{SETTINGS}: {key} has to be a number from 1")
                    continue
                values = [value] if isinstance(value, str) else value
                if not isinstance(values, list) or not all(isinstance(item, str) and item for item in values) or key == "reason" and len(values) != 1:
                    raise ValueError(f"{SETTINGS}: {key} in {kind} has to be text{'' if key == 'reason' else ' or a list of texts'}")
                entry[key] = values
                if key in ("on", "off", "rules") and (strange := [item for item in values if item not in RULES and item not in GROUPS]):
                    raise ValueError(f"{SETTINGS}: there is no rule or group {strange[0]}")
        found[kind] = entries
    return found


def pattern(glob):
    """A path pattern as in .gitignore: a name fits in any folder, a path from the top, and a folder stands for all that is in it."""
    inside = "/.*" if glob.endswith("/") else "(/.*)?"
    glob = glob.rstrip("/")
    glob = glob.removeprefix("/") if "/" in glob else f"**/{glob}"
    shapes = {"**/": "(.*/)?", "**": ".*", "*": "[^/]*", "?": "[^/]"}
    return re.compile("".join(shapes.get(part, re.escape(part)) for part in re.split(r"(\*\*/|\*\*|\*|\?)", glob)) + inside)


def matches(path, globs):
    """Whether a pattern fits the path and no pattern that starts with `!` does."""
    wanted = [glob for glob in globs if not glob.startswith("!")]
    return (not wanted or any(pattern(glob).fullmatch(path) for glob in wanted)) and not any(
        pattern(glob[1:]).fullmatch(path) for glob in globs if glob.startswith("!"))


def in_tables(data, inside=False):
    """Names in every table or list of dependencies, except parts of the same project."""
    if isinstance(data, list) and inside:
        for item in data:
            name = item.get("name", "") if isinstance(item, dict) else str(item)
            if found := re.match(r"[\w.-]+", name):
                yield found[0]
    elif isinstance(data, dict):
        for key, value in data.items():
            if TABLE.fullmatch(key) and not (key == "packages" and isinstance(value, list)):  # folders that a build includes
                yield from in_tables(value, True)
            elif isinstance(value, dict) and not inside:
                yield from in_tables(value)
            elif inside and isinstance(value, list):
                yield from in_tables(value, True)  # a group of optional dependencies
            elif inside and key != "python" and not (isinstance(value, dict) and "path" in value or isinstance(value, str) and LOCAL.search(value)):
                yield key


def declared(path, raw):
    """The names of the packages that a file declares, or None if it is not such a file."""
    text = decoded(raw).replace("\r\n", "\n")
    if TABLES.search(path):
        try:
            return set(in_tables(json.loads(text) if path.endswith(".json") else tomllib.loads(text)))
        except ValueError:
            return set()
    for files, line in LINES.items():
        if files.search(path):
            found = line.findall(text)
            inner = next((names for ending, names in LISTS.items() if path.endswith(ending)), None)
            return {name for item in found for name in re.findall(inner, item, re.MULTILINE)} if inner else set(found)
    return None


def package_key(name):
    """One spelling for the names that package managers treat as the same."""
    return re.sub(r"[-_.]+", "-", name).strip("-/").lower()


def line_with(raw, name):
    """The first line that contains the name as a whole."""
    lines = decoded(raw).split("\n")
    return next((number for number, line in enumerate(lines, 1) if whole(name).search(line)), 1)


def whole(text):
    """The text itself, but not as a part of a longer word."""
    return re.compile((r"(?<!\w)" if re.match(r"\w", text) else "") + re.escape(text) + (r"(?!\w)" if re.search(r"\w$", text) else ""))


def because(entry):
    return f": {entry['reason'][0]}" if "reason" in entry else ""


@dataclass
class Settings:
    limits: dict
    on: set
    off: set
    allow: list
    sizes: dict
    loosened: bool = False


def choices(data):
    """The rules that are turned on and off, the exceptions and the sizes."""
    rules, sizes = (data.get(kind, [{}])[0] for kind in ("rules", "sizes"))
    return named(rules.get("on", ())), named(rules.get("off", ())), data.get("allow", []), SIZES | {key: value for key, value in sizes.items() if key in SIZES}


def read_settings(change, notes):
    """The stricter of the settings before and after the change, so that a change cannot loosen what it is checked against."""
    raw_old, raw_new = change.blobs(change.base, [SETTINGS]).get(SETTINGS), change.after([SETTINGS]).get(SETTINGS)
    old = new = {}
    try:
        old = parse(raw_old or b"")
    except ValueError:
        pass  # the change may repair it
    try:
        new = parse(raw_new or b"")
    except ValueError as error:
        if not old:
            raise
        notes.add(str(error))
    limits = ("protect", "forbid", "together", "dependencies")
    removed = {kind: [entry for entry in old.get(kind, []) if entry not in new.get(kind, [])] for kind in limits}
    on, off, allow, sizes = choices(new)
    settings = Settings({kind: new.get(kind, []) + removed[kind] for kind in limits}, on, off, allow, sizes, any(removed.values()))
    if raw_old is None:
        if off or allow or any(sizes[name] > SIZES[name] for name in SIZES):
            notes.add(f"{SETTINGS} is new and makes this review less strict")
        return settings
    was_on, was_off, was_allowed, were = choices(old)
    settings.loosened |= bool(was_on - on or off - was_off or any(sizes[name] > were[name] for name in SIZES) or any(entry not in was_allowed for entry in allow))
    settings.on, settings.off = on | was_on, off & was_off
    settings.allow, settings.sizes = [entry for entry in allow if entry in was_allowed], {name: min(sizes[name], were[name]) for name in SIZES}
    return settings


def broken(change, settings):
    """Yield (path, line, rule, message) for every limit that the change breaks."""
    limits = settings.limits
    if settings.loosened:
        yield SETTINGS, 1, "loosened-config", "This makes the project's own checks less strict. It counts for later changes, not for this one"
    if not any(limits.values()):
        return
    for old, new in change.paths:
        entry = next((entry for entry in limits["protect"] if old and matches(old, entry["files"])), None)
        if entry:
            yield new or old, 1, "protected-file", f"{old} is protected{because(entry)}"
    for entry in limits["together"]:
        causes = sorted(new or old for old, new in change.paths if any(path and matches(path, entry["when"]) for path in (old, new)))
        if causes and not any(new and matches(new, entry["change"]) for _, new in change.paths):
            yield causes[0], 1, "missing-companion", f"This change also needs {' or '.join(entry['change'])}{because(entry)}"
    if limits["forbid"]:
        yield from forbidden(change, limits["forbid"])
    for entry in limits["dependencies"][:1]:
        yield from new_dependencies(change, entry)


def forbidden(change, entries):
    before = change.blobs(change.base, [old for old, _ in change.paths if old])
    after = change.after([new for _, new in change.paths if new and new != SETTINGS])

    def places(contents, entry, text):
        """(line text, path, line) of every use. Without a list of files, only source files count."""
        for path, raw in sorted(contents.items()):
            if matches(path, entry["files"]) if "files" in entry else language_of(path):
                for number, line in enumerate(decoded(raw).split("\n"), 1):
                    if text.search(line):
                        yield line.strip(), path, number

    for entry in entries:
        for text in entry["text"]:
            known = Counter(line for line, _, _ in places(before, entry, whole(text)))
            items = sorted(places(after, entry, whole(text)), key=lambda item: item[0] in known)
            for _, path, number in items[:max(0, len(items) - known.total())]:
                yield path, number, "forbidden-code", f"{text} is not allowed here{because(entry)}"


def new_dependencies(change, entry):
    """Packages that no file of the project declared before, each one once."""
    changed = [(old, new) for old, new in change.paths if new and declared(new, b"") is not None]
    if not changed:
        return
    after = change.after([new for _, new in changed])
    names = change.names("ls-tree", "-r", "-z", "--name-only", change.base)
    known = {package_key(name) for path, raw in change.blobs(change.base, [path for path in names if declared(path, b"") is not None]).items()
             for name in declared(path, raw)}
    for path, raw in sorted(after.items(), key=lambda item: (item[0].count("/"), item[0])):
        for name in sorted(declared(path, raw)):
            if package_key(name) not in known and not any(pattern(f"/{glob}").fullmatch(name) for glob in entry.get("allow", [])):
                known.add(package_key(name))
                yield path, line_with(raw, name), "new-dependency", f"{name} is a new dependency{because(entry)}"
