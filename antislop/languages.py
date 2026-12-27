"""Languages are data: a grammar, query files that name its syntax, and where its dependencies are declared.

Adding a language means adding a query file, which also lists the language's own words, and an entry here. Rules never look at a language's syntax.
"""

import re
import sys
from codecs import BOM_UTF8
from dataclasses import dataclass, field
from functools import cache, cached_property
from pathlib import Path, PurePosixPath

from tree_sitter import Parser, Query
from tree_sitter_language_pack import get_language


@dataclass(eq=False)
class Language:
    name: str
    grammar: str
    queries: tuple = ()  # the grammar's own query file, unless it shares others
    manifests: str = ""  # a regular expression for the names of files that declare dependencies
    separator: str = "/"  # what splits an import into a package and the parts below it
    builtin: object = lambda name: False  # standard library modules and paths inside the project
    packages: dict = field(default_factory=dict)  # packages whose import name differs from their own
    prepare: object = lambda source: source  # makes a dialect readable for the grammar without moving anything

    @cached_property
    def text(self):
        folder = Path(__file__).parent / "queries"
        return "\n".join((folder / f"{name}.scm").read_text(encoding="utf-8") for name in self.queries or (self.grammar,))

    @cached_property
    def compiled(self):
        return Parser(get_language(self.grammar)), Query(get_language(self.grammar), self.text)

    @cached_property
    def words(self):
        """The language's own words, from lines such as `; print: puts|warn` in its query file."""
        words = {}
        for kind, pattern in re.findall(r"^; (\w+): (.+)$", self.text, re.MULTILINE):
            words[kind] = f"{words[kind]}|{pattern}" if kind in words else pattern
        return words

    @cache
    def fill(self, shape, flags=0):
        """Compile a shared pattern, in which <print> stands for the words this language has for printing."""
        return re.compile(re.sub(r"(?<!\?P)<(\w+)>", lambda match: f"(?:{self.words.get(match[1], '(?!)')})", shape), flags)


NODE = frozenset("""assert async_hooks buffer child_process cluster console constants crypto dgram diagnostics_channel dns
domain events fs http http2 https inspector module net os path perf_hooks process punycode querystring readline repl
stream string_decoder sys timers tls trace_events tty url util v8 vm wasi worker_threads zlib""".split())
IMPORT_NAMES = {
    "attr": "attrs", "botocore": "boto3", "bs4": "beautifulsoup4", "Crypto": "pycryptodome", "cv2": "opencv-python", "dateutil": "python-dateutil",
    "dotenv": "python-dotenv", "fitz": "pymupdf", "git": "gitpython", "github": "pygithub", "jose": "python-jose",
    "jwt": "pyjwt", "magic": "python-magic", "MySQLdb": "mysqlclient", "OpenSSL": "pyopenssl", "PIL": "pillow",
    "pkg_resources": "setuptools", "serial": "pyserial", "skimage": "scikit-image", "sklearn": "scikit-learn",
    "usb": "pyusb", "yaml": "pyyaml", "zmq": "pyzmq",
}
R_PACKAGES = frozenset("""base compiler datasets graphics grDevices grid methods parallel splines stats stats4 tcltk tools
utils""".split())


def node_builtin(name):
    return name[0] in "./~#" or name.startswith(("node:", "bun:", "virtual:", "@/")) or name.split("/")[0] in NODE


def bats(source):
    """Write `@test "some name" {` as a function, which is what the grammar knows."""
    return re.sub(r'^@test (["\'])(.*)\1 *\{', lambda match: f"test_{re.sub(r'[^A-Za-z0-9_]', '_', match[2])}(){{".ljust(len(match[0])),
                  source, flags=re.MULTILINE)


def javascript(name, grammar, *queries):
    return Language(name, grammar, queries, r"(package|deno|tsconfig.*|jsr)\.jsonc?", builtin=node_builtin)


PYTHON = Language("Python", "python", (), r"pyproject\.toml|setup\.(py|cfg)|Pipfile|environment\.ya?ml|.*requirements.*\.(txt|in)", ".",
                  lambda name: name.split(".")[0] in sys.stdlib_module_names, IMPORT_NAMES)
JAVASCRIPT = javascript("JavaScript", "javascript")
TYPESCRIPT = javascript("TypeScript", "typescript", "javascript", "typescript")
TSX = javascript("TypeScript", "tsx", "javascript", "typescript")
GO = Language("Go", "go", (), r"go\.mod", "\0", lambda name: "." not in name.split("/")[0])
JAVA = Language("Java", "java")
RUST = Language("Rust", "rust", (), r"Cargo\.toml", "::",
                lambda name: name in ("std", "core", "alloc", "crate", "self", "super", "proc_macro", "test") or name[0].isupper())
CSHARP, RUBY, PHP, KOTLIN = Language("C#", "csharp"), Language("Ruby", "ruby"), Language("PHP", "php"), Language("Kotlin", "kotlin")
SWIFT, SCALA, ELIXIR = Language("Swift", "swift"), Language("Scala", "scala"), Language("Elixir", "elixir")
LUA, BASH = Language("Lua", "lua"), Language("Bash", "bash", prepare=bats)
PERL = Language("Perl", "perl", prepare=lambda source: f"{source}\n")  # its grammar never returns from `a#` at the end of a file
C, CPP = Language("C", "c"), Language("C++", "cpp", ("c", "cpp"))
DART = Language("Dart", "dart", (), r"pubspec\.yaml")
R = Language("R", "r", (), r"DESCRIPTION|renv\.lock", builtin=R_PACKAGES.__contains__)

SUFFIXES = {
    ".py": PYTHON, ".pyi": PYTHON, ".js": JAVASCRIPT, ".jsx": JAVASCRIPT, ".mjs": JAVASCRIPT, ".cjs": JAVASCRIPT,
    ".ts": TYPESCRIPT, ".mts": TYPESCRIPT, ".cts": TYPESCRIPT, ".tsx": TSX, ".go": GO, ".java": JAVA,
    ".rs": RUST, ".cs": CSHARP, ".rb": RUBY, ".rake": RUBY, ".php": PHP, ".kt": KOTLIN, ".kts": KOTLIN,
    ".swift": SWIFT, ".c": C, ".h": CPP, ".cc": CPP, ".cpp": CPP, ".cxx": CPP, ".hh": CPP, ".hpp": CPP, ".scala": SCALA, ".sbt": SCALA,
    ".dart": DART, ".ex": ELIXIR, ".exs": ELIXIR, ".lua": LUA, ".R": R, ".r": R, ".sh": BASH, ".bash": BASH, ".bats": BASH,
    ".pl": PERL, ".pm": PERL, ".t": PERL,
}


def decoded(raw):
    return raw.removeprefix(BOM_UTF8).decode("utf-8", "replace")  # some editors on Windows start files with this mark


def language_of(path):
    return SUFFIXES.get(PurePosixPath(path).suffix)
