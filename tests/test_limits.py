"""The limits a project sets in antislop.toml."""

import time
import unittest

from support import Project

from antislop.limits import SETTINGS, declared, matches

APP = "def f(x):\n    return x * 2\n"


class LimitTests(unittest.TestCase):
    def check(self, settings, before, after, *expected):
        """Expect (rule, path, line) for a change in a project with these settings."""
        with self.subTest(settings, after=after), Project({SETTINGS: settings, "app.py": APP, **before}) as project:
            project.write(after)
            found = project.review()["findings"]
            self.assertEqual([(item["rule"], item["path"], item["line"]) for item in found], list(expected))
            return [item["message"] for item in found]

    def test_protected_files(self):
        limit = '[[protect]]\nfiles = ["migrations/", "*.lock", "!migrations/draft.sql"]\nreason = "Migrations have run already."\n'
        files = {"migrations/a/1.sql": "one\n", "migrations/draft.sql": "one\n", "x/some.lock": "one\n"}
        messages = self.check(limit, files, {"migrations/a/1.sql": "two\n"}, ("protected-file", "migrations/a/1.sql", 1))
        self.assertEqual(messages, ["migrations/a/1.sql is protected: Migrations have run already."])
        self.check(limit, files, {"x/some.lock": None}, ("protected-file", "x/some.lock", 1))
        self.check(limit, files, {"migrations/a/1.sql": None, "other.sql": "one\n"}, ("protected-file", "migrations/a/1.sql", 1))
        self.check(limit, files, {"migrations/2.sql": "new\n", "migrations/draft.sql": "two\n", "app.py": APP + "\n"})

    def test_forbidden_code(self):
        limit = '[[forbid]]\ntext = ["print(", "eval"]\n[[forbid]]\ntext = "sleep("\nfiles = ["tests/", "*.sql"]\n'
        old = {"old.py": "print(1)\n"}
        self.check(limit, old, {"app.py": APP + "\n\nprint(2)\npprint(3)\nevaluate(4)\n"}, ("forbidden-code", "app.py", 5))
        self.check(limit, old, {"old.py": None, "new.py": "x = 1\nprint(1)\n"})  # moved
        self.check(limit, old, {"old.py": "print(1, 2)\n"})  # edited
        self.check(limit, old, {"old.py": "x = 1\nprint(1)\nprint(2)\n"}, ("forbidden-code", "old.py", 3))
        self.check(limit, old, {"notes.md": "Do not use eval.\n", "app.py": APP + "\n\nsleep(1)\n"})
        self.check(limit, old, {"tests/a.py": "x = 1\nsleep(1)\n", "a.sql": "sleep(1)\n"},
                   ("forbidden-code", "a.sql", 1), ("forbidden-code", "tests/a.py", 2))
        everywhere = '[[forbid]]\ntext = "sleep("\nfiles = ["*"]\n'
        self.check(everywhere, {}, {SETTINGS: everywhere + "# never sleep()\n", "app.py": None})  # the limit itself

    def test_files_that_change_together(self):
        limit = '[[together]]\nwhen = "*.py"\nchange = ["NEWS.md", "docs/"]\n'
        files = {"NEWS.md": "one\n", "a.txt": "one\n"}
        messages = self.check(limit, files, {"app.py": APP + "\n"}, ("missing-companion", "app.py", 1))
        self.assertEqual(messages, ["This change also needs NEWS.md or docs/"])
        self.check(limit, files, {"app.py": APP + "\n", "NEWS.md": None}, ("missing-companion", "app.py", 1))
        self.check(limit, files, {"app.py": APP + "\n", "NEWS.md": "two\n"})
        self.check(limit, files, {"app.py": APP + "\n", "docs/new.md": "two\n"})
        self.check(limit, files, {"a.txt": "two\n"})
        self.check(limit, {**files, "b.py": APP}, {"b.py": None, "app.py": None}, ("missing-companion", "app.py", 1))

    def test_new_dependencies(self):
        limit = '[dependencies]\nallow = ["@types/*"]\n'
        files = {"package.json": '{"dependencies": {"react": "1"}}', "web/package.json": '{\n  "devDependencies": {}\n}'}
        change = '{\n  "devDependencies": {\n    "react": "2",\n    "@types/a": "1",\n    "own": "workspace:*",\n    "left-pad": "1"\n  }\n}'
        messages = self.check(limit, files, {"web/package.json": change}, ("new-dependency", "web/package.json", 6))
        self.assertEqual(messages, ["left-pad is a new dependency"])
        self.check(limit, files, {"package.json": '{"scripts": {"a": "b"}, "dependencies": {"react": "3"}}'})
        self.check(limit, {"requirements.txt": "a_b\n"}, {"requirements.txt": "A-b\n"})  # another spelling
        self.check("[[forbid]]\ntext = 'x9'\n", files, {"web/package.json": change})
        self.check(limit, files, {"web/package.json": None, "package.json": '{"dependencies": {"new\\u0061": "1"}}'}, ("new-dependency", "package.json", 1))
        both = {"a/package.json": '{"dependencies": {"x9": "1"}}', "package.json": '{"dependencies": {"x9": "1"}}'}
        self.check(limit, {}, both, ("new-dependency", "package.json", 1))  # once, at the top

    def test_every_way_to_declare_dependencies(self):
        for path, text in {
            "package.json": '{"name": "x", "version": "1", "scripts": {"q": "r"}, "peerDependencies": {"a": "1", "b": "2"}, "optionalDependencies": {}}',
            "composer.json": '{"require": {"a": "1"}, "require-dev": {"b": "1"}, "autoload": {"psr-4": {"x": "y"}}}',
            "vcpkg.json": '{"dependencies": ["a", {"name": "b"}]}',
            "pyproject.toml": '[project]\nname = "x"\ndependencies = ["a>=1"]\n[dependency-groups]\ndev = ["b[extra]"]\n',
            "x/pyproject.toml": '[tool.poetry.dependencies]\npython = "3"\na = "1"\n[tool.poetry.group.dev.dependencies]\nb = "1"\n',
            "Cargo.toml": '[dependencies]\na = "1"\nown = { path = "../own" }\n[target.x.dev-dependencies]\nb = { version = "1" }\n',
            "Pipfile": '[packages]\na = "*"\n[dev-packages]\nb = "*"\n',
            "gradle/libs.versions.toml": '[versions]\nx = "1"\n[libraries]\na = { module = "g:a" }\nb = "g:b:1"\n',
            "requirements-dev.txt": "# x\na==1\n-r other.txt\nb[extra] ; python_version > '3'\n",
            "requirements.in": "a\nb\n",
            "go.mod": "module x.com/x\n\ngo 1.22\n\nrequire g.com/a v1\n\nrequire (\n\tg.com/b/v2 v2.0.0\n\tg.com/c v1.0.0 // indirect\n)\n",
            "pom.xml": "<artifactId>x</artifactId><dependency>\n<groupId>g</groupId>\n<artifactId>a</artifactId></dependency><dependency><groupId>g</groupId><!-- x --><artifactId>b</artifactId></dependency>",
            "app/build.gradle.kts": 'dependencies {\n  implementation("g:a:1.0")\n  testImplementation("g:b")\n}\n',
            "Gemfile": 'source "https://x.org"\ngem "a", "~> 1"\n  gem \'b\'\n',
            "x.gemspec": 's.name = "x"\ns.add_dependency "a", "1"\ns.add_development_dependency("b")\n',
            "x.csproj": '<PackageReference Include="a" Version="1" />\n<PackageReference Condition="x" Include="b" />\n<Compile Include="c.cs" />',
            "Directory.Packages.props": '<PackageVersion Include="a" Version="1" />\n<PackageVersion Include="b" Version="1" />',
            "x.fsproj": '<PackageReference Include="a" />\n<PackageReference Include="b" />',
            "x.vbproj": '<PackageReference Include="a" />\n<PackageReference Include="b" />',
            "Package.swift": '.package(url: "https://g.com/a", from: "1"),\n.package(name: "x", url: "https://g.com/b", from: "1"),\n.package(path: "../c")',
            "pubspec.yaml": "name: x\ndependencies:\n  a: ^1\n\ndev_dependencies:\n  b:\n    git: x\n\nflutter:\n  assets: y\n",
            "mix.exs": 'defp deps do\n  [{:a, "~> 1"}, {:b, github: "x/b"}, {:a, git: "x"}]\nend\n[{:ok, value}]\n',
            "build.sbt": 'libraryDependencies += "g" %% "a" % "1"\nlibraryDependencies += "g" % "b" % version\n',
            "cpanfile": "requires 'a', '1';\n  test_requires \"b\";\n",
            "x-1.rockspec": 'package = "x"\ndependencies = {\n  "a >= 5.1"\n}\ntest_dependencies = { "b" }\n',
            "local/package.json": '{"dependencies": {"a": "1", "b": "1", "c": "file:x", "d": "link:x", "e": "portal:x", "f": "path:x", "g": "../x"}}',
        }.items():
            with self.subTest(path):
                self.assertEqual({name.rpartition("/")[2].rpartition(":")[2] if "v2" not in name else "b" for name in declared(path, text.encode())}, {"a", "b"})
        self.assertEqual(declared("DESCRIPTION", b"Package: x\nDepends: R (>= 4)\nImports:\n    cli (>= 1.0),\n    glue\nSuggests: knitr\nLinkingTo: cpp11\nTitle: Some Words\n"),
                         {"cli", "glue", "knitr", "cpp11"})
        self.assertIsNone(declared("app.py", b"x"))
        self.assertEqual(declared("package.json", b"{ broken"), set())
        self.assertEqual(declared("package.json", b'\xef\xbb\xbf{"dependencies": {"a": "1"}}'), {"a"})

    def test_long_names_take_no_time(self):
        start = time.perf_counter()
        for path in ("package.json", "pubspec.yaml", "pom.xml", "DESCRIPTION"):
            declared(path, b'{"' + b"a" * 5000 + b'": {}}')
            declared(path, b"dependencies:\n" + b" \n" * 5000 + b"<dependency>" * 500 + b"Imports:\n" + b" a\n" * 5000)
        self.assertLess(time.perf_counter() - start, 5)

    def test_a_change_cannot_lift_its_own_limits(self):
        limit = '[[protect]]\nfiles = "*.sql"\n'
        files, lifted = {"a.sql": "one\n"}, ("loosened-config", SETTINGS, 1)
        broken = ("protected-file", "a.sql", 1)
        self.check(limit, files, {"a.sql": "two\n", SETTINGS: None}, broken, lifted)
        self.check(limit, files, {"a.sql": "two\n", SETTINGS: '[[protect]]\nfiles = "b.sql"\n'}, broken, lifted)
        self.check(limit, files, {"a.sql": "two\n", SETTINGS: "broken ["}, broken, lifted)
        self.check(limit, files, {SETTINGS: "# more\n" + limit + "[dependencies]\n"})
        self.check("", files, {"a.sql": "two\n", SETTINGS: limit}, broken)

    def test_rules_and_groups(self):
        slop = {"app.py": APP + "\n\ndef g(x):\n    if x > 37:\n        return 1\n    try:\n        return f(x)\n    except Exception:\n        pass\n"}
        quiet, hidden, number = "[rules]\noff = ['unused-function']\n", ("hidden-error", "app.py", 10), ("magic-number", "app.py", 6)
        self.check(quiet, {}, slop, hidden)
        self.check("\ufeff" + quiet, {}, slop, hidden)  # as some editors on Windows write it
        self.check(quiet + "on = ['magic-number']\n", {}, slop, number, hidden)
        self.check("[rules]\noff = 'errors'\non = 'optional'\n", {}, slop, number)
        with Project({"app.py": APP}) as project:
            project.write(slop)
            found = lambda *options: [item["rule"] for item in project.review(*options)["findings"]]
            self.assertEqual(found("--on", "magic-number", "--skip", "unused-function"), ["magic-number", "hidden-error"])
            self.assertEqual(found("--only", "magic-number"), ["magic-number"])
            self.assertEqual(found("--only", "errors", "--skip", "unused-function"), ["hidden-error"])

    def test_exceptions(self):
        quiet = "[rules]\noff = ['unused-function']\n"
        slop = "def g(x):\n    try:\n        return f(x)\n{}    except Exception:{}\n        pass\n"
        hidden = ("hidden-error", "tools/a.py", 4)
        self.check(quiet + "[[allow]]\nrules = 'errors'\nfiles = 'tools/'\n", {}, {"tools/a.py": slop.format("", ""), "b.py": slop.format("", "")}, ("hidden-error", "b.py", 4))
        for reason in ("hidden-error - the cache is rebuilt", "errors: the cache is rebuilt", "narration, hidden-error -- the cache is rebuilt"):
            self.check(quiet, {}, {"tools/a.py": slop.format("", f"  # antislop: allow {reason}")})
            self.check(quiet, {}, {"tools/a.py": slop.format(f"    # antislop: allow {reason}\n", "")})
        for reason in ("hidden-error", "hidden-error -", "narration - it is short"):
            self.check(quiet, {}, {"tools/a.py": slop.format("", f"  # antislop: allow {reason}")}, hidden)
        with Project({"a.py": "x = 1\n"}) as project:
            project.write({"a.py": slop.format("", "  # antislop: allow errors - the cache is rebuilt")})
            self.assertIn("0 findings in 1 changed file (uncommitted changes) · 1 allowed", project.run("--skip", "unused-function")[1])

    def test_sizes(self):
        long = {"app.py": "def f(x):\n" + "".join(f"    x = load(x, {number})\n" for number in range(30)) + "    return x\n"}
        self.check("", {}, long)
        self.check("[sizes]\nfunction-lines = 20\n", {}, long, ("overgrown-function", "app.py", 1))
        self.check("[sizes]\nfile-lines = 25\n", {}, long, ("long-file", "app.py", 1))
        self.check("[rules]\non = 'long-line'\n[sizes]\nline-length = 20\n", {}, {"app.py": APP + "\n\nLIMIT = 1000 + 1000 + 1000\n"}, ("long-line", "app.py", 5))

    def test_a_change_cannot_loosen_its_own_review(self):
        slop = "def f(x):\n    try:\n        return load(x)\n    except Exception:\n        pass\n"
        hidden, loosened = ("hidden-error", "app.py", 4), ("loosened-config", SETTINGS, 1)
        for looser in ("[rules]\noff = 'hidden-error'\n", "[[allow]]\nrules = 'hidden-error'\n"):
            self.check("[sizes]\n", {}, {"app.py": slop, SETTINGS: looser}, loosened, hidden)
        self.check("[rules]\non = 'open-task'\n", {}, {"app.py": APP + "# TODO: more\n", SETTINGS: None}, loosened, ("open-task", "app.py", 3))
        self.check("[sizes]\nfile-lines = 20\n", {}, {SETTINGS: "[sizes]\nfile-lines = 30\n"}, loosened)
        self.check("[rules]\noff = 'hidden-error'\n", {}, {"app.py": slop, SETTINGS: "[sizes]\nfile-lines = 30\n"}, hidden)  # stricter
        with Project({"app.py": APP}) as project:
            project.write({SETTINGS: "[rules]\noff = 'errors'\n"})
            self.assertIn("antislop.toml is new and makes this review less strict", project.run()[1])

    def test_settings_that_make_no_sense(self):
        for settings, problem in {"[[protec]]\nfiles = 'a'\n": "not protec", "[protect]\nfiles = 'a'\n": "not protect",
                                  "[[protect]]\nreason = 'a'\n": "protect needs files", "[[forbid]]\ntext = 'a'\nfile = 'b'\n": "does not know file",
                                  "[[forbid]]\ntext = 1\n": "text in forbid", "[[protect]]\nfiles = ''\n": "files in protect",
                                  "protect = 1": "not protect", "protect = [1]": "not protect", "[[forbid]]\ntext = [1]\n": "text in forbid",
                                  "[[forbid]]\ntext = 'a'\nreason = ['a', 'b']\n": "reason in forbid has to be text\n",
                                  "[rules]\non = 'narative'\n": "no rule or group narative", "[rules]\nof = 'narration'\n": "does not know of",
                                  "[sizes]\nfile-lines = 0\n": "file-lines has to be a number", "[sizes]\nfile-lines = '9'\n": "file-lines has to be a number",
                                  "[sizes]\nlines = 9\n": "does not know lines", "[[allow]]\nfiles = 'a'\n": "allow needs rules",
                                  "x": "could not be read"}.items():
            with self.subTest(settings), Project({SETTINGS: settings, "app.py": APP}) as project:
                status, _, errors = project.run()
                self.assertEqual(status, 2)
                self.assertIn(problem, errors)

    def test_paths(self):
        for glob, path, expected in (("src/", "src/a/b.py", True), ("src/", "lib/src/b.py", True), ("/src/", "lib/src/b.py", False), ("*.py", "a/b.py", True),
                                     ("src", "src/a/b.py", True), ("src/", "src", False), ("a/b", "a/b/c.py", True), ("a/[id].ts", "a/[id].ts", True),
                                     ("a/*.py", "a/b/c.py", False), ("a/**/c.py", "a/c.py", True), ("**/c/", "a/b/c/d", True),
                                     ("/a.py", "b/a.py", False), ("a.py", "aXpy", False), ("a?.py", "ab.py", True)):
            with self.subTest(glob=glob, path=path):
                self.assertEqual(matches(path, [glob]), expected)
        self.assertTrue(matches("a.py", ["!b.py"]))
        self.assertFalse(matches("b.py", ["*.py", "!b.py"]))


if __name__ == "__main__":
    unittest.main()
