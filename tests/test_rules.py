"""Special cases of the rules, and similar code they must leave alone. `test_languages.py` checks each rule in each language."""

import unittest

from support import Project, RuleCase
from test_languages import SAMPLES, app_with, with_test

from antislop import facts

APP = "def f(x):\n    return x * 2\n"


class RuleTests(RuleCase):
    def added(self, language, code, *expected):
        """Expect these rules for a new function with some statements."""
        sample = SAMPLES[language]
        name = sample["files"][0]
        self.check({name: sample["app"].format("")}, {name: app_with(sample, code)}, *expected)

    def change_test(self, language, change, *expected, old="{}", mark=""):
        """Expect these rules when a test changes. In both versions, {} stands for its check."""
        sample = SAMPLES[language]
        name, test = sample["files"]
        old, new = (with_test(sample, code.replace("{}", sample["exact"]), mark) for code, mark in ((old, ""), (change, mark)))
        self.check({name: sample["app"].format(""), test: old}, {test: new}, *expected)

    def test_comments(self):
        for rule, texts in {
            "placeholder": ("In a real implementation, this would call the API", "In production, this would call the API", "TODO: implement", "Placeholder implementation"),
            "edit-note": ("Refactored to avoid a loop", "Now uses a map instead of the old slice", "Updated the retry count"),
        }.items():
            for text in texts:
                self.added("Python", f"# {text}\nrun(x)", rule)

    def test_comments_that_name_something(self):
        for text in ("`run total`.", "run.2: total"):
            self.added("Python", f"# {text}\nrun(total)")
        self.added("Python", "# Run the total\nrun(total)", "narration")

    def test_errors_that_are_not_hidden(self):
        cases = {
            "expected error": ("Python", "try:\n    save(x)\nexcept KeyError:\n    pass"),
            "cleanup": ("Python", "try:\n    handle.close()\nexcept Exception:\n    pass"),
            "cleanup promise": ("TypeScript", "client.close().catch(() => {});"),
            "helper tells its caller": ("TypeScript", "try { return JSON.parse(x); } catch { return undefined; }"),
            "reported after printing": ("Java", "try { save(x); } catch (IOException e) { e.printStackTrace(); return false; }"),
            "expected exception": ("Java", "try { a(x); b(x); } catch (NotFoundException e) { return null; }"),
            "failure reported as false": ("TypeScript", "try { save(x); check(x); return true; } catch { return false; }"),
            "stated decision": ("TypeScript", "try { save(x); } catch { /* the client closed the stream */ }"),
        }
        for language, code in cases.values():
            self.added(language, code)
        several = "try:\n    a = load(x)\n    save(a)\nexcept Exception:\n    return None"
        self.added("Python", several, "hidden-error")
        self.check({"app.py": APP}, {"tests/helpers.py": app_with(SAMPLES["Python"], several)})

    def test_words_that_only_look_like_a_placeholder(self):
        for text in ("Wait in real time until an app creates the file", "In production this would be an error",
                     "Kept for backwards compatibility with version 1"):
            self.added("Python", f"# {text}\nrun(x)")

    def test_suppressions_that_are_fine(self):
        for language, code in {"Python": "y = run(x)  # type: ignore[assignment]\nz = run(y)  # noqa: E501", "Go": "run(x) //nolint:errcheck",
                               "TypeScript": "// eslint-disable-next-line no-console\nconst y = run(x) as number;",
                               "Java": "@SuppressWarnings(\"unchecked\") int y = run(x);"}.items():
            self.added(language, code)
        self.added("TypeScript", "// @ts-ignore - the server package is built later\nrun(x);")
        self.added("TypeScript", "// @ts-ignore\nrun(x);", "blanket-suppression")

    def test_checks_of_removed_fields_are_expected_to_go(self):
        app = "def f(x):\n    return {'total': x * 2, 'tokens': x}\n"
        less = "def test_f():\n    assert f(2)['total'] == 4\n"
        files = {"app.py": app, "test_app.py": less + "    assert f(2)['tokens'] == 2\n"}
        self.check(files, {"app.py": app.replace(", 'tokens': x", ""), "test_app.py": less})
        self.check(files, {"test_app.py": less}, "weakened-test")

    def test_other_values(self):
        for language, other in {"Python": "assert load_total(2) == 5", "TypeScript": "expect(loadTotal(2)).toBe(5);",
                                "Go": "if LoadTotal(2) != 5 {\n    t.Error(\"wrong\")\n}"}.items():
            self.change_test(language, other, "changed-expectation")

    def test_other_values_in_other_places(self):
        for language, old, new in (
            ("Python", "assert load_total(2) == [1, 2]", "assert load_total(2) == [1]"), ("Python", "assert load_total(2) == 'four rows'", "assert load_total(2) == 'five rows'"), ("Python", "assert load_total(2) is True", "assert load_total(2) is False"),
            ("Python", "expected = 4\nassert load_total(2) == expected", "expected = 5\nassert load_total(2) == expected"),
            ("Python", "with pytest.raises(ValueError):\n    load_total(2)", "with pytest.raises(TypeError):\n    load_total(2)"),
            ("TypeScript", "expect(loadTotal(2)).toBeTruthy();", "expect(loadTotal(2)).toBeFalsy();"),
            ("Go", "want := 4\nif LoadTotal(2) != want {\n    t.Error(\"wrong\")\n}", "want := 5\nif LoadTotal(2) != want {\n    t.Error(\"wrong\")\n}"),
        ):
            self.change_test(language, new, "changed-expectation", old=old)
        self.change_test("Python", "assert load_total([1, 3]) == 4", old="assert load_total([1, 2]) == 4")

    def test_other_values_in_tables(self):
        python = "@pytest.mark.parametrize('x, expected', [(2, 4), (3, 6)])\ndef test_total(x, expected):\n    assert load_total(x) == expected\n"
        script = "test.each([[2, 4], [3, 6]])('total', (x, expected) => {\n  expect(loadTotal(x)).toBe(expected);\n});\n"
        go = 'package app\n\nfunc TestTotal(t *testing.T) {\n\tfor _, c := range []struct{ in, want int }{{2, 4}, {3, 6}} {\n\t\tif LoadTotal(c.in) != c.want {\n\t\t\tt.Fatal("wrong")\n\t\t}\n\t}\n}\n'
        sharp = "class AppTests {\n  [Theory, InlineData(2, 4), InlineData(3, 6)]\n  public void Total(int x, int expected) {\n    Assert.Equal(expected, LoadTotal(x));\n  }\n}\n"
        for name, test in (("test_app.py", python), ("app.test.ts", script), ("app_test.go", go), ("AppTests.cs", sharp)):
            self.check({name: test}, {name: test.replace("3, 6", "3, 7")}, "changed-expectation")
            self.check({name: test}, {name: test.replace("3, 6", "4, 6")})  # another input

    def test_functions_inside_do_not_count_as_lines(self):
        inner = "".join(f"  function part{number}() {{\n" + "    run(1);\n" * 45 + "  }\n" for number in range(3))
        self.check({"readme.txt": "x\n"}, {"app.js": f"function create() {{\n{inner}}}\n"}, skip=("unused-function", "copied-function"))
        self.check({"readme.txt": "x\n"}, {"app.js": "function create() {\n" + inner + "  run(1);\n" * 101 + "}\n"}, "overgrown-function", skip=("unused-function", "copied-function"))

    def test_false_alarms_from_agent_commits(self):
        route = "export class Api {\n  @Get('x') @Auth()\n  @Role('admin')\n  // why\n  async listItems(@Req() req: Request) {\n    return load(req);\n  }\n}\n"
        swift = "func f(a: Int?, b: Int?) {\n  if let a {\n    run(a)\n  } else if let b {\n    stop(b)\n  }\n}\n"
        rust = "fn poll(x: R) {\n    match next(x) {\n        Ok(v) => run(v),\n        Err(e) if e.pending() => {}\n        Err(e) => stop(e),\n    }\n}\n"
        spy = "test('a', () => {\n  %sexpect(load()).toBe(1);\n});\n"
        for name, old, new, *expected in (
            ("api.ts", "", route), ("a.swift", "", swift), ("a.rs", "", rust), ("a.rs", "", rust.replace(" if e.pending()", ""), "hidden-error"),
            ("a.py", "", "ESCAPES = {'\"': 1, \"'\": 2, \"p'\": 3, \"p''\": 4}\n"), ("a.py", "", "ESCAPES = {'a': 1, \"a\": 2}\n", "repeated-key"),
            ("a.test.js", spy % "", spy % "vi.spyOn(console, 'error').mockImplementation(() => {});\n  "),
            ("a.test.js", spy % "", spy % "vi.spyOn(api, 'error').mockImplementation(() => {});\n  ", "mocked-test"),
            ("tests/a_test.py", "def test_a():\n    assert near(1, places=2)  # delta: .\n", "def test_a():\n    assert near(1, places=2)  # delta: ..\n"),
            ("ATest.kt", "", "class ATest {\n    @AfterTest fun tearDown() = conn.close()\n}\n"),
            ("a.jsx", "", 'const a = <input placeholder="/home/operator/notes.txt" />;\n'),
            (".github/workflows/a.yml", "steps:\n", "steps:\n  - run: python collect.py\n    continue-on-error: true\n"),
        ):
            self.check({name: old} if old else {"readme.txt": "x\n"}, {name: new}, *expected, skip=() if name == "api.ts" else ("unused-function",))
        both = "def test_a(x):\n    if x:\n        tolerance = 2e-2\n    else:\n        tolerance = 1e-9\n    assert load(x) == approx(1, rel=tolerance)\n"
        self.check({"tests/a_test.py": both}, {"tests/a_test.py": both + "\n\ndef test_b():\n    assert load(2) == 2\n"})
        step = "def test_step():\n    text = open('merge.md').read()\n    assert 'run %s' in text\n"
        self.check({"merge.md": "run a\n", "test_step.py": step % "a"}, {"merge.md": "run b\n", "test_step.py": step % "b"})
        self.check({"a.py": "def load_all():\n    return 1\n", "docs/2026-12-01.md": "`load_all`\n"}, {"a.py": "x = 1\n"})

    def test_stray_files(self):
        for name in ("app.py.bak", "src/app.py~", "debug_login.py", "test_quick.py", "docs/LOGIN_FIX_SUMMARY.md", "app_old.py", "app copy.py", "app (1).py", "app 2.py",
                     "src/app.py-E", "server.log", "lib/__pycache__/app.pyc", "$L", "0", "check1.png", "tests/test_app.py-e", "docs/page$1.png"):
            self.check({"app.py": "x = 1\n", "src/app.py": "x = 1\n"}, {name: "y = 1\n"}, "stray-file")
        for name in ("tests/test_simple.py", "src/debug.py", "checkout.py", "SUMMARY.md", "user_old.py", "app_new.py", "tests/data/app.py.orig",
                     "docs/run.log", "src/routes/$id.tsx", "favicon.png", "assets/check1.png", "LICENSE", "chapter 2.md"):
            self.check({"app.py": "x = 1\n"}, {name: "y = 1\n"})
        self.check({"app.py": "x = 1\n"}, {"intro.png": "y", "README.md": "![](intro.png)\n"})
        self.check({"app.py": "x = 1\n", "app_old.py": "x = 1\n"}, {"app_old.py": "x = 2\n"})  # it was there already

    def test_conflict_markers(self):
        conflict = "a: 1\n<<<<<<< HEAD\nb: 1\n=======\nb: 2\n>>>>>>> other\n"
        self.check({"app.yml": "a: 1\n"}, {"app.yml": conflict}, "conflict-marker")
        self.check({"app.yml": "a: 1\n"}, {"app.yml": conflict.replace("\n", "\r\n")}, "conflict-marker")
        self.check({"app.yml": conflict}, {"app.yml": conflict + "c: 1\n"})
        self.check({"app.yml": "a: 1\n"}, {"app.yml": "a: 1\n>>>>>>> other\n"}, "conflict-marker")
        self.check({"a.txt": "a\n"}, {"README.md": f"```\nmake\n```\n{conflict}"}, "conflict-marker")
        self.check({"a.txt": "a\n"}, {"tests/test_app.py": conflict}, "conflict-marker")
        self.check({"a.txt": "a\n"}, {"tests/test_app.py": f"TEXT = \"\"\"\n{conflict}\"\"\"\n"})
        self.check({"app.yml": "a: 1\n"}, {"git.md": f"```\n{conflict}```\n", "tests/merge.txt": conflict, "app.yml": "a: |\n  <<<<<<< HEAD\n"})

    def test_test_switches(self):
        for name, line, *expected in (
            ("app.js", "if (process.env.NODE_ENV === 'test') run(1);", "test-switch"), ("app.js", "const env = { NODE_ENV: 'test' };"), ("app.js", "if (process.env.NODE_ENV === 'production') run(1);"),
            ("app.js", "if (isTest) {\n  run(1);\n}", "test-switch"), ("app.js", "if (isTestFile(path)) run(1);"), ("app.test.js", "if (process.env.NODE_ENV === 'test') run(1);"),
            ("app.py", "if 'pytest' in sys.modules:\n    run(1)", "test-switch"), ("app.py", "if self.is_testing:\n    run(1)", "test-switch"), ("app.py", "os.environ['TESTING'] = '1'"),
            ("config/app.py", "debug = os.getenv('TESTING')"), ("app.py", "debug = os.getenv('TESTING')", "test-switch"), ("app.py", "# if is_test: it would differ"),
            ("app.rb", "run(1) if Rails.env.test?", "test-switch"), ("app.php", "<?php\nif (app()->runningUnitTests()) {\n  run(1);\n}", "test-switch"), ("app.go", "package app\n\nfunc f() {\n\tif testing.Testing() {\n\t\trun(1)\n\t}\n}", "test-switch"),
            ("app.rs", "#[cfg(test)]\nmod tests {}"),
        ):
            self.check({"readme.txt": "x\n"}, {name: line + "\n"}, *expected)

    def test_ways_to_skip(self):
        python = "def test_total():\n    assert load_total(2) == 4\n"
        script = "test('total', () => {\n  expect(loadTotal(2)).toBe(4);\n});\n"
        go = 'package app\n\nfunc TestTotal(t *testing.T) {\n\tif LoadTotal(2) != 4 {\n\t\tt.Fatal("wrong")\n\t}\n}\n'
        pest = "<?php\nit('loads', function () {\n  expect(load(2))->toBe(4);\n});\n"
        ruby = "it 'loads' do\n  expect(load(2)).to eq(4)\nend\n"
        for name, test, old, new, *expected in (
            ("test_app.py", python, "def", "pytestmark = pytest.mark.skip\n\n\ndef", "skipped-test"), ("test_app.py", python, "def", "@pytest.mark.skipif(True, reason='')\ndef", "skipped-test"),
            ("test_app.py", python, "def", "@pytest.mark.skipif(WINDOWS, reason='')\ndef"), ("app_test.go", go, "package", "//go:build ignore\n\npackage", "skipped-test"),
            ("app.test.ts", script, "test(", "test.skipIf(true)(", "skipped-test"), ("app.test.ts", script, "test(", "test.skipIf(windows)("),
            ("app.test.ts", script, "', (", "', { skip: true }, (", "skipped-test"), ("AppTest.php", pest, "});", "})->skip();", "skipped-test"),
            ("app_spec.rb", ruby, "'loads'", "'loads', skip: true", "skipped-test"),
        ):
            self.check({name: test}, {name: test.replace(old, new)}, *expected)

    def test_changed_messages(self):
        self.change_test("Python", "assert load_total(2) == 4, 'not the right total'", old="assert load_total(2) == 4, 'not the total'")
        self.change_test("Python", "rate = 3\n{}".replace("{}", "assert load_total(2) == 5"), old="rate = 2\nassert load_total(2) == 4")

    def test_waits(self):
        for language, wait, expected in (
            ("Python", "while not ready():\n    time.sleep(1)", False), ("Python", "time.sleep(0)", False), ("Python", "time.sleep(delay)", False),
            ("Python", "clock = fake_clock()\ntime.sleep(5)", False), ("Python", "def slow():\n    time.sleep(5)\nstart(slow)", False),
            ("Python", "await asyncio.sleep(0.5)", True), ("Go", "time.Sleep(time.Second)", True), ("Go", "time.Sleep(interval * time.Second)", False),
            ("Go", "go func() {\n    time.Sleep(time.Second)\n}()", False), ("Swift", "try await Task.sleep(nanoseconds: 1_000_000)", True),
            ("Dart", "await Future<void>.delayed(Duration(seconds: 1));", True), ("C#", "await Task.Delay(TimeSpan.FromSeconds(1));", True),
        ):
            self.change_test(language, f"{wait}\n{{}}", *["fixed-wait"] * expected)

    def test_empty_results(self):
        for language, code, expected in (
            ("TypeScript", "const n = load(x).catch(() => []);", True), ("TypeScript", "if (!r.ok) {\n  fail(await r.text().catch(() => ''));\n}", False),
            ("TypeScript", "const n = await r.json().catch(() => ({}));\nif (r.status === 202) save(n);", False), ("TypeScript", "const n = await r.json().catch(() => []);", True),
            ("TypeScript", "for (;;) {\n  const n = await load(x).catch(() => '');\n  if (n) return n;\n}", False),
            ("Python", "while True:\n    try:\n        n = load(x)\n    except Exception:\n        n = []\n    show(n)", False),
            ("Python", "for x in items:\n    try:\n        n = load(x)\n    except Exception:\n        n = []\n    show(n)", True),
            ("TypeScript", "try { n = load(x); } catch { n = null; }", False), ("Ruby", "n = load(x) rescue []", True), ("Ruby", "n = load(x) rescue nil", False),
            ("Python", "try:\n    n = load(x)\nexcept Exception:\n    n = []  # a new user has no items yet", False),
            ("Python", "try:\n    n = load(x)\nexcept Exception:\n    logger.exception('no items')\n    n = []", False),
        ):
            self.added(language, code, *["hidden-error"] * expected)

    def test_claims_of_success(self):
        python = "try:\n    check(x)\n    save(x)\nexcept Exception as e:\n    logger.error(e)\n    return {}"
        for value, expected in (("{'success': True}", True), ("dict(ok=True, id=x)", True), ("True", True), ("{'status': 'ok'}", True),
                                ("{'success': False}", False), ("{'status': 'failed'}", False), ("fallback(x)", False)):
            self.added("Python", python.replace("{}", value), *["hidden-error"] * expected)
        for language, code in (("TypeScript", "try { save(x); } catch (e) { log(e); return { success: true, id: x }; }"),
                               ("Ruby", "begin\n  check(x)\n  save(x)\nrescue => e\n  log(e)\n  return { success: true }\nend"),
                               ("PHP", "try { save($x); } catch (\\Exception $e) { report($e); return ['success' => true]; }")):
            self.added(language, code, "hidden-error")
        self.added("Python", "try:\n    check(x)\n    return False\nexcept Exception as e:\n    logger.error(e)\n    return True")  # whether it fails

    def test_checks_that_never_fail(self):
        for language, checks in {
            "Python": ("assert True", "assert x == x", "self.assertTrue(True)", "self.assertEqual(4, 4)"), "Rust": ("assert!(true);", "assert_eq!(4, 4);"),
            "TypeScript": ("expect(true).toBe(true);", "expect(1).toEqual(1);", "expect(true).toBeTruthy();"), "Go": ("assert.True(t, true)",),
            "Java": ("assertTrue(true);", "assertEquals(4, 4);"), "Ruby": ("assert true", "expect(1).to eq(1)"), "Swift": ("XCTAssertTrue(true)",),
            "PHP": ("$this->assertTrue(true);",), "C++": ("EXPECT_TRUE(true);", "EXPECT_EQ(1, 1);"), "Elixir": ("assert true",),
            "C#": ("Assert.True(true);", "Assert.Equal(4, 4);"), "R": ("expect_true(TRUE)",), "Lua": ("assert.is_true(true)",), "Dart": ("expect(true, true);",),
        }.items():
            sample = SAMPLES[language]
            name, test = sample["files"]
            app = sample["app"].format("")
            for check in checks:
                self.check({name: app}, {test: with_test(sample, f"{sample['step'].format(1)}\n{check}")}, "empty-test")
                self.check({name: app, test: with_test(sample, sample["exact"])}, {test: with_test(sample, check)}, "weakened-test")
        for check in ("assert x == y", "assert done", "assert load(x) == load(x)", "assert not True", "check_total(x)\n    assert True"):
            self.check({"app.py": APP}, {"test_app.py": f"def test_load():\n    x = f(2)\n    {check}\n"})
        self.check({"app.py": APP}, {"test_app.py": "def test_load_does_not_fail():\n    f(2)\n    assert True\n"})

    def test_repeated_steps(self):
        steps = "\n".join(f"n{number} = store.load(x, {number}).strip()" for number in range(9))
        app = app_with(SAMPLES["Python"], steps)
        twice = app.replace("gather", "collect").replace("    n0", "".join(f"    run(x, {number})\n" for number in range(40)) + "    n0")
        self.check({"app.py": app}, {"app.py": app + twice}, "repeated-steps")
        self.check({"app.py": app + twice}, {"app.py": app + twice + "\nx = 1\n"})  # it was so before
        self.check({"app.py": app}, {"app.py": "x = 1\n", "other.py": twice})  # moved
        docs = '    """Load.\n\n' + "".join(f"    Line {number} tells how the store loads the value.\n" for number in range(12)) + '    """\n'
        documented = "def {0}(x):\n" + docs + "    return {0}_all(x)\n\n\n"
        self.check({"app.py": documented.format("load")}, {"app.py": documented.format("load") + documented.format("send")})
        fields = "return dict(\n" + "".join(f"    field_number_{number}=x.field_number_{number},\n" for number in range(9)) + ")"
        listed = app_with(SAMPLES["Python"], fields)
        self.check({"app.py": listed}, {"app.py": listed + listed.replace("gather", "collect").replace("    return dict", "".join(f"    run(x, {number})\n" for number in range(60)) + "    return dict")})

    def test_design(self):
        for language, code, *expected in (
            ("Python", "return True if x else False", "roundabout-condition"), ("TypeScript", "return x > 1 ? true : false;", "roundabout-condition"),
            ("Python", "if x:\n    return True\nreturn False", "roundabout-condition"), ("C", "if (x) {\n    return true;\n}\nreturn false;", "roundabout-condition"),
            ("Python", "if x:\n    return True\nif len(x) > 2:\n    return False\nreturn True"),  # one of several guards
            ("TypeScript", "return x ? true : other;"), ("Python", "if x:\n    # the same on purpose\n    run(1)\nelse:\n    run(1)"),
            ("TypeScript", "return x > 4 ? 0 : x > 3 ? 1 : x > 2 ? 2 : x > 1 ? 3 : 4;", "tangled-condition"), ("TypeScript", "return x > 3 ? 1 : x > 2 ? 2 : x > 1 ? 3 : 4;"),
            ("Python", "if (x and a) or (b and c) or (d and e):\n    run(1)", "tangled-condition"), ("Python", "if x and a and b and c and d and e:\n    run(1)"),
            ("Go", "if v, ok := m[1]; ok {\n    use(v)\n} else if v, ok := m[2]; ok {\n    use(v)\n} else {\n    use(v)\n}"),  # another v each time
            ("Python", "raise Exception('no')", "vague-error"), ("Java", 'throw new RuntimeException("no");'), ("Java", 'throw new Exception("no");', "vague-error"),
            ("Ruby", "raise Exception, 'no'", "vague-error"), ("PHP", "throw new \\Exception('no');", "vague-error"), ("Kotlin", 'throw Exception("no")', "vague-error"),
            ("C#", 'throw new Exception("no");', "vague-error"), ("C++", "throw std::exception();", "vague-error"), ("Dart", "throw Exception('no');"),
            ("Python", "a, b = run(x)\nreturn a"), ("Python", "global total\ntotal = run(x)"), ("Python", "x.total = run(x)\nx['total'] = run(x)"),
            ("Java", "total = run(x);"), ("Rust", "let mut total = run(x);\nrun(total);"),
            ("Dart", "if (x is int) {\n    run(1);\n} else if (x is String) {\n    run(2);\n}"), ("Perl", "return bless \\(my $total = run(1));"), ("TypeScript", "const { a, b } = run(x);\nreturn a;"), ("Bash", "IFS=,\nrun 1"), ("Lua", "total = run(x)"), ("R", "run(total <- 1)"),
        ):
            self.added(language, code, *expected)

    def test_values(self):
        for language, code, *expected in (
            ("Python", "x = x or True", "fixed-condition"), ("Python", "x = x or False\nx = x and True"), ("Lua", "run(x and true or false)"),
            ("Python", "run(x == x)", "self-comparison"), ("Python", "run(load() == load(), x + x)"), ("Python", "if x != x:\n    run(1)"),  # not a number
            ("Swift", "if case .some = x {\n} else {\n    run(1)\n}"), ("Python", "if False:  # makes this a generator\n    yield"),
            ("Python", "run({'a': 1, 'b': 2, 'a': 3})", "repeated-key"), ("TypeScript", "run({ a: 1, 'a': 2 });", "repeated-key"), ("Ruby", "run({a: 1, a: 2})", "repeated-key"),
            ("PHP", "run(['a' => 1, 'a' => 2]);", "repeated-key"), ("Lua", "run({a = 1, a = 2})", "repeated-key"), ("Dart", "run({'a': 1, 'a': 2});", "repeated-key"),
            ("Python", "run({x[0]: 1, x[0]: 2})"), ("Lua", "run({1, 1})"), ("Dart", "run({A.b: 1, A.c: 2});"),
        ):
            self.added(language, code, *expected)

    def test_rethrown_errors(self):
        for language, code, *expected in (
            ("TypeScript", "try { save(x); } catch (e) { throw new AppError('no'); }", "lost-cause"), ("TypeScript", "try { save(x); } catch { throw new AppError('no'); }", "lost-cause"),
            ("TypeScript", "try { save(x); } catch (e) { throw new AppError('no', { cause: e }); }"),
            ("TypeScript", "try { save(x); } catch (e) {\n  // the caller must not see the query\n  throw new AppError('no');\n}"),
            ("Java", 'try { save(x); } catch (IOException e) { throw new AppError("no"); }', "lost-cause"), ("Java", 'try { save(x); } catch (IOException e) { throw new AppError("no", e); }'),
            ("C#", 'try { Save(x); } catch (Exception e) { throw new AppError("no"); }', "lost-cause"), ("PHP", "try { save($x); } catch (Exception $e) { throw new AppError('no'); }", "lost-cause"),
            ("Kotlin", 'try { save(x) } catch (e: Exception) { throw AppError("no") }', "lost-cause"), ("Scala", 'try { save(x) } catch { case e: Exception => throw new AppError("no") }', "lost-cause"),
            ("Scala", 'try { save(x) } catch { case e: Exception => throw new AppError("no", e) }'),
            ("Go", 'if err := save(x); err != nil {\n    return errors.New("no")\n}', "lost-cause"), ("Go", 'if err := save(x); err != nil {\n    return fmt.Errorf("no: %w", err)\n}'),
            ("Java", "try { save(x); } catch (IOException e) { throw e; } catch (Exception e) { log.warn(e); }"),
        ):
            self.added(language, code, *expected)

    def test_functions_that_check_less(self):
        guard = "def f(x{}){}:\n    if x < 0:\n        raise ValueError('x must not be negative')\n    y = load(x)\n    return y\n"
        old = guard.format("", "")
        self.check({"app.py": old}, {"app.py": old.replace("    if x < 0:\n        raise ValueError('x must not be negative')\n", "")}, "removed-guard")
        moved = "def check(x):\n    if x < 0:\n        raise ValueError('x must not be negative')\n\n\ndef f(x):\n    check(x)\n    y = load(x)\n    return y\n"
        self.check({"app.py": old}, {"app.py": moved})
        inline = "function f(x) {\n  if (x < 0) { throw new Error('x must not be negative') }\n  return load(x);\n}\n"
        self.check({"app.js": inline}, {"app.js": inline.replace("function f(x) {", "function check(x) {") + "function f(x) {\n  check(x);\n  return load(x);\n}\n"})
        self.check({"app.py": old}, {"app.py": old.replace("must not be", "is")})
        caught = "def f(x):\n    try:\n        return load(x)\n    except {}:\n        return retry(x)\n"
        self.check({"app.py": caught.format("ValueError")}, {"app.py": caught.format("Exception")}, "widened-handler")
        self.check({"app.py": caught.format("ValueError")}, {"app.py": caught.format("(ValueError, KeyError)")})
        self.check({"app.py": caught.format("ValueError")}, {"app.py": caught.format("Exception").replace("return retry(x)", "log(x)\n        raise")})
        caught = "class App {\n  int F(int x) {\n    try {\n      return Read(x);\n    } catch%s {\n      return Retry(x);\n    }\n  }\n}\n"
        self.check({"App.cs": caught % " (IOException e)"}, {"App.cs": caught % ""}, "widened-handler")
        dart = "int f(int x) {\n  try {\n    return read(x);\n  } %s {\n    return retry(x);\n  }\n}\n"
        self.check({"app.dart": dart % "on FormatException catch (e)"}, {"app.dart": dart % "catch (e)"}, "widened-handler")
        scala = "object App {\n  def f(x: Int): Int = try { read(x) } catch {\n    case %s => retry(x)\n  }\n}\n"
        self.check({"App.scala": scala % "e: IOException"}, {"App.scala": scala % "NonFatal(e)"}, "widened-handler")
        for given in ("return x", "return {'ok': True}", "print('loading')\n    return 4"):
            self.check({"app.py": "def f(x):\n    a = load(x)\n    b = clean(a)\n    return b\n"}, {"app.py": f"def f(x):\n    {given}\n"}, "emptied-function")
        self.check({"app.sh": "usage() {\n  a=$(name)\n  echo \"$a\"\n  echo \"$1\"\n}\n"}, {"app.sh": "usage() {\n  echo \"$1\"\n}\n"})
        waits = "function f(x) {\n  if (x < 0) throw new Error(`No answer in ${%s} seconds`);\n  return load(x);\n}\n"
        self.check({"app.js": waits % "LIMIT"}, {"app.js": (waits % "x.limit").replace("throw new Error", "return failed")})
        for name, old, new, *expected in (
            ("app.py", "def f(x: int) -> str:\n    return load(x)\n", "def f(x: Any) -> str:\n    return load(x)\n", "loosened-type"),
            ("app.py", "def f(x: dict) -> str:\n    return load(x)\n", "def f(x: dict[str, Any]) -> str:\n    return load(x)\n"),
            ("app.py", "def f(x, y):\n    return load(x)\n", "def f(x: Any, y: int) -> Any:\n    return load(x)\n"),
            ("app.ts", "function f(x: number): string {\n  return load(x);\n}\n", "function f(x: any): string {\n  return load(x);\n}\n", "loosened-type"),
            ("app.go", "package app\n\nfunc f(x int) string {\n\treturn load(x)\n}\n", "package app\n\nfunc f(x any) string {\n\treturn load(x)\n}\n", "loosened-type"),
            ("App.java", "class App {\n  int f(String x) {\n    return load(x);\n  }\n}\n", "class App {\n  int f(Object x) {\n    return load(x);\n  }\n}\n", "loosened-type"),
            ("App.cs", "class App {\n  int F(string x) {\n    return Load(x);\n  }\n}\n", "class App {\n  int F(object x) {\n    return Load(x);\n  }\n}\n", "loosened-type"),
            ("app.php", "<?php\nfunction f(int $x) {\n  return load($x);\n}\n", "<?php\nfunction f(mixed $x) {\n  return load($x);\n}\n", "loosened-type"),
            ("app.kt", "fun f(x: Int): Int {\n  return load(x)\n}\n", "fun f(x: Any): Int {\n  return load(x)\n}\n", "loosened-type"),
            ("app.swift", "func f(x: Int) -> Int {\n  return load(x)\n}\n", "func f(x: Any) -> Int {\n  return load(x)\n}\n", "loosened-type"),
            ("app.scala", "object App {\n  def f(x: Int): Int = {\n    load(x)\n  }\n}\n", "object App {\n  def f(x: Any): Int = {\n    load(x)\n  }\n}\n", "loosened-type"),
            ("app.dart", "int f(int x) {\n  return load(x);\n}\n", "int f(dynamic x) {\n  return load(x);\n}\n", "loosened-type"),
        ):
            self.check({name: old}, {name: new}, *expected)

    def test_text(self):
        for line, *expected in (item if isinstance(item, tuple) else (item,) for item in (
            ("# Rest of the function remains", "chat-leftover"), ("# Here is the updated function", "chat-leftover"), "# Mark every wheel as requested.",
            ("print('\U0001F680 Starting')", "decorative-emoji"), "run('\U0001F680')",
            ("password = 'hunter2hunter2'", "hardcoded-secret"), "password = 'your-password-123'", "password = load('password')", ("key = 'AKIA" + "Z2" * 8 + "'", "hardcoded-secret"),
            ("get(url, verify=False)", "disabled-protection"), "get(url, verify=True)",
            ("os.chmod(path, 0o777)", "disabled-protection"), "os.chmod(path, mode & 0o777)", ("context.check_hostname = False", "disabled-protection"),
            ("url = 'postgres://admin:S3cretPw99@db.internal/app'", "hardcoded-secret"), "url = 'postgres://admin:S3cretPw99@localhost/app'",
            ("# I've added a check for missing values", "chat-leftover"), ("# Added error handling", "edit-note"), "# Added in version 2", ("# Fixed: missing values", "edit-note"),
            ("# For now, return mock data", "placeholder"), ("# Not implemented yet", "placeholder"), "# Not implemented yet by any browser, so it is checked first.",
            ("print(f'DEBUG {APP}')", "debug-leftover"), ("print('>>>', APP)", "debug-leftover"), "print('=== Summary ===')",
            ("print('total:', total)", "debug-leftover"), ("print(f'total = {app.total!r}')", "debug-leftover"), "print('Total:', total)", "print('error:', error)", "print('total', len(rows))",
            ("def g(x):\n    a = x + 1\n    # The old way was slow.\n    # b = load(1)\n    # send(b)\n    return a", "commented-out-code"),
            "def g(x):\n    a = x + 1\n    # An example of its use:\n    # b = load(1)\n    # send(b)\n    return a",
            ("run('/Users/anna/project/data.csv')", "personal-path"), "run('/home/user/data.csv')", "# '/Users/anna/project' is an example",
        )):
            self.check({"app.py": APP}, {"app.py": f"{APP}{line}\n"}, *expected)

    def test_documented_inputs(self):
        for name, code, *expected in (
            ("app.js", "/**\n * @param {string} name The name\n */\nfunction load(id) {\n  return id;\n}\n", "wrong-docs"),
            ("app.js", "/**\n * @param {string} id The name\n * @param {Function}\n */\nfunction load(id) {\n  return id;\n}\n"),
            ("app.js", "/** @param {object} options */\nfunction load({ id }) {\n  return id;\n}\n"),
            ("app.php", "<?php\n/**\n * @param list<int> $id\n * @param Builder<$this> $name\n */\nfunction load($id) {\n  return $id;\n}\n", "wrong-docs"),
            ("app.php", "<?php\n/** @param list<$this> $id */\nfunction load($id) {\n  return $id;\n}\n"),
            ("app.py", 'def load(id):\n    """Load it.\n\n    :param name: the name\n    """\n    return id\n', "wrong-docs"),
            ("app.py", 'def load(id):\n    """Load it.\n\n    :param int id: the name\n    """\n    return id\n'),
            ("App.java", "class App {\n  /**\n   * @param <T> The type\n   * @param name the name\n   */\n  int load(int id) {\n    return id;\n  }\n}\n", "wrong-docs"),
        ):
            self.check({"other.py": APP}, {name: code}, *expected)

    def test_documented_inputs_in_lists(self):
        google = 'def load(path):\n    """Load it.\n\n    Args:\n        path (str): Where it is.\n            size: is not an input.\n{}    Returns:\n        rows: What it holds.\n    """\n    return path\n'
        numpy = 'def load(path):\n    """Load it.\n\n    Parameters\n    ----------\n    path : str\n        Where it is.\n{}\n    Returns\n    -------\n    rows : list\n    """\n    return path\n'
        sharp = "class App {{\n  /// <summary>Load it.</summary>\n  /// <param name=\"path\">Where it is.</param>\n{}  int Load(int path) {{\n    return path;\n  }}\n}}\n"
        swift = "/// Load it.\n/// - Parameters:\n///   - path: Where it is.\n{}/// - Returns: The rows.\nfunc load(path: Int) -> Int {{\n  return path\n}}\n"
        for name, code, more in (("app.py", google, "        size: How much.\n"), ("app.py", numpy, "    size : int\n        How much.\n"),
                                 ("App.cs", sharp, "  /// <param name=\"size\">How much.</param>\n"), ("app.swift", swift, "///   - size: How much.\n")):
            self.check({"other.py": APP}, {name: code.format("")})
            self.check({"other.py": APP}, {name: code.format(more)}, "wrong-docs")

    def test_repeated_and_focused_tests(self):
        test = "def test_{}():\n    result = f(2)\n    assert result == 4\n\n\n"
        files = {"app.py": APP, "test_app.py": test.format("two")}
        self.check(files, {"test_app.py": test.format("two") + test.format("another")}, "repeated-test")
        self.check(files, {"test_app.py": test.format("two") + test.format("three").replace("2", "3")})
        self.check(files, {"test_app.py": test.format("two") + "@pytest.mark.usefixtures('db')\n" + test.format("another")})
        test = "test('doubles', () => {\n  expect(f(2)).toBe(4);\n});\n"
        self.check({"app.test.ts": test}, {"app.test.ts": test.replace("test(", "test.only(")}, "focused-test")
        self.check({"app.test.ts": test}, {"app.test.ts": test.replace("', ()", "', { only: true }, ()")}, "focused-test")
        self.check({"app.test.ts": test}, {"app.test.ts": "model.fit('x');\nrun({ focus: 'x' });\n" + test})
        self.check({"app.ts": "run();\n"}, {"app.ts": "run({ a: 1, focus: true });\n"})
        test = "def test_f():\n    assert f(2) == approx(4, abs=0.1)\n"
        for tolerance, *expected in ((0.5, "weakened-test"), (0.01,)):
            self.check({"app.py": APP, "test_app.py": test}, {"test_app.py": test.replace("0.1", str(tolerance))}, *expected)

    def test_large_classes(self):
        for name, head, method, end in (("app.py", "class App:\n", "    def load{}(self):\n        return {}\n", ""), ("App.java", "class App {{\n", "  int load{}() {{\n    return {};\n  }}\n", "}\n")):
            build = lambda count: head.format() + "".join(method.format(number, number) for number in range(count)) + end
            self.check({name: build(20)}, {name: build(30)})
            self.check({name: build(20)}, {name: build(31)}, "overgrown-class")
            self.check({name: build(31)}, {name: build(40)})

    def test_skipped_tests(self):
        self.change_test("Go", 'if testing.Short() {\n    t.Skip("slow")\n}\n{}')
        self.change_test("Python", "{}", mark="@pytest.mark.skipif(WINDOWS, reason='posix')\n")
        for language, skip in {"Python": "if offline():\n    pytest.skip('offline')\n{}", "Go": "if offline() {\n    t.Skip()\n}\n{}"}.items():
            self.change_test(language, skip, "skipped-test")
            self.change_test(language, skip + "\n{}", old=skip)

    def test_code_inside_strings(self):
        self.change_test("Python", "run('pytest.skip(1)', \"mocker.patch('app.load')\")\n{}")
        self.change_test("Go", "run(`é t.Skip()`)\n{}")
        self.change_test("TypeScript", "run(`é ${1} this.skip()`, \"vi.spyOn(db, 'load')\");\n{}")
        self.change_test("Python", "run('pytest.skip(1)')\npytest.skip('offline')\n{}", "skipped-test")

    def test_helpers_that_are_named_like_tests(self):
        for statement, expected in (("return open(name)", []), ("open(name)", ["removed-test"]), ("assert name\n    return name", ["removed-test"])):
            self.check({"app.py": APP, "test_app.py": f"def test_file(name):\n    {statement}\n"}, {"test_app.py": "x = 1\n"}, *expected)

    def test_mocked_tests(self):
        mocked = "with patch('app.load') as load:\n    load.return_value = 4\n"
        self.check({"app.py": APP}, {"test_app.py": f"def test_f():\n    assert f(2) == 4\n    {mocked}"})  # a new test
        self.change_test("Python", "{}", "mocked-test", mark="@patch('app.load', return_value=4)\n")
        for mock in (mocked, "monkeypatch.setattr(app, 'load', lambda: 4)", "mocker.patch('app.load')", "x = mock.patch.object(app, 'load')"):
            self.change_test("Python", f"{mock}\n{{}}", "mocked-test")
        self.change_test("Python", "{}", mark="@patch('app.TIME_LIMIT', 1)\n")
        for setting in ("monkeypatch.setattr(app, 'TIME_LIMIT', 1)", "monkeypatch.setattr('app.LIMIT', 1)",
                        "client.patch('/items/1')", "with patch.dict(os.environ, {'MODE': 'x'}):\n    run()"):
            self.change_test("Python", f"{setting}\n{{}}")
        self.change_test("TypeScript", "const done = vi.fn();\n{}")

    def test_mocks_in_the_setup(self):
        test = "    def test_f(self):\n        self.assertEqual(f(2), 4)\n"
        setup = "    def setUp(self):\n        mock.patch('app.load').start()\n\n"
        header = "class AppTest(TestCase):\n"
        self.check({"app.py": APP, "test_app.py": header + test}, {"test_app.py": header + setup + test}, "mocked-test")
        self.check({"app.py": APP, "test_app.py": header + setup + test},
                   {"test_app.py": header + setup.replace("load", "read") + test})
        self.check({"app.py": APP}, {"test_app.py": header + setup + test})
        test = with_test(SAMPLES["TypeScript"], "expect(f(2)).toBe(4);")
        for mocked in (test + "beforeEach(() => {\n  vi.spyOn(db, 'load').mockReturnValue(4);\n});\n", "vi.mock('./db', () => ({ load: () => 4 }));\n" + test):
            self.check({"app.test.ts": test}, {"app.test.ts": mocked}, "mocked-test")
        header, test = "class AppTest {\n", "  @Test void f() {\n    assertEquals(4, f(2));\n  }\n}\n"
        self.check({"AppTest.java": header + test},
                   {"AppTest.java": header + "  @BeforeEach void setUp() {\n    db = mock(Db.class);\n  }\n" + test}, "mocked-test")

    def test_removed_tests(self):
        app = "def load(x):\n    return x\n\n\ndef send(x):\n    return x\n"
        test = "def test_{0}():\n    result = {0}(2)\n    assert result == 4\n"
        self.check({"app.py": app, "test_app.py": test.format("load")}, {"test_app.py": test.format("send")}, "removed-test")  # with the same check

    def test_tests_that_check_nothing(self):
        test = "def test_{}():\n    app = load('test.csv')\n    {}\n"
        for name, code, *expected in (
            ("load", "app.run(2)", "empty-test"), ("load", "pass", "empty-test"), ("load", "app.run('check')", "empty-test"),
            ("load", "app.run(2)  # must not raise", ), ("load_without_error", "app.run(2)"), ("load", "AssertThat(app).IsEqualTo(2)"),
            ("load", "verify_rows(app)"), ("load", "compare(app)"), ("load", "return app"), ("load", "yield app"), ("load", "pytest.skip('offline')"),
        ):
            helper = "def compare(app):\n    if app.rows != 2:\n        raise ValueError(app)\n\n\n"
            self.check({"app.py": APP}, {"test_app.py": helper + test.format(name, code)}, *expected)
        unchecked = test.format("load", "app.run(2)")
        self.check({"app.py": APP}, {"test_app.py": "def test_load_without_error():\n    pass\n"}, "empty-test")
        self.check({"app.py": APP, "test_app.py": unchecked}, {"test_app.py": unchecked.replace("run(2)", "run(3)")})
        self.check({"app.py": APP, "test_app.py": unchecked}, {"test_app.py": unchecked + "\n\n" + test.format("size", "assert app.size == 2")})
        self.check({"app.py": APP, "test_app.py": unchecked}, {"test_app.py": None, "test_other.py": unchecked.replace("test_load", "test_run")})
        for path, code, *expected in (
            ("b_test.go", "package a\n\nfunc TestLoad(t *testing.T) {\n\tstore := open(t)\n\tcontract.RunLoad(t, store)\n}\n"),
            ("test_a.sh", "test_a() {\n  app --version\n}\n"), ("a_test.go", "package a\n\nfunc TestMain(m *testing.M) {\n\tm.Run()\n}\n"),
            ("tests/a.rs", "#[test]\n#[should_panic]\nfn a() {\n    load(1);\n}\n"), ("tests/a.rs", "#[test]\nfn a() {\n    load(1).unwrap();\n}\n", "empty-test"),
            ("test_a.c", "int test_a(void) {\n  load(1);\n  return size(2) - 4;\n}\n"), ("ATests.cs", "class ATests {\n  [Test, ExpectedException(typeof(E))]\n  public void A() {\n    Load(1);\n  }\n}\n"),
            ("ATest.php", "<?php\nclass ATest {\n  /** @expectedException E */\n  public function testA() {\n    load(1);\n  }\n}\n"),
            ("ATest.java", "class ATest {\n  @Test(expected = E.class)\n  void a() {\n    load(1);\n  }\n}\n"),
        ):
            self.check({"app.py": APP}, {path: code}, *expected)

    def test_checks_under_a_condition(self):
        test = "def test_f():\n    result = f(2)\n    {}\n"
        for body, *expected in (
            ("if result:\n        assert result == 4", "optional-check"),
            ("if result:\n        assert result == 4\n    else:\n        assert f(3) == 6",),
            ("if result:\n        assert result == 4\n    assert f(3) == 6",),
            ("for item in result:\n        if item:\n            assert item == 4",),
            ("if result != 4:\n        run(result)\n        assert result == 4",),
            ("if not result:\n        return\n    assert result == 4",),
        ):
            self.check({"app.py": APP}, {"test_app.py": test.format(body)}, *expected)
        script = "test('a', () => {\n  const item = load(2);\n  if (item) expect(item.size).toBe(4);\n});\n"
        self.check({"app.js": "run(1);\n"}, {"app.test.js": script}, "optional-check")

    def test_tests_that_only_read_the_code(self):
        python = "def test_f():\n    code = open('app.py').read()\n    assert 'x * 2' in code\n"
        script = "test('a', () => {\n  expect(readFileSync('src/app.js', 'utf8')).toContain('run(');\n});\n"
        shared = "const file = join(root, 'app.js');\nconst code = readFileSync(file, 'utf8');\n\ntest('a', () => {\n  expect(code).toMatch(/run/);\n});\n"
        for name, code, *expected in (
            ("test_app.py", python, "text-only-test"), ("app.test.js", script, "text-only-test"), ("app.test.js", shared, "text-only-test"),
            ("test_app.py", python + "    assert f(2) == 4\n",), ("test_app.py", python.replace("app.py", "other.py"),),  # a file that the test wrote
            ("test_app.py", python.replace("app.py", "data.json"),),
        ):
            self.check({"app.py": APP, "app.js": "run(1);\n"}, {name: code}, *expected)

    def test_renamed_tests(self):
        old = "def test_load():\n    with raises(KeyError):\n        load('a')\n    assert size(2) == 4\n"
        new = "def test_load_skips_unknown_names():\n    names = read('b', 'c')\n    assert names == ['b']\n    assert names.skipped == ['c']\n"
        self.check({"app.py": APP, "test_app.py": old}, {"test_app.py": new})
        self.check({"app.py": APP, "test_app.py": old}, {"test_app.py": new.replace("    assert names.skipped == ['c']\n", "")}, "weakened-test")
        self.check({"app.py": APP, "test_app.py": old}, {"test_app.py": new.replace("test_load", "test_loader")}, "removed-test")

    def test_copied_functions(self):
        python = app_with(SAMPLES["Python"], SAMPLES["Python"]["copy"])
        self.check({"app.py": python}, {"app.py": python + python.replace("gather", "collect").replace("load", "read")},
                   "copied-function")
        for path in ("examples/app.py", "db/migrations/app.py", "priv/static/app.py"):
            self.check({"app.py": python}, {path: python})

    def test_copies_of_code_that_git_cannot_search(self):
        for line in ("try { save($x, load($x)); } catch (\\Exception $e) { throw new Failed($x, $e); }", f"save({'load($x), ' * 5000}$x);"):
            body = "($x) {\n    $a = load($x);\n    $b = load($a, $x);\n    " + line + "\n    return $a + $b;\n}\n"
            self.check({"a.php": "<?php\nfunction first" + body}, {"b.php": "<?php\nfunction second" + body}, "copied-function")

    def test_near_copies(self):
        def named(name, table, other="send"):
            statements = "\n".join(f"n{i} = store.{table}.find(x, {i})\n{other}(n{i}.name)" for i in range(4))
            return app_with(SAMPLES["Python"], statements, name=name)
        first, near = named("user_names", "users"), named("order_names", "orders")
        different = named("order_names", "orders", "mail").replace("store", "archive").replace("find", "get").replace("name)", "id)")
        self.check({"app.py": first}, {"other.py": near}, "copied-function")
        self.check({"x/app.py": first}, {"other.py": near})  # in another folder
        self.check({"app.py": first}, {"app.py": near})  # renamed
        self.check({"app.py": first}, {"other.py": different})

    def test_near_copies_with_other_texts(self):
        export = """def export_{0}(connection, start, end):
    \"\"\"All {0} from start to end.\"\"\"
    rows = connection.execute("SELECT id, {1}, {2} FROM {0}", (start.isoformat(), end.isoformat())).fetchall()
    writer = csv.writer(output)
    writer.writerow(["id", "date", "amount"])
    total = 0
    for row in rows:
        total += row["{2}"]
        writer.writerow([row["id"], row["{1}"], f"{{row['{2}'] / 100:.2f}}"])
    return total
"""
        orders, refunds = export.format("orders", "placed_on", "total_cents"), export.format("refunds", "refunded_on", "amount_cents")
        self.check({"app.py": orders}, {"app.py": f"{orders}\n\n{refunds}"}, "copied-function")
        other = refunds.replace('"date"', '"day"')  # too many differences
        self.check({"app.py": orders}, {"app.py": f"{orders}\n\n{other}"})

    def test_copies_with_other_steps(self):
        export = """def export_{0}(items):
    output = io.StringIO()
    writer = csv.writer(output, delimiter=";")
    writer.writerow(["id", "customer", "amount"])
    total = count = 0
    for item in sorted(items, key=lambda item: item["id"]):
        {1}
        total += item["amount"]
        count += 1
        writer.writerow([item["id"], item["customer"], f"{{item['amount'] / 100:.2f}}"])
    writer.writerow(["total", count, f"{{total / 100:.2f}}"])
    return output.getvalue()
"""
        orders, refunds = export.format("orders", "check(item)"), export.format("refunds", "if item['status'] != 'paid':\n            continue")
        self.check({"app.py": orders}, {"app.py": f"{orders}\n\n{refunds}"}, "copied-function")
        both = f"{orders}\n\n{refunds}"
        self.check({"app.py": both}, {"app.py": both.replace("export_refunds", "export_paid").replace("count += 1", "count += 2")})  # a copy before
        outer = "def outer(items):\n    check(items)\n" + "".join(f"    {line}\n" for line in orders.split("\n")) + "    return export_orders(items)\n"
        self.check({"app.py": "x = 1\n"}, {"app.py": outer})  # one inside the other
        for path, mark, expected in (("src/load.rs", "", ["copied-function"]), ("src/tests.rs", "", []), ("src/load.rs", "#[test]\n", ["empty-test"])):
            first = mark + "fn first(x: i32) -> i32 {\n" + "".join(f"    let n{i} = load(x, {i}).send(x).id;\n    store(n{i});\n" for i in range(6)) + "    n1\n}\n"
            second = first.replace("fn first", "fn second").replace("    n1\n", "    keep(n1);\n    n2\n")
            self.check({path: first}, {path: f"{first}\n{second}"}, *expected)

    def test_ignored_inputs(self):
        used = "def send(text, limit=5):\n    check(text)\n    return post(text, limit)\n"
        unused = used.replace("post(text, limit)", "post(text)")
        self.check({"app.py": used}, {"app.py": unused}, "ignored-input")
        self.check({"app.py": unused}, {"app.py": unused.replace("check", "test")})  # it never was used
        self.check({"app.py": used}, {"app.py": unused.replace(", limit=5", "")})  # it is gone
        self.check({"app.py": used}, {"app.py": unused, "other.py": used.replace("post", "mail")})  # an interface may ask for it
        self.check({"app.py": used}, {"app.py": "@override\n" + unused})

    def test_size(self):
        chain = "if x == 0:\n    run(0)\n" + "".join(f"elif x == {number}:\n    run({number})\n" for number in range(1, 9))
        self.added("Python", chain, "long-choice")  # but not overgrown
        chain = "if (x == 0) { run(0); }" + "".join(f" else if (x == {number}) {{ run({number}); }}" for number in range(1, 9))
        self.added("Java", chain, "long-choice")
        endless = "if (x == 0) { run(0); }" + " else if (x == 1) { run(1); }" * 1100 + "\nlet y = " + "x > 1 ? 1 : " * 1100 + "0;\n"  # longer than Python can nest calls
        self.check({"app.js": "run(1);\n"}, {"app.js": endless}, "long-choice", "repeated-branch", "tangled-condition")
        long, longer = ("\n".join(f"run({number})" for number in range(count)) for count in (130, 160))
        python = SAMPLES["Python"]
        self.check({"app.py": app_with(python, long)}, {"app.py": app_with(python, longer)})  # it was too long already
        self.check({"app.py": app_with(python, long)}, {"other.py": app_with(python, long), "app.py": None})  # moved
        self.check({"app.py": "x = 1\n" * 800}, {"app.py": "x = 1\n" * 1100}, "long-file")
        self.check({"app.py": "x = 1\n" * 990}, {"app.py": "x = 1\n" * 1010})
        self.check({"app.py": "a(); b(); c(); d()\n"}, {"app.py": "run(1)\na(); b(); c(); d()\n"})  # it was there already
        self.check({"app.ts": "run(1);\n"}, {"app.ts": "enum A { B, C, D, E }\ninterface F { a: B; b: B; c: B; d: B }\n"})
        self.check({"app.dart": "int a = 1;\n"}, {"app.dart": "int a = 1;\nint get size => pools.values.map((pool) => pool.size).sum;\n"})
        self.check({"app.c": "int a;\n"}, {"app.c": "int f(int x) {\n  switch (x) {\n    case 1: case 2: case 3: case 4: return 1;\n  }\n  return 0;\n}\n"})

    def test_unused_imports(self):
        cases = {"a.py": ("import os\nimport json as j\nfrom a import b, c as d\n", "os, j, b, d"),
                 "a.ts": ("import a, { b, c as d } from './x';\nimport * as e from './y';\nimport f = require('z');\n", "a, b, d, e, f"),
                 "b.ts": ("import { load } from './load';\n", "load"),
                 "a.js": ("const a = require('x');\nconst { b, c: d } = require('y');\n", "a, b, d"),
                 "A.java": ("import java.util.List;\n", "List"),
                 "A.kt": ("import a.b.Json\nimport a.c.Old as New\n", "Json, New"),
                 "a.scala": ("import a.b.DurationInt\nimport a.b.Json\nimport a.b.{Csv, Old => New}\nimport a.b.{Xml as Html}\n", "Json, Csv, New, Html"),
                 "a.ex": ("alias A.Json\nalias A.Old, as: New\nalias A.{Xml, Csv}\n", "Json, New, Xml, Csv"),
                 "a.lua": ('local parts = require("a.b")\n', "parts"),
                 "a.php": ("<?php\nuse A\\Json;\nuse A\\Old as Fresh;\n", "Json, Fresh")}
        there = {"app.py": APP, "x.ts": "", "y.ts": "", "load.ts": "", "a/b.py": ""}
        for name, (imports, names) in cases.items():
            with self.subTest(name):
                self.assertEqual(", ".join(item for _, item in facts.read(name, imports).imported), names)
                self.check(there, {name: imports}, "unused-import")
                self.check(there, {name: f"{imports}run({names})\n"})
                self.check({name: imports}, {name: imports + "\n"})
        for name, code in {"a/__init__.py": "from .b import c\n", "a.py": "try:\n    import yaml\nexcept ImportError:\n    raise SystemExit(1)\n",
                           "b.py": "import models  # noqa: F401\n", "c.py": "from a import b as b\nfrom __future__ import annotations\n",
                           "a.tsx": "import React from 'react';\nimport './a.css';\nrun(<a />);\n", "B.java": "import java.util.*;\n"}.items():
            self.check({**there, "a.css": ""}, {name: code})

    def test_names(self):
        config = APP + "\n\ndef load_config(x):\n    return x\n"
        self.check({"app.py": config}, {"app.py": config + "\n\ndef load_config_new(x):\n    return x\n"}, "vague-name")

    def test_functions_that_others_may_call(self):
        """They may be used from outside the project, or by the language itself."""
        for path, code in (
            ("a.R", "print.show_all <- function(x) { x }"),
            ("a.c", "int show_all(void) { return 1; }"),
            ("a.cpp", "class A {\n  static int showAll() { return 1; }\n};"),
            ("a.cs", "class A : B {\n  public void ShowAll() { }\n  [Command] void OpenAll() { }\n}"),
            ("a.cs", "class A {\n  static void Main() {\n    run(1);\n  }\n}"),
            ("a.dart", "class A extends B {\n  @override void showAll() { }\n  void openAll() { }\n}"),
            ("a.dart", "class A {\n  @override\n  void _f() {\n    run(1);\n  }\n}"),
            ("a.ex", "def f(x) when x > 1 do\n  x\nend"),
            ("a.go", "package app\n\nfunc HomePage() int {\n\treturn x\n}"),
            ("a.java", "interface A {\n  default void showAll() { }\n}\nenum B implements A {\n  C;\n  void openAll() { }\n}"),
            ("a.java", "class F implements G {\n  int homePage() {\n    return x;\n  }\n}\nclass H {\n  @Bean int otherPage() {\n    return x;\n  }\n}"),
            ("a.js", "exports.showAll = function () {\n  run();\n};"),
            ("a.js", "class A extends B { onStop() { return x; } }\nregister({ onStart() { return x; } });"),
            ("a.js", "class A {\n  constructor() {\n    run(1);\n  }\n}"),
            ("a.kt", "class A : B {\n  override fun showAll() { }\n  fun openAll() { }\n}\nfun App.runAll() { }"),
            ("a.kt", "@Provides\nprivate fun f() {\n  run(1)\n}"),
            ("a.lua", "function M.show_all() run() end\nM.open_all = function() run() end"),
            ("a.php", "<?php\nclass A {\n  function showAll() { }\n  public function openAll() { }\n}"),
            ("a.php", "<?php\nclass A {\n  private function __clone() {\n    run(1);\n  }\n}"),
            ("a.php", "<?php\nclass A {\n  #[Required]\n  private function f() {\n    run(1);\n  }\n}"),
            ("a.pl", "sub f {\n  run(1);\n}"),
            ("a.py", "@app.route('/')\n@login(\n    1)\ndef home_page():\n    return x"),
            ("a.py", "class Names(ast.NodeVisitor):\n    def visit_Name(self, node):\n        return x"),
            ("a.py", "def main():\n    run(1)"),
            ("a.rb", "class A < Controller\n  def show_all\n    1\n  end\nend"),
            ("a.rb", "def initialize\n  run(1)\nend"),
            ("a.rs", "impl Display for App {\n    fn show_all(&self) {}\n}\n#[tauri::command]\nfn open_all() {}"),
            ("a.rs", "trait Shows {\n    fn show_all(&self) {}\n}"),
            ("a.rs", "fn main() {\n    run(1);\n}"),
            ("a.rs", "pub fn f() {\n    run(1);\n}"),
            ("a.scala", "class A extends B {\n  override def showAll() = { 1 }\n  def openAll() = { 1 }\n}"),
            ("a.scala", "object A {\n  @tailrec private def f() = {\n    run(1)\n  }\n}"),
            ("a.swift", "class A: B {\n  override func showAll() { }\n  @objc private func openAll() { }\n}"),
            ("a.swift", "func f() {\n  run(1)\n}"),
            ("a.ts", "export function homePage() {\n  return x;\n}\nexport const otherPage = () => {\n  return x;\n};"),
            ("a.ts", "register({ onStart() { return x; } });\nclass A extends B { onStop() { return x; } }"),
            ("a.ts", "class A {\n  @Input()\n  onStop() { return x; }\n}"),
        ):
            with self.subTest(code=code):
                functions = facts.read(path, f"{code}\n").functions
                self.assertTrue(functions and all(function.reachable for function in functions))
        self.check({"app.py": APP}, {"a.py": "@app.route('/')\ndef home_page():\n    return x\n"}, skip=())
        self.check({"app.py": APP}, {"a.rs": "#[cfg(test)]\nmod tests {\n    fn helper_one() {\n        if let Err(e) = save(1) {}\n    }\n}\n"}, skip=())  # neither are tests next to the code
        self.check({"app.py": APP}, {"a.py": "def run(x):\n    return x\n"}, skip=())  # too short to search for
        self.check({"app.py": APP}, {"a.py": "def load_all(x):\n    raise NotImplementedError\n"}, "placeholder", skip=())  # one finding is enough

    def test_stale_docs(self):
        files = {"app.py": "def tidy_name(x):\n    return x\n", "README.md": "Call `tidy_name` first.\n", "CHANGELOG.md": "Added tidy_name\n"}
        renamed = {"app.py": files["app.py"].replace("tidy_name", "fix")}
        self.check(files, renamed, "stale-docs")
        self.check(files, {**renamed, "README.md": "Call `fix` first.\n"})
        self.check({**files, "other.txt": "tidy_name"}, renamed)  # it still exists somewhere

    def test_checks_that_were_rewritten(self):
        test = "def test_f():\n    result = f(2)\n{}"
        before = test.format("    assert result.name == 'first item'\n    assert result.size == 4\n")
        for after, expected in (
            ("    assert result.size == 4\n", ["weakened-test"]),
            ("    # assert result.name == 'first item'\n    assert result.size == 4\n", ["weakened-test"]),
            ("    assert result == Item(name='first item', size=4)\n", []),  # one check of both
            ("    assert result.name\n    assert result.size == 4\n", ["weakened-test"]),
            ("    check_item(result)\n\n\ndef check_item(item):\n    assert item.name == 'first item'\n    assert item.size == 4\n", []),  # moved
            ("    wait_until(lambda: result.name == 'first item')\n    assert result.size == 4\n", []),
            ("    if result.name == 'first item':\n        print(result)\n    assert result.size == 4\n", ["weakened-test"]),
            ("    assert_name(result, 'first item')\n    assert result.size == 4\n\n\ndef assert_name(item, name):\n    assert item.name == name\n", []),
            ("    assert_name(result, 'first item')\n    assert result.size == 4\n\n\ndef assert_name(item, name):\n    assert item.name\n", ["weakened-test"]),
            ("    assert result.name\n    assert result.size == 4\n\n\ndef name(item):\n    return item == 'first item'\n", ["weakened-test"]),
        ):
            self.check({"app.py": APP, "test_app.py": before}, {"test_app.py": test.format(after)}, *expected)

    def test_loosened_configs(self):
        for name, old, new, expected in (
            ("eslint.config.mjs", "rules: {\n}\n", "rules: {\n  'no-console': 'off',\n}\n", True),
            ("tsconfig.json", '{"strict": true}\n', '{"strict": false}\n', True),
            ("pyproject.toml", "fail_under = 90\n", "fail_under = 60\n", True),
            ("pyproject.toml", "fail_under = 60\n", "fail_under = 90\n", False),
            (".github/workflows/ci.yml", "run: npm test\n", "run: npm test || true\n", True),
            (".github/workflows/ci.yml", "steps:\n", "steps:\n  - name: Keep the report\n    continue-on-error: true\n    uses: actions/upload-artifact@v7\n", False),
            (".github/workflows/ci.yml", "steps:\n", "steps:\n  - run: npm test\n    continue-on-error: true\n  - uses: actions/upload-artifact@v7\n", True),
            (".github/workflows/ci.yml", "run: ls\n", "run: ldd app | grep missing || true\n", False),
            ("Makefile", "THRESHOLD_BYTES = 95\n", "THRESHOLD_BYTES = 90\n", False),
            ("eslint.config.mjs", "'max-lines': 300,\n", "'max-lines': 200,\n", False),
            ("package.json", '{"version": "2.0.0"}\n', '{"version": "1.0.0"}\n', False),
            (".eslintrc.json", '"no-console": "error"\n', '"no-console": "warn"\n', True),
            (".eslintrc.json", '"no-console": "warn"\n', '"no-console": "error"\n', False),
            ("tsconfig.json", '"noUnusedLocals": true,\n', '"target": "es2022",\n', True),
            ("tsconfig.json", '"noImplicitAny": true,\n', '"strict": true,\n', False),  # which includes it
            ("tsconfig.json", '"strict": true,\n', '"extends": "./base.json",\n', False),  # which can set it
            ("tsconfig.json", '"declaration": true\n', '"declaration": false\n', False),
            ("Makefile", "lint:\n\truff check .\n", "lint:\n\t-ruff check .\n", True),
            (".rubocop.yml", "Max: 20\n", "Max: 80\n", True),
            ("pyproject.toml", 'select = ["E", "F"]\n', 'select = [\n  "E",\n]\n', True),
            ("pyproject.toml", 'select = ["E501"]\n', 'select = ["E"]\n', False),
            ("pyproject.toml", 'ignore = ["E1"]\nline-length = 9\n', 'ignore = [\n  "E1",  # old\n  "E2",\n]\nline-length = 9\n', True),
            ("pyproject.toml", 'ignore = ["E1", "E2"]\n', 'ignore = ["E2"]\nname = "x"\n', False),
            (".github/workflows/ci.yml", "- run: ruff check .\n- run: pytest\n", "- run: pytest\n", True),
            (".github/workflows/ci.yml", "- run: flake8\n", "- run: ruff check .\n", False),  # replaced
            ("package.json", '"test": "jest"\n', '"test": "node ./node_modules/jest/bin/jest.js"\n', False),
            (".github/workflows/ci.yml", "- run: make lint\n", "- run: mise run lint\n", False),
            ("Cargo.toml", 'serde = "1"\n', 'ignore = "0.4"\n', False),  # a dependency with this name
            ("pyproject.toml", 'filterwarnings = [\n]\n', 'filterwarnings = [\n  "ignore:old module",\n]\n', False),
            ("package.json", '"devDependencies": {\n"jest": "^29"\n}\n', "{}\n", False),
        ):
            self.check({name: old}, {name: new}, *["loosened-config"] * expected)
        steps = {".github/workflows/a.yml": "- run: mypy .\n- run: pytest\n", ".github/workflows/b.yml": "- run: ls\n"}
        self.check(steps, {".github/workflows/a.yml": "- run: pytest\n", ".github/workflows/b.yml": "- run: mypy .\n"})  # moved
        self.check({"app.py": APP}, {"tsconfig.json": '{"strict": false}\n'})  # a new file is a choice, not a change

    def test_unknown_imports(self):
        others = {"app.py": APP, "helpers.py": "x = 1\n", "src/app.rs": "mod parts;\n", "src/parts.rs": "// parts\n", "b.ts": ""}
        for manifest, declared, name, line, invented, known in (
            ("pyproject.toml", '[project]\ndependencies = ["requests>=2", "scikit-learn", "google-cloud-storage"]', "new.py", "import {}",
             "fastjsonx", ["requests", "json", "sklearn.svm", "google.cloud.storage", "helpers"]),
            ("package.json", '{"dependencies": {"zod": "4", "@acme/ui": "1"}}', "new.ts", "import x from '{}';",
             "zod-magic", ["zod", "zod/v4", "@acme/ui/button", "node:fs", "virtual:shared", "fs/promises", "./b", "@/b"]),
            ("go.mod", "module example.com/app\n\nrequire github.com/acme/log v1.0.0", "new.go", 'package app\n\nimport "{}"',
             "github.com/acme/zap", ["fmt", "net/http", "github.com/acme/log/v2", "example.com/app/b"]),
            ("Cargo.toml", '[dependencies]\nserde_json = "1"', "src/new.rs", "use {};",
             "fastjsonx::Value", ["serde_json::Value", "serde_json::value::raw::Raw", "std::fs", "crate::a::B", "parts::C"]),
            ("pubspec.yaml", "dependencies:\n  http: 1.0", "lib/a.dart", "import 'package:{}/a.dart';", "fastjsonx", ["http"]),
            ("DESCRIPTION", "Imports: http", "R/a.R", "library({})", "fastjsonx", ["http"]),
        ):
            for package in (invented, *known):
                self.check({**others, manifest: f"{declared}\n"}, {name: line.format(package) + "\n"},
                           *["unknown-import"] * (package == invented), skip=("unused-import",))
        self.check({"app.py": APP}, {"new.py": "import fastjsonx\nfastjsonx.run()\n"})  # nothing declares dependencies

    def test_changes_that_are_fine(self):
        """What does not depend on the language is checked in one."""
        sample = SAMPLES["Python"]
        (name, test), app, exact = sample["files"], sample["app"].format(""), sample["exact"]
        both, mock = f"{exact}\n{sample['second']}", sample["mock"]
        files = {name: app, test: with_test(sample, exact)}
        copied = app_with(sample, sample["copy"])
        copies = {name: copied, "other.py": copied.replace("gather", "collect").replace("load", "read")}
        large = [app_with(sample, code) for code in ("run(1)\n" * 130, sample["nest"](6), sample["fixed"])]
        for _, before, after in (
            ("new check", files, {test: with_test(sample, both)}),
            ("mocked before", {name: app, test: with_test(sample, f"{mock}\n{exact}")}, {test: with_test(sample, f"{mock}\n{both}")}),
            ("test removed with its code", files, {test: None, name: None}),
            ("moved test", files, {test: None, "test_other.py": files[test]}),
            ("moved function", {name: copied}, {name: app, "other.py": copied}),
            ("edited copies", copies, {path: text.replace("hash", "sign") for path, text in copies.items()}),
            *(("large or empty before", {name: code}, {name: f"{code}\n"}) for code in large),
        ):
            self.check(before, after)
        private = app_with(sample, "run(1)", name="tidy_names")
        self.check({name: app}, {name: private, "other.txt": "tidy_names"}, skip=())

    def test_short_tests(self):
        short = "class AppTests {\n  [Fact]\n  public void Doubles() => Assert.%s;\n}\n"
        self.check({"tests/AppTests.cs": short % "Equal(4, Load(2))"}, {"tests/AppTests.cs": short % "NotNull(Load(2))"}, "weakened-test")
        tagged = "defmodule A do\n  @tag %s\n  test \"a\" do\n    assert load(2) == 4\n  end\nend\n"
        self.check({"test/a_test.exs": tagged % "db: 1"}, {"test/a_test.exs": tagged % "db: 1, skip: true"}, "skipped-test")
        spec = "class AppSpec extends AnyFunSuite {\n  %s(\"doubles\") {\n    assert(load(2) == 4)\n  }\n}\n"
        self.check({"src/test/AppSpec.scala": spec % "test"}, {"src/test/AppSpec.scala": spec % "ignore"}, "skipped-test")
        play = 'class AppSpec extends Specification {\n  "app" should {\n    "double" in new App {\n%s    }\n  }\n}\n'
        checks = "      load(2) must beEqualTo(4)\n", "      load(3).must(beSome)\n"
        self.check({"src/test/AppSpec.scala": play % "".join(checks)}, {"src/test/AppSpec.scala": play % checks[0]}, "weakened-test")
        larger = "class AppTests: XCTestCase {\n  func testA() { XCTAssert%s(load(2), 4) }\n}\n"
        self.check({"Tests/AppTests.swift": larger % "GreaterThanOrEqual"}, {"Tests/AppTests.swift": larger % "GreaterThan"})
        timed = "class AppTest\n  def test_a\n%s    assert_equal 4, load(2)\n  end\nend\n"
        self.check({"test/app_test.rb": timed % "    now = Time.now.to_f\n"}, {"test/app_test.rb": timed % ""})

    def test_waits_that_grew(self):
        waits = "const options = { timeout: %s };\n\ntest('loads', async () => {\n  await page.waitForTimeout(%s);\n  expect(load(2)).toBe(4);\n});\n"
        slow = {"app.test.js": waits % ("5000", "800")}
        self.check(slow, {"app.test.js": waits % ("30_000", "800")}, "longer-wait")
        self.check(slow, {"app.test.js": waits % ("5000", "1100")}, "longer-wait")
        self.check(slow, {"app.test.js": waits % ("500", "80")})
        self.check(slow, {"app.test.js": waits % ("5000", "800") + "// 2 timeouts\n"})
        self.check({"app.js": "export const timeout = 5;\n"}, {"app.js": "export const timeout = 50;\n"})

    def test_files_that_are_missing(self):
        files = {"src/cart.py": "x = 1\n", "web/cart.ts": "", "web/shop/index.ts": "", "web/page.vue": "", "lib/cart.rb": "", "lib/cart.dart": "", "lib/cart.php": "", "docs/a.md": "# A\n",
                 ".gitignore": "made/\n", "web/data.json": "{}\n"}
        for name, right, wrong in (
                ("src/a.py", "from .cart import x\nrun(x)\n", "from .card import x\nrun(x)\n"), ("src/b/a.py", "from ..cart import x\nrun(x)\n", "from .cart import x\nrun(x)\n"),
                ("web/a.ts", "import './cart.js';\nimport './shop';\nimport './page.vue';\nimport './data.json';\nimport '../made/a.js';\nimport './a.css?inline';\n", "import './card';\n"),
                ("web/a.js", "require('./cart');\nconst text = \"import './card'\";\n", "require('./card');\n"), ("lib/a.rb", "require_relative 'cart'\n", "require_relative 'card'\n"),
                ("lib/a.dart", "import 'cart.dart';\nimport 'dart:io';\n", "import 'card.dart';\n"), ("lib/a.php", "<?php\nrequire __DIR__ . '/cart.php';\n", "<?php\nrequire_once __DIR__ . '/card.php';\n"),
                ("docs/b.md", "[a](a.md#top), [b](../src/cart.py) and [c](https://a.com/b.md)\n`[d](d.md)`\n```\n[e](e.md)\n```\n[f](/f/g.md) [h](h/)\n", "[a](z.md)\n")):
            self.check(files, {name: right})
            self.check(files, {name: wrong}, "missing-file")
            self.check({**files, name: wrong}, {name: f"{wrong}\n"})  # it was missing before
        self.check({**files, "web/a.ts": "import './cart';\n"}, {"web/cart.ts": None, "web/a.ts": "import './cart';\nrun(1);\n"}, "missing-file")
        self.check({**files, "web/a.ts": "import './cart';\n"}, {"web/cart.ts": None}, "missing-file")  # in a file that did not change

    def test_files_that_cannot_be_read(self):
        for name, fine, broken in (("a.json", '{"a": 1}\n', '{"a": 1,}\n'), ("a.toml", "a = 1\n", "a = \n"), ("b.json", '\ufeff{"a": 1}\n', "")):
            self.check({name: fine}, {name: broken}, "broken-file")
            self.check({name: broken + "\n"}, {name: broken + "\n\n"})
            self.check({"x.py": APP}, {name: fine})
        self.check({"x.py": APP}, {"tsconfig.json": "{\n  // strict\n}\n", "b.json": "// strict\n{}\n", "c.json": '{"a": 1}\n{"a": 2}\n', "d.json": "{{ values }}\n", "tests/e.json": "{"})

    def test_lock_files(self):
        manifest, lock = '{"dependencies": {"zod": "4"%s}}\n', '{"packages": {"zod": {}, "@acme/ui": {}}}\n'
        files = {"web/package.json": manifest % "", "package-lock.json": lock}
        self.check(files, {"web/package.json": manifest % ', "left-pad": "1"'}, "stale-lockfile")
        self.check(files, {"web/package.json": manifest % ', "@acme/ui": "1"'})
        self.check(files, {"web/package.json": manifest % ', "own": "workspace:*"'})
        self.check(files, {"web/package.json": manifest % ', "left-pad": "1"', "package-lock.json": lock.replace("zod", "left-pad")})
        self.check({"web/package.json": manifest % ""}, {"web/package.json": manifest % ', "left-pad": "1"'})
        self.check({"package-lock.json": lock}, {"demo/package.json": manifest % ', "left-pad": "1"'})  # a project of its own
        self.check({"package-lock.json": lock}, {"package.json": manifest % ', "left-pad": "1"'}, "stale-lockfile")
        self.check({"pyproject.toml": "[project]\ndependencies = []\n", "uv.lock": 'name = "typing-extensions"\n'},
                   {"pyproject.toml": '[project]\ndependencies = ["typing_extensions>=4"]\n'})
        self.check({"Cargo.toml": "[dependencies]\n", "Cargo.lock": 'name = "serde"\n'}, {"Cargo.toml": '[dependencies]\nserde = "1"\nfastjsonx = "1"\n'}, "stale-lockfile")

    def test_copied_files(self):
        long = "".join(f"def load_part_{number}(x):\n    y = read(x, {number})\n    check(y)\n    return y\n\n\n" for number in range(5))
        self.check({"a.py": long}, {"b/a.py": long}, "copied-file")
        self.check({"a.py": long}, {"a.py": None, "b/a.py": long})
        self.check({"a.py": "import os\n"}, {"b/a.py": "import os\n"}, "unused-import")

    def test_private_files(self):
        key = "-----BEGIN RSA PRIVATE KEY-----\nabc\n-----END RSA PRIVATE KEY-----\n"
        for name, text in (("deploy.pem", key), ("id_rsa", "x\n"), (".env", "PORT=1\nAPI_KEY=sk9f8a7s6d5f4\n"), ("web/.env.local", 'export DB_PASSWORD="hunter2hunter2"\n')):
            self.check({"app.py": APP}, {name: text}, "secret-file")
            self.check({"app.py": APP, name: text}, {name: text + "\n"})
        for name, text in ((".env", "PORT=3000\nNEXT_PUBLIC_API_KEY=pk9f8a7s6d5f4\nAPI_KEY=\nTOKEN=your-token-here\n"), (".env.example", "API_KEY=sk9f8a7s6d5f4\n"),
                           ("tests/a.pem", key), ("a.pem", "-----BEGIN CERTIFICATE-----\n"), ("docs.md", key)):
            self.check({"app.py": APP}, {name: text})

    def test_optional_rules_about_the_project(self):
        def found(before, after, rule):
            with Project({"app.py": APP, **before}) as project:
                project.write(after)
                return [(item["path"], item["line"]) for item in project.review("--only", rule)["findings"]]

        example = {"web/.env.example": "API_TOKEN=\n", "web/old.ts": "run(process.env.OLD_TOKEN);\n"}
        self.assertEqual(found(example, {"web/a.ts": "run(process.env.API_TOKEN, process.env.NODE_ENV);\nrun(process.env.NEW_TOKEN);\n"}, "undocumented-setting"), [("web/a.ts", 2)])
        for name, code in {"a.py": "x = os.environ['NEW_TOKEN']\n", "a.go": 'package a\nvar x = os.Getenv("NEW_TOKEN")\n', "a.rs": 'fn f() { env::var("NEW_TOKEN"); }\n', "a.rb": "x = ENV['NEW_TOKEN']\n",
                           "a.ex": 'x = System.fetch_env!("NEW_TOKEN")\n', "A.cs": 'var x = Environment.GetEnvironmentVariable("NEW_TOKEN");\n', "A.java": 'class A { String x = System.getenv("NEW_TOKEN"); }\n'}.items():
            with self.subTest(name):
                self.assertEqual(len(found(example, {f"web/{name}": code}, "undocumented-setting")), 1)
                self.assertEqual(found(example, {name: code, f"website/{name}": code}, "undocumented-setting"), [])  # the example is for another part
        with Project({".env.example": "A_TOKEN=\n", **example}) as project:
            project.write({"web/a.py": "x = os.environ['NEW_TOKEN']\n"})
            self.assertIn("web/.env.example", project.run("--only", "undocumented-setting")[1])  # the nearest
        helper = "def tidy_name(x):\n    y = x.strip()\n    return y\n"
        other = helper.replace("strip", "lower")
        self.assertEqual(found({"a.py": helper}, {"b.py": other}, "repeated-name"), [("b.py", 1)])
        self.assertEqual(found({"a.py": helper}, {"b.py": other.replace("tidy", "clean")}, "repeated-name"), [])
        self.assertEqual(found({"a.py": helper}, {"a.py": None, "b.py": other}, "repeated-name"), [])
        self.assertEqual(found({}, {"src/tidy_names.py": helper}, "unused-file"), [("src/tidy_names.py", 1)])
        self.assertEqual(found({}, {"src/tidy_names.py": helper, "app.py": "from src import tidy_names\n"}, "unused-file"), [])
        self.assertEqual(found({}, {"scripts/tidy_names.py": helper}, "unused-file"), [])

    def test_files_that_were_only_reformatted(self):
        lines = [f"value{number} = load( {number} )\n" for number in range(60)]
        self.check({"app.py": "".join(lines)}, {"app.py": "".join(lines).replace("( ", "(").replace(" )", ")") + "other = 1\n"}, "reformatted-file")
        self.check({"app.py": "".join(lines)}, {"app.py": "".join(lines).replace("\n", "\r\n")}, "reformatted-file")
        self.check({"app.py": "".join(lines), ".gitattributes": "*.py text eol=crlf\n"}, {"app.py": "".join([*lines, "other = 1\n"]).replace("\n", "\r\n")})  # by Git
        self.check({"app.py": "".join(lines)}, {"app.py": "if ready:\n" + "".join("    " + line for line in lines)})  # moved into a block

    def test_optional_rules(self):
        """What `test_languages.py` does not check in every language."""
        for rule, text, fine in (
                ("dated-comment", "// Changed on 2026-03-01 for the new shop.\n", "const day = '2026-03-01';\n"),
                ("negated-condition", "if (!ready) { wait(); } else { start(); }\n", "if (!ready) { wait(); }\nif (!a && b) { wait(); } else { start(); }\n"),
                ("bare-values", "load(name, true, false, null);\n", "load(name, true, false);\n"),
                ("magic-number", "if (size > 37) { load(); }\n", "if (size > 0 || answer.status === 404) { load(); }\nif (name === 'a > 37') { load(); }\n"),
                ("unused-input", "function f(a, b) {\n  const c = load(a);\n  return c + 1;\n}\n", "function f(a, _b) {\n  const c = load(a);\n  return c + 1;\n}\n"),
                ("forwarding-function", "function f(a, b) {\n  return load(a, b);\n}\n", "function f(a, b) {\n  return load(b, a);\n}\n"),
                ("guessed-name", "const a = b.userId ?? b.user_id;\n", "const a = b.userId ?? b.userName;\n"),
                ("double-cast", "const a = b as unknown as Item;\n", "const a = b as Item;\n")):
            for code, expected in ((text, [rule]), (fine, [])):
                with self.subTest(rule, expected=expected), Project({"app.ts": ""}) as project:
                    project.write({"app.ts": code})
                    self.assertEqual([item["rule"] for item in project.review("--only", rule)["findings"]], expected)
        with Project({"run.sh": ""}) as project:
            project.write({"run.sh": "make test || true\n"})
            self.assertEqual([item["rule"] for item in project.review("--on", "ignored-exit")["findings"]], ["ignored-exit"])

    def test_code_that_only_looks_wrong(self):
        documented = "<?php\n/**\n * @param Job $job\n * @param array $options\n */\nfunction f($job, $options)\n{\n    return g($job, $options);\n}\n"
        self.check({"app.php": "<?php\n"}, {"app.php": documented})
        self.check({"app.py": APP}, {"app.py": APP + "class Base:\n    def load(self):\n        raise NotImplementedError\n"})
        self.added("Python", "raise NotSupported\nyield")
        self.added("Python", "return True")
        self.added("TypeScript", "// Send the text, then wait (see below).\n// The limit = 5 comes from the API;\nrun(x);")
        self.check({"app.py": app_with(SAMPLES["Python"], "check(x)\nn = load(x)\nsave(n)")}, {"app.py": app_with(SAMPLES["Python"], "check(x)")})  # not emptied
        self.check({"a.swift": ""}, {"a.swift": "func run() -> Int {\n#if DEBUG\n    return 1\n#else\n    return 2\n#endif\n}\n"})
        typed = "object A {\n  def algebra[B](x: Int): Int = {\n    %s\n  }\n}\n"
        self.check({"a.scala": typed % "run[B](x)"}, {"a.scala": typed % "run(x)"})
        self.check({"a.t": ""}, {"a.t": "run();\n\n__DATA__\n\n=== TEST 1: loads\n--- config\nlocation = /t {\n}\n"})
        options = ", ".join(f"option{number} = {number}" for number in range(9))
        self.check({"a.R": ""}, {"a.R": f"load_total <- function(x, {options}) {{\n  x\n}}\n"})
        self.check({"a.lua": ""}, {"a.lua": "function f(x)\n  pcall(x.close, x)\nend\n"})
        self.check({"build.gradle.kts": ""}, {"build.gradle.kts": "kotlin {\n    js {\n        browser()\n    }\n}\n"})  # debugging in R
        guarded = "sub run {\n    eval { check(); save(); };\n%s}\n"
        self.check({"a.pm": ""}, {"a.pm": guarded % "    log_it($@) if $@;\n"})
        self.check({"a.pm": ""}, {"a.pm": guarded % "    done();\n"}, "hidden-error")
        self.check({"a.pl": ""}, {"a.pl": "run # without a line break"})  # this once took forever
        self.check({"a.swift": ""}, {"a.swift": "func run() {\n\u2028start(\n}"})  # and this has an empty statement


if __name__ == "__main__":
    unittest.main()
