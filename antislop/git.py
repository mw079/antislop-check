"""Read a change from Git: which files it touches, what they held before and hold now, and where a text occurs."""

import os
import re
from collections import defaultdict
from functools import cache, cached_property
from pathlib import Path
from shutil import which
from subprocess import PIPE, Popen

from .languages import decoded
from .limits import package_key
from .rules import WORD

SEARCHABLE = 500  # files that fit into one command
SEARCHED_TEXT = 1000  # characters of a text that are enough to find it
ANY = 255  # accept every status of a Git command


@cache
def program():
    """Git itself. On a Mac, the one in /usr/bin only looks for it, which takes longer than most commands."""
    direct = "/Library/Developer/CommandLineTools/usr/bin/git"
    return direct if which("git") == "/usr/bin/git" and os.access(direct, os.X_OK) else "git"


def start(root, *args, literal="1"):
    environment = {**os.environ, "GIT_OPTIONAL_LOCKS": "0", "GIT_LITERAL_PATHSPECS": literal}
    return Popen([program(), "-c", "color.ui=false", *args], cwd=root, stdin=PIPE, stdout=PIPE, stderr=PIPE, env=environment)


def git(root, *args, data=None, accepted=0, literal="1", started=None):
    """The output of a Git command, which can run already. A status above the accepted one is an error."""
    process = started or start(root, *args, literal=literal)
    output, errors = process.communicate(data)
    if process.returncode > accepted:
        raise ValueError(decoded(errors).strip() or f"git {args[0]} failed")
    return output.decode("utf-8", "surrogateescape")


def repository(directory):
    folder = Path(directory).resolve()
    # Looking for it here saves starting Git. In a second working tree, `.git` is a file.
    found = next((place for place in (folder, *folder.parents) if (place / ".git/HEAD").exists() or (place / ".git").is_file()), None)
    return found or Path(git(directory, "rev-parse", "--show-toplevel").removesuffix("\n"))


class Change:
    """The change from a base revision to the working tree, the Git index (staged) or another revision (head)."""

    def __init__(self, root, base=None, *, staged=False, head=None):
        """`root` is the top folder. Without a base, the change starts at the last commit."""
        self.root, self.staged, self.head = Path(root), staged, head
        self.scope = f"changes since {base}" if base else "staged changes" if staged else "uncommitted changes"
        if base and not head:
            shared = git(root, "merge-base", "--end-of-options", base, "HEAD", accepted=1).strip()
            if not shared:
                raise ValueError(f"{base} and HEAD have no common history; if this clone is shallow, fetch more of it")
            base = shared
        self.base = base or "HEAD"
        self.known = {}  # contents that were read from Git
        self.links = set()  # changed files that only lead to another one

    def names(self, *args):
        return git(self.root, *args).split("\0")[:-1]

    def differences(self, shown):
        versions = ["--cached", self.base] if self.staged else [self.base, self.head] if self.head else [self.base]
        return iter(self.names("diff", shown, "-z", "-M", "--no-relative", "--no-ext-diff", *versions, "--"))

    @cached_property
    def paths(self):
        """(old path or None, new path or None) for every changed file."""
        if not self.head:
            self.listing  # starts it, so that both commands run at the same time
        try:
            fields = self.differences("--raw")
        except ValueError:
            if self.base != "HEAD" or git(self.root, "rev-parse", "-q", "--verify", "HEAD", accepted=ANY):
                raise
            self.base = git(self.root, "hash-object", "-t", "tree", "--stdin", data=b"").strip()  # nothing is committed yet
            return self.paths
        pairs = []
        for entry in fields:  # such as ":100644 100644 5716ca5 0cfbf08 M", followed by one or two names
            _, mode, *_, status = entry.split(" ")
            old = next(fields)
            new = next(fields) if status[0] in "RC" else old
            if mode == "120000":
                self.links.add(new)
            pairs.append((None if status[0] == "A" else old, None if status[0] == "D" else new))
        if not self.head:
            pairs += [(None, name[2:]) for name in self.listed if name.startswith("? ")]
        return pairs

    @cached_property
    def new_lines(self):
        """How many lines Git counts as new, by path. It leaves out line endings that it only changes in the working tree."""
        fields, found = self.differences("--numstat"), {}
        for item in fields:
            count, _, path = item.split("\t", 2)
            if not path:  # renamed, and followed by the old and the new name
                path = (next(fields), next(fields))[1]
            found[path] = int(count) if count.isdigit() else 0
        return found

    @property
    def new_files(self):
        return [path for old, path in self.paths if not old]

    def versions(self, wanted):
        """(path, contents before or None, contents now) of every changed file that is wanted and still there."""
        pairs = [(old, new) for old, new in self.paths if new and wanted(new)]
        was, now = self.blobs(self.base, [old for old, _ in pairs if old]), self.after([new for _, new in pairs])
        return [(new, was.get(old), now[new]) for old, new in pairs if new in now]

    @cached_property
    def listing(self):
        return start(self.root, "ls-files", "-z", "-t", "-c", *([] if self.staged else ["-m", "-o", "--exclude-standard"]))

    @cached_property
    def listed(self):
        """Every file of the working tree or the index after a letter for its state: ? if Git does not know it. C repeats one that differs from the index."""
        return git(self.root, "ls-files", started=self.listing).split("\0")[:-1]

    @cached_property
    def files(self):
        """Every file after the change."""
        if self.head:
            return self.names("ls-tree", "-r", "-z", "--name-only", self.head)
        return [name[2:] for name in self.listed if name[0] != "C"]

    def after(self, paths):
        """Contents after the change, by path."""
        if self.staged or self.head:
            return self.blobs(self.head or "", [path for path in paths if path not in self.links])
        found = {}
        for path in paths:
            file = self.root / path
            if file.is_file() and not file.is_symlink():
                found[path] = file.read_bytes()
        return found

    def blobs(self, revision, paths):
        """Contents in a revision or, if that is empty, in the index, by path. Git is only asked for new ones."""
        paths = [path for path in paths if "\n" not in path]
        if missing := [path for path in paths if (revision, path) not in self.known]:
            request = "".join(f"{revision or ':0'}:{path}\n" for path in missing).encode("utf-8", "surrogateescape")
            output = start(self.root, "cat-file", "--batch").communicate(request)[0]
            position = 0
            for path in missing:
                end = output.index(b"\n", position)
                header = output[position:end].split(b" ")
                position, content = end + 1, None
                if header[-1].isdigit():
                    size = int(header[-1])
                    if header[-2] == b"blob":
                        content = output[position:position + size]
                    position += size + 1
                self.known[revision, path] = content
        return {path: content for path in paths if (content := self.known[revision, path]) is not None}

    def ignored(self, paths):
        """Those that Git ignores, because a tool makes them."""
        data = "\0".join(paths).encode("utf-8", "surrogateescape")
        return git(self.root, "check-ignore", "--no-index", "-z", "--stdin", data=data, accepted=ANY, literal="0").split("\0")[:-1] if paths else []

    def grep(self, texts, *options, base=False, among=()):
        """Files that contain any of the texts, after the change or in the base revision. `among` can name the only ones that matter, which saves time."""
        # Git fails on `\E`, as in `\Exception`, and on very long texts, but a part of the text finds the same files.
        parts = (max(text.split("\\E"), key=len)[:SEARCHED_TEXT] for text in texts)
        patterns = "\n".join(text for text in parts if text and "\0" not in text).encode("utf-8", "surrogateescape")
        if not patterns:
            return []

        def search(source, files=()):
            files = files if len(files) < SEARCHABLE else ()
            ignored = ["--no-exclude-standard"] if files and source == "--untracked" else []  # Git can know a file and ignore it too
            # The texts are read from the input, because a command line has a limited length.
            return git(self.root, "grep", "-lzFI", "--no-color", "--no-recurse-submodules", *options, "-f", "-", *ignored, source, "--", *files, data=patterns, accepted=1).split("\0")[:-1]

        if revision := self.base if base else self.head:
            return [name.removeprefix(f"{revision}:") for name in search(revision, among)]
        if self.staged or among:
            return search("--cached" if self.staged else "--untracked", among)
        # The index is much faster to search than the files themselves, and only these differ from it.
        differ = {name[2:] for name in self.listed if name[0] not in "HS" and not name.endswith("/")}
        return sorted({*search("--cached")} - differ | {*(search("--untracked", sorted(differ)) if differ else ())})

    def mentions(self, names):
        """(path, line) of every place that uses one of the names as a word, by name. Git only finds the files:
        reporting every match takes it minutes on a file with one very long line."""
        found = defaultdict(list)
        for path, raw in self.after(self.grep(sorted(names), "-w")).items():
            for number, line in enumerate(decoded(raw).split("\n"), 1):
                for word in WORD.findall(line):
                    if word in names:
                        found[word].append((path, number))
        return found

    @cached_property
    def name_parts(self):
        return {part for path in self.files for part in re.split(r"[/.]", path)}

    def declared_packages(self, language):
        manifests = [path for path in self.files if re.fullmatch(language.manifests, path.rpartition("/")[2])]
        return {package_key(word) for raw in self.after(manifests).values()
                for word in re.findall(r"[\w@./-]+", re.sub(r"([\w.-]+)\[([\w-]+)", r"\1 \1-\2", decoded(raw)))
                } if manifests else None  # the extra in "imageio[ffmpeg]" is usually the package "imageio-ffmpeg"

    def unknown_imports(self, imports):
        """Of (language, name) pairs, the packages no manifest declares and nothing else in the project mentions."""
        declared, unknown = {}, set()
        for language, name in imports:
            if language.builtin(name):
                continue
            if language.name not in declared:
                declared[language.name] = self.declared_packages(language)
            known = declared[language.name]
            parts = name.split(language.separator)
            package = "/".join(parts[:2]) if name.startswith("@") else parts[0]
            keys = {package_key(package), package_key(language.packages.get(package, package))}
            if known is None or package in self.name_parts or any(
                    key == word or key.startswith(f"{word}/") or language.separator == "." and key in word.split("-")
                    for key in keys for word in known):
                continue
            if not self.grep([package], "-w", base=True):
                unknown.add((language.name, name))
        return unknown
