"""The rules in every language, described by one table. To test a new language, add its samples here."""

import re
import textwrap
import unittest

from support import RuleCase

from antislop import facts, optional, rules

# files: application, test. app: a public function `f`, with {} for more functions. function: head and end of a function.
# test: a test with {} for its marks and statements. Everything else is named after what it shows.
# without: rules that do not apply to the language.
SAMPLES = {
    "Python": {
        "files": ("app.py", "test_app.py"), "comment": "#",
        "app": "def load_total(x):\n    return x * 2\n\n\n{}",
        "function": ("def {}({}):", ""), "public": "def {}(x):\n    run(x)\n", "parameter": "{}",
        "test": "{}def test_doubles():\n{}",
        "wait": "time.sleep(2)", "empty": "n = []",
        "exact": "assert load_total(2) == 4", "second": "assert load_total(3) == 6", "loose": "assert load_total(2)",
        "skip": "@pytest.mark.skip\n", "mock": "db = mock.patch('app.db').start()",
        "try": "try:\n    check(x)\n    save(x)\nexcept Exception as e:\n    {}\n    pass", "print": "print(e)", "handled": "logger.exception(e)",
        "unfinished": "check(x)\nraise NotImplementedError('no provider')", "suppress": "y = run(x)  # type: ignore", "step": "run({})",
        "loop": "# Loop through the items\nfor item in items:\n    run(item)", "nest": lambda depth: "\n".join(f"{'    ' * level}if x == {level}:" for level in range(depth)) + f"\n{'    ' * depth}run(1)",
        "return": "return x", "debug": "breakpoint()", "commented": "# n = load(x)\n# save(n)", "fixed": "return True",
        "copy": "n = x.name.strip()\ne = x.mail.lower()\nk = hash_of(n, e)\nstore(n, e, k)",
    },
    "TypeScript": {
        "files": ("src/app.ts", "src/app.test.ts"), "comment": "//",
        "app": "export function loadTotal(x: number) {{\n    return x * 2;\n}}\n{}",
        "function": ("function {}({}) {{", "}}"), "public": "export function {}(x: number) {{\n    run(x);\n}}\n", "parameter": "{}: number",
        "test": "it{}('doubles', () => {{\n{}}});\n",
        "wait": "await new Promise((r) => setTimeout(r, 100));", "empty": "n = [];",
        "exact": "expect(loadTotal(2)).toBe(4);", "second": "expect(loadTotal(3)).toBe(6);", "loose": "expect(loadTotal(2)).toBeDefined();",
        "skip": ".skip", "mock": "vi.spyOn(db, 'load').mockReturnValue(4);",
        "try": "try {{ save(x); }} catch (e) {{ {} }}", "print": "console.error(e);", "handled": "throw e;",
        "unfinished": "throw new Error('Not implemented');", "suppress": "const y = run(x) as any;", "step": "run({});",
        "loop": "// Loop through the items\nfor (const item of items) run(item);", "if": ("if (x == {}) {{", "}}"),
        "return": "return x;", "debug": "debugger;", "commented": "// const n = load(x);\n// save(n);", "fixed": "return true;",
        "copy": "const n = x.name.trim();\nconst e = x.mail.toLowerCase();\nconst k = hashOf(n, e);\nstore(n, e, k);",
    },
    "Go": {
        "files": ("app.go", "app_test.go"), "comment": "//",
        "app": "package app\n\nfunc LoadTotal(x int) int {{\n    return x * 2\n}}\n{}",
        "function": ("func {}({}) {{", "}}"), "public": "func {}(x int) {{\n    run(x)\n}}\n", "parameter": "{} int",
        "test": "package app\n\nimport \"testing\"\n\nfunc TestDoubles(t *testing.T) {{\n{}{}}}\n",
        "wait": "time.Sleep(2 * time.Second)", "empty": 'n = ""',
        "exact": "if LoadTotal(2) != 4 {\n    t.Error(\"wrong\")\n}", "second": "if LoadTotal(3) != 6 {\n    t.Error(\"wrong\")\n}",
        "loose": "if LoadTotal(2) < 0 {\n    t.Error(\"wrong\")\n}", "skip": "    t.Skip(\"flaky\")\n", "mock": "db := &mockStore{value: 4}",
        "try": "if err := save(x); err != nil {{\n    {}\n}}", "print": "log.Println(err)", "handled": "return",
        "unfinished": "panic(\"not implemented\")", "suppress": "run(x) //nolint", "step": "run({})",
        "loop": "// Initialize the total\ntotal := 0", "if": ("if x == {} {{", "}}"),
        "return": "return", "debug": "fmt.Println(\"here\", x)", "commented": "// n := load(x)\n// save(n)", "fixed": "return",
        "copy": "n := strings.TrimSpace(x.Name)\ne := strings.ToLower(x.Mail)\nk := hashOf(n, e)\nstore(n, e, k)",
    },
    "Java": {
        "files": ("src/App.java", "src/test/AppTest.java"), "comment": "//", "without": ("unreachable-code",),
        "app": "class App {{\n  public int loadTotal(int x) {{\n    return x * 2;\n  }}\n{}}}\n",
        "function": ("private void {}({}) {{", "}}"), "public": "public void {}(int x) {{\n    run(x);\n}}\n", "parameter": "int {}",
        "test": "class AppTest {{\n  @Test {}\n  void doubles() {{\n{}  }}\n}}\n",
        "wait": "Thread.sleep(200);", "empty": 'n = "";',
        "exact": "assertEquals(4, loadTotal(2));", "second": "assertEquals(6, loadTotal(3));", "loose": "assertNotNull(loadTotal(2));",
        "skip": "@Disabled", "mock": "Store db = mock(Store.class);",
        "try": "try {{ save(x); }} catch (IOException e) {{ {} }}", "print": "e.printStackTrace();", "handled": "throw new RuntimeException(e);",
        "unfinished": "throw new RuntimeException(\"Not yet implemented\");", "suppress": "@SuppressWarnings(\"all\") int y = run(x);", "step": "run({});",
        "loop": "// Initialize the total\nint total = 0;", "if": ("if (x == {}) {{", "}}"),
        "return": "return;", "debug": "System.out.println(\"DEBUG \" + x);", "commented": "// int n = load(x);\n// save(n);", "fixed": "return;",
        "copy": "String n = x.name().trim();\nString e = x.mail().toLowerCase();\nint k = hashOf(n, e);\nstore(n, e, k);",
    },
    "Rust": {
        "files": ("src/app.rs", "tests/app.rs"), "comment": "//",
        "app": "pub fn load_total(x: i32) -> i32 {{\n    x * 2\n}}\n{}",
        "function": ("fn {}({}) {{", "}}"), "public": "pub fn {}(x: i32) {{\n    run(x);\n}}\n", "parameter": "{}: i32",
        "test": "#[test]\n{}fn doubles() {{\n{}}}\n",
        "wait": "std::thread::sleep(Duration::from_millis(50));", "empty": "n = Vec::new();",
        "exact": "assert_eq!(load_total(2), 4);", "second": "assert_eq!(load_total(3), 6);", "loose": "assert!(load_total(2) > 0);",
        "skip": "#[ignore]\n", "mock": "let db = MockStore::new();",
        "try": "if let Err(e) = save(x) {{ {} }}", "print": 'eprintln!("{}", e);', "handled": "return Err(e);",
        "unfinished": "todo!()", "suppress": "#[allow(warnings)]\nlet y = run(x);", "step": "run({});",
        "loop": "// Loop through the items\nfor item in items { run(item); }", "if": ("if x == {} {{", "}}"),
        "return": "return x;", "debug": "dbg!(x);", "commented": "// let n = load(x);\n// save(n);", "fixed": "return Vec::new();",
        "copy": "let n = x.name.trim();\nlet e = x.mail.to_lowercase();\nlet k = hash_of(n, e);\nstore(n, e, k);",
    },
    "C#": {
        "files": ("src/App.cs", "tests/AppTests.cs"), "comment": "//",
        "app": "class App {{\n  public int LoadTotal(int x) {{\n    return x * 2;\n  }}\n{}}}\n",
        "function": ("private void {}({}) {{", "}}"), "public": "public void {}(int x) {{\n    Run(x);\n}}\n", "parameter": "int {}",
        "test": "class AppTests {{\n  [Fact]\n  {}public void Doubles() {{\n{}  }}\n}}\n",
        "wait": "Thread.Sleep(200);", "empty": 'n = "";',
        "exact": "Assert.Equal(4, app.LoadTotal(2));", "second": "Assert.Equal(6, app.LoadTotal(3));", "loose": "Assert.True(app.LoadTotal(2) > 0);",
        "skip": "[Ignore]\n", "mock": "var db = new Mock<Store>();",
        "try": "try {{ Save(x); }} catch (Exception e) {{ {} }}", "print": "Console.WriteLine(e);", "handled": "throw;",
        "unfinished": "throw new NotImplementedException();", "suppress": "#pragma warning disable\nRun(x);", "step": "Run({});",
        "loop": "// Loop through the items\nforeach (var item in items) { Run(item); }", "if": ("if (x == {}) {{", "}}"),
        "return": "return;", "debug": "Debugger.Break();", "commented": "// var n = Load(x);\n// Save(n);", "fixed": "return;",
        "copy": "var n = x.Name.Trim();\nvar e = x.Mail.ToLower();\nvar k = HashOf(n, e);\nStore(n, e, k);",
    },
    "Ruby": {
        "files": ("lib/app.rb", "test/app_test.rb"), "comment": "#",
        "app": "def load_total(x)\n  x * 2\nend\n{}",
        "function": ("def {}({})", "end"), "public": "def {}(x)\n    run(x)\nend\n", "parameter": "{}",
        "test": "class AppTest < Minitest::Test\n  def test_doubles\n{}{}  end\nend\n",
        "wait": "sleep 0.5", "empty": "n = []",
        "exact": "assert_equal 4, load_total(2)", "second": "assert_equal 6, load_total(3)", "loose": "assert load_total(2)",
        "skip": "    skip\n", "mock": "db = double('store')",
        "try": "begin\n  check(x)\n  save(x)\nrescue => e\n  {}\nend", "print": "puts e", "handled": "raise AppError",
        "unfinished": "check(x)\nraise NotImplementedError", "suppress": "# rubocop:disable all\nrun(x)", "step": "run({})",
        "loop": "# Loop through the items\nfor item in items do run(item) end", "if": ("if x == {}", "end"),
        "return": "return x", "debug": "binding.pry", "commented": "# n = load(x)\n# save(n)", "fixed": "return nil",
        "copy": "n = x.name.strip\ne = x.mail.downcase\nk = hash_of(n, e)\nstore(n, e, k)",
    },
    "PHP": {
        "files": ("src/app.php", "tests/AppTest.php"), "comment": "//",
        "app": "<?php\nfunction load_total($x) {{\n    return $x * 2;\n}}\n{}",
        "function": ("function {}({}) {{", "}}"), "public": "function {}($x) {{\n    run($x);\n}}\n", "parameter": "${}",
        "test": "<?php\nclass AppTest extends TestCase {{\n  public function testDoubles() {{\n{}{}  }}\n}}\n",
        "wait": "sleep(2);", "empty": "$n = [];",
        "exact": "$this->assertSame(4, load_total(2));", "second": "$this->assertSame(6, load_total(3));", "loose": "$this->assertTrue(load_total(2) > 0);",
        "skip": "    $this->markTestSkipped();\n", "mock": "$db = $this->createMock(Store::class);",
        "try": "try {{ save($x); }} catch (\\Exception $e) {{ {} }}", "print": "echo $e;", "handled": "throw $e;",
        "unfinished": "throw new \\RuntimeException('Not implemented');", "suppress": "// @phpstan-ignore-line\nrun($x);", "step": "run({});",
        "loop": "// Loop through the items\nforeach ($items as $item) { run($item); }", "if": ("if ($x === {}) {{", "}}"),
        "return": "return $x;", "debug": "var_dump($x);", "commented": "// $n = load($x);\n// save($n);", "fixed": "return true;",
        "copy": "$n = trim($x->name);\n$e = strtolower($x->mail);\n$k = hash_of($n, $e);\nstore($n, $e, $k);",
    },
    "Kotlin": {
        "files": ("src/App.kt", "src/test/AppTest.kt"), "comment": "//",
        "app": "fun loadTotal(x: Int): Int {{\n    return x * 2\n}}\n{}",
        "function": ("private fun {}({}) {{", "}}"), "public": "fun {}(x: Int) {{\n    run(x)\n}}\n", "parameter": "{}: Int",
        "test": "class AppTest {{\n  @Test {}\n  fun doubles() {{\n{}  }}\n}}\n",
        "wait": "Thread.sleep(200)", "empty": "n = emptyList()",
        "exact": "assertEquals(4, loadTotal(2))", "second": "assertEquals(6, loadTotal(3))", "loose": "assertTrue(loadTotal(2) > 0)",
        "skip": "@Disabled", "mock": "val db = mockk<Store>()",
        "try": "try {{ save(x) }} catch (e: Exception) {{ {} }}", "print": "println(e)", "handled": "throw e",
        "unfinished": 'TODO("later")', "suppress": '@Suppress("ALL") val y = run(x)', "step": "run({})",
        "loop": "// Loop through the items\nfor (item in items) { run(item) }", "if": ("if (x == {}) {{", "}}"),
        "return": "return", "debug": 'println("here")', "commented": "// val n = load(x)\n// save(n)", "fixed": "return",
        "copy": "val n = x.name.trim()\nval e = x.mail.lowercase()\nval k = hashOf(n, e)\nstore(n, e, k)",
    },
    "Swift": {
        "files": ("Sources/App.swift", "Tests/AppTests.swift"), "comment": "//",
        "app": "func loadTotal(_ x: Int) -> Int {{\n    return x * 2\n}}\n{}",
        "function": ("private func {}({}) {{", "}}"), "public": "func {}(x: Int) {{\n    run(x)\n}}\n", "parameter": "_ {}: Int",
        "test": "class AppTests: XCTestCase {{\n  func testDoubles() throws {{\n{}{}  }}\n}}\n",
        "wait": "Thread.sleep(forTimeInterval: 0.5)", "empty": "n = []",
        "exact": "XCTAssertEqual(loadTotal(2), 4)", "second": "XCTAssertEqual(loadTotal(3), 6)", "loose": "XCTAssertTrue(loadTotal(2) > 0)",
        "skip": '    try XCTSkipIf(true)\n', "mock": "let db = MockStore()",
        "try": "do {{\n  try save(x)\n}} catch {{ {} }}", "print": "print(error)", "handled": "throw error",
        "unfinished": 'fatalError("not implemented")', "suppress": "// swiftlint:disable all\nrun(x)", "step": "run({})",
        "loop": "// Loop through the items\nfor item in items { run(item) }", "if": ("if x == {} {{", "}}"),
        "return": "return x", "debug": 'print("here")', "commented": "// let n = load(x)\n// save(n)", "fixed": "return nil",
        "copy": "let n = x.name.trimmed()\nlet e = x.mail.lowercased()\nlet k = hashOf(n, e)\nstore(n, e, k)",
    },
    "C": {
        "files": ("src/app.c", "tests/app.c"), "comment": "//", "without": ("hidden-error", "printed-only-error"),
        "app": "int load_total(int x) {{\n    return x * 2;\n}}\n{}",
        "function": ("static int {}({}) {{", "}}"), "public": "int {}(int x) {{\n    run(x);\n}}\n", "parameter": "int *{}",
        "test": "void test_doubles(void) {{\n{}{}}}\n",
        "wait": "sleep(2);",
        "exact": "TEST_ASSERT_EQUAL(4, load_total(2));", "second": "TEST_ASSERT_EQUAL(6, load_total(3));", "loose": "TEST_ASSERT(load_total(2) > 0);",
        "skip": "    TEST_IGNORE();\n",
        "unfinished": 'abort("not implemented");', "suppress": '#pragma GCC diagnostic ignored "-Wall"\nrun(x);', "step": "run({});",
        "loop": "// Loop through the items\nfor (int i = 0; i < items; i++) { run(i); }", "if": ("if (x == {}) {{", "}}"),
        "return": "return x;", "debug": 'printf("here\\n");', "commented": "// n = load(x);\n// save(n);", "fixed": "return NULL;",
        "copy": "char *n = trim(x->name);\nchar *e = lower(x->mail);\nint k = hash_of(n, e);\nstore(n, e, k);",
    },
    "C++": {
        "files": ("src/app.cpp", "tests/app_test.cpp"), "comment": "//",
        "app": "int loadTotal(int x) {{\n    return x * 2;\n}}\n{}",
        "function": ("static int {}({}) {{", "}}"), "public": "int App::{}(int x) {{\n    run(x);\n}}\n", "parameter": "const Item& {}",
        "test": "TEST(App, Doubles) {{\n{}{}}}\n",
        "wait": "std::this_thread::sleep_for(std::chrono::milliseconds(50));", "empty": 'n = "";',
        "exact": "EXPECT_EQ(loadTotal(2), 4);", "second": "EXPECT_EQ(loadTotal(3), 6);", "loose": "EXPECT_TRUE(loadTotal(2) > 0);",
        "skip": "    GTEST_SKIP();\n", "mock": "EXPECT_CALL(db, load());",
        "try": "try {{ save(x); }} catch (const std::exception& e) {{ {} }}", "print": "std::cerr << e.what();", "handled": "throw;",
        "unfinished": 'throw std::runtime_error("not implemented");', "suppress": "run(x);  // NOLINT", "step": "run({});",
        "loop": "// Loop through the items\nfor (auto& item : items) { run(item); }", "if": ("if (x == {}) {{", "}}"),
        "return": "return x;", "debug": 'std::cout << "here";', "commented": "// n = load(x);\n// save(n);", "fixed": "return {};",
        "copy": "auto n = trim(x.name);\nauto e = lower(x.mail);\nauto k = hashOf(n, e);\nstore(n, e, k);",
    },
    "Scala": {
        "files": ("src/App.scala", "src/test/AppSpec.scala"), "comment": "//",
        "app": "object App {{\n  def loadTotal(x: Int): Int = {{\n    x * 2\n  }}\n{}}}\n",
        "function": ("private def {}({}): Int = {{", "}}"), "public": "def {}(x: Int): Int = {{\n    run(x)\n}}\n", "parameter": "{}: Int",
        "test": "class AppSpec {{\n  {}@Test def doubles(): Unit = {{\n{}  }}\n}}\n",
        "wait": "Thread.sleep(200)", "empty": 'n = ""',
        "exact": "assertEquals(loadTotal(2), 4)", "second": "assertEquals(loadTotal(3), 6)", "loose": "assert(loadTotal(2) > 0)",
        "skip": "@Ignore ", "mock": "val db = mock(classOf[Store])",
        "try": "try {{ check(x); save(x) }} catch {{ case e: Exception => {} }}", "print": "println(e)", "handled": "throw e",
        "unfinished": "???", "suppress": "@nowarn val y = run(x)", "step": "run({})",
        "loop": "// Loop through the items\nfor (item <- items) { run(item) }", "if": ("if (x == {}) {{", "}}"),
        "return": "return x", "debug": 'println("here")', "commented": "// val n = load(x)\n// save(n)", "fixed": "null",
        "copy": "val n = x.name.trim()\nval e = x.mail.toLowerCase()\nval k = hashOf(n, e)\nstore(n, e, k)",
    },
    "Dart": {
        "files": ("lib/app.dart", "test/app_test.dart"), "comment": "//",
        "app": "int loadTotal(int x) {{\n  return x * 2;\n}}\n{}",
        "function": ("int _{}({}) {{", "}}"), "public": "int {}(int x) {{\n    run(x);\n}}\n", "parameter": "int {}",
        "test": "void main() {{\n  group('app', () {{\n    test('doubles', () {{\n{1}    }}{0});\n  }});\n}}\n",
        "wait": "await Future.delayed(const Duration(seconds: 1));", "empty": "n = [];",
        "exact": "expect(loadTotal(2), 4);", "second": "expect(loadTotal(3), 6);", "loose": "expect(loadTotal(2), isPositive);",
        "skip": ", skip: true", "mock": "final db = MockStore();",
        "try": "try {{ save(x); }} catch (e) {{ {} }}", "print": "print(e);", "handled": "rethrow;",
        "unfinished": "throw UnimplementedError();", "suppress": "// ignore_for_file: type=lint\nrun(x);", "step": "run({});",
        "loop": "// Loop through the items\nfor (final item in items) { run(item); }", "if": ("if (x == {}) {{", "}}"),
        "return": "return x;", "debug": "print('here');", "commented": "// var n = load(x);\n// if (n) { save(n); }", "fixed": "return null;",
        "copy": "final n = x.name.trim();\nfinal e = x.mail.toLowerCase();\nfinal k = hashOf(n, e);\nstore(n, e, k);",
    },
    "Elixir": {
        "files": ("lib/app.ex", "test/app_test.exs"), "comment": "#", "without": ("unreachable-code",),
        "app": "defmodule App do\n  def load_total(x) do\n    x * 2\n  end\n{}end\n",
        "function": ("defp {}({}) do", "end"), "public": "def {}(x) do\n    run(x)\nend\n", "parameter": "{}",
        "test": 'defmodule AppTest do\n  {}test "doubles" do\n{}  end\nend\n',
        "wait": "Process.sleep(100)",
        "exact": "assert load_total(2) == 4", "second": "assert load_total(3) == 6", "loose": "assert load_total(2)",
        "skip": "@tag :skip\n  ", "mock": 'with_mock Store, [load: 1] do run(1) end',
        "try": "try do\n  check(x)\n  save(x)\nrescue\n  e -> {}\nend", "print": "IO.puts(e)", "handled": "reraise e, __STACKTRACE__",
        "unfinished": 'raise "not implemented"', "step": "run({})", "suppress": "# credo:disable-for-this-file\nrun(x)",
        "loop": "# Loop through the items\nfor item <- items, do: run(item)", "if": ("if x == {} do", "end"),
        "return": "x", "debug": "IEx.pry()", "commented": "# n = load(x)\n# save(n)", "fixed": "nil",
        "copy": "n = String.trim(x.name)\ne = String.downcase(x.mail)\nk = hash_of(n, e)\nstore(n, e, k)",
    },
    "Lua": {
        "files": ("lua/app.lua", "spec/app_spec.lua"), "comment": "--", "without": ("unreachable-code", "printed-only-error"),
        "app": "function M.load_total(x)\n  return x * 2\nend\n{}",
        "function": ("local function {}({})", "end"), "public": "function M.{}(x)\n    run(x)\nend\n", "parameter": "{}",
        "test": 'describe("app", function()\n  it("doubles", function()\n{}{}  end)\nend)\n',
        "wait": "ngx.sleep(1)",
        "exact": "assert.are.equal(4, load_total(2))", "second": "assert.are.equal(6, load_total(3))", "loose": "assert.is_true(load_total(2) > 0)",
        "skip": '    pending("later")\n', "mock": 'stub(db, "load")',
        "try": "{}pcall(save, x)", "handled": "return ",
        "unfinished": 'error("not implemented")', "suppress": "-- luacheck: ignore\nrun(x)", "step": "run({})",
        "loop": "-- Loop through the items\nfor _, item in ipairs(items) do run(item) end", "if": ("if x == {} then", "end"),
        "return": "return x", "debug": 'print("here")', "commented": "-- local n = load(x)\n-- save(n)", "fixed": "return nil",
        "copy": "local n = trim(x.name)\nlocal e = lower(x.mail)\nlocal k = hash_of(n, e)\nstore(n, e, k)",
    },
    "R": {
        "files": ("R/app.R", "tests/testthat/test-app.R"), "comment": "#",
        "app": "load_total <- function(x) {{\n  x * 2\n}}\n{}",
        "function": ("{} <- function({}) {{", "}}"), "public": "{} <- function(x) {{\n    run(x)\n}}\n", "parameter": "{}",
        "test": 'test_that("doubles", {{\n{}{}}})\n',
        "wait": "Sys.sleep(1)", "empty": "n <- list()",
        "exact": "expect_equal(load_total(2), 4)", "second": "expect_equal(load_total(3), 6)", "loose": "expect_true(load_total(2) > 0)",
        "skip": '  skip("later")\n', "mock": "local_mocked_bindings(load = run)",
        "try": "tryCatch({{\n  check(x)\n  save(x)\n}}, error = function(e) {{ {} }})", "print": "message(e)", "handled": "stop(e)",
        "unfinished": 'stop("Not implemented")', "suppress": "run(x) # nolint", "step": "run({})",
        "loop": "# Loop through the items\nfor (item in items) run(item)", "if": ("if (x == {}) {{", "}}"),
        "return": "return(x)", "debug": "browser()", "commented": "# n <- load(x)\n# save(n)", "fixed": "return(NULL)",
        "copy": "n <- trimws(x$name)\ne <- tolower(x$mail)\nk <- hash_of(n, e)\nstore(n, e, k)",
    },
    "Bash": {
        "files": ("bin/app.sh", "test/app.bats"), "comment": "#", "without": ("hidden-error", "printed-only-error"),
        "app": 'load_total() {{\n  echo $(($1 * 2))\n}}\n{}',
        "function": ("{}() {{", "}}"), "public": "{}() {{\n    run 1\n}}\n", "parameter": "",
        "test": '@test "doubles a number" {{\n{}{}}}\n',
        "wait": "sleep 2",
        "exact": '[ "$(load_total 2)" = 4 ]', "second": '[ "$(load_total 3)" = 6 ]', "loose": '[ -n "$(load_total 2)" ]',
        "skip": '  skip "later"\n',
        "unfinished": 'echo "not implemented"', "suppress": "# shellcheck disable=all\nrun 1", "step": "run {}",
        "loop": "# Loop through the items\nfor item in $items; do run $item; done", "if": ('if [ "$x" = {} ]; then', "fi"),
        "return": "return 1", "debug": "set -x", "commented": "# n=$(load 1)\n# save=$n", "fixed": "return 0",
        "copy": 'n=$(trim "$1")\ne=$(lower "$2")\nk=$(hash_of "$n" "$e")\nstore "$n" "$e" "$k" --into "$3"',
    },
    "Perl": {
        "files": ("lib/App.pm", "t/app.t"), "comment": "#",
        "app": "sub load_total {{\n    return $_[0] * 2;\n}}\n{}",
        "function": ("sub _{}({}) {{", "}}"), "public": "sub {} {{\n    run(1);\n}}\n", "parameter": "${}",
        "test": "subtest 'doubles' => sub {{\n{}{}}};\n",
        "wait": "sleep 2;", "empty": "$n = 0;",
        "exact": "is(load_total(2), 4);", "second": "is(load_total(3), 6);", "loose": "ok(load_total(2));",
        "skip": "    plan skip_all => 'later';\n", "mock": "my $db = Test::MockModule->new('Store');",
        "try": "try {{ check($x); save($x); }} catch ($e) {{ {} }}", "print": "warn $e;", "handled": "die $e;",
        "unfinished": "die 'Not implemented';", "suppress": "## no critic\nrun($x);", "step": "run({});",
        "loop": "# Loop through the items\nfor my $item (@items) { run($item); }", "if": ("if ($x == {}) {{", "}}"),
        "return": "return $x;", "debug": "warn 'here';", "commented": "# my $n = load($x);\n# save($n);", "fixed": "return undef;",
        "copy": "my $n = trim($x->{name});\nmy $e = lc($x->{mail});\nmy $k = hash_of($n, $e);\nstore($n, $e, $k);",
    },
}

# Ways to write a test: the name that each one gets, and how many checks it has.
CHECKS = (
    ("a.py", "class A:\n    def test_a(self):\n        self.assertTrue(x)\n@slow\nclass B:\n    def test_b(self):\n        assert x", {"A > test_a": 1, "B > test_b": 1}),
    ("a.swift", "class A: XCTestCase {\n  func testA() {\n    XCTAssertTrue(x)\n  }\n  @Test func b() {\n    #expect(x)\n  }\n}", {"A > testA": 1, "A > b": 1}),
    ("A.java", "class A {\n  @Test\n  void a() {\n    assertTrue(x);\n  }\n}", {"A > a": 1}),
    ("a.rs", "mod tests {\n    #[test]\n    fn a() {\n        assert!(x);\n    }\n}", {"tests > a": 1}),
    ("a.rb", "class ATest\n  def test_a\n    assert x\n  end\nend\ndescribe 'b' do\n  it 'c' do\n    expect(x).to eq(1)\n  end\nend", {"ATest > test_a": 1, "'b' > 'c'": 1}),
    ("a.php", "<?php\nclass A {\n  #[Test]\n  function a() {\n    $this->assertTrue($x);\n  }\n}\nit('b', function () {\n  expect($x)->toBe(1);\n});", {"A > a": 1, "'b'": 1}),
    ("a.scala", "class A {\n  \"b\" should \"a\" in {\n    x should be (1)\n  }\n  \"c\" should {\n    \"d\" in {\n      x shouldBe 1\n    }\n  }\n}", {"A > \"b\" should \"a\"": 1, "A > \"c\" > \"d\"": 1}),
    ("a.dart", "void main() {\n  group('b', () {\n    test('a', () {\n      expect(x, 1);\n    });\n  });\n}", {"'b' > 'a'": 1}),
    ("a.ex", "defmodule A do\n  describe \"b\" do\n    test \"a\" do\n      assert x\n    end\n  end\nend", {"A > \"b\" > \"a\"": 1}),
    ("a.lua", "describe('b', function()\n  it('a', function()\n    assert.is_true(x)\n  end)\nend)", {"'b' > 'a'": 1}),
    ("a.t", "subtest('a', sub {\n  ok($x);\n});", {"'a'": 1}),
    ("a.R", "describe('b', {\n  it('a', {\n    expect_true(x)\n  })\n})", {"'b' > 'a'": 1}),
    ("a.go", "package a\nfunc TestA(t *testing.T) {\n\tif x != 1 {\n\t\tt.Fatal(1)\n\t}\n\tt.Error(2)\n}", {"TestA": 2}),
    ("a.cpp", "TEST(A, b) {\n  EXPECT_EQ(x, 1);\n}\nTEST_CASE(\"a\") {\n  REQUIRE(x);\n}", {"(A, b)": 1, "(\"a\")": 1}),
    ("a.py", "def test_a():\n    assert_close(x, 1)\n    with pytest.raises(E):\n        run(1)", {"test_a": 2}),
    ("a.ts", "it.each([1, 2])('a %i', async (n) => {\n  await expect(n).resolves.toBe(1);\n  return expect(n).toEqual(expect.any(Number));\n});", {"'a %i'": 2}),
    ("a.js", "test.describe('a', () => {\n  test('b', () => {\n    x.should.equal(1);\n    return request(app).get('/').expect(200);\n  });\n});", {"'a' > 'b'": 2}),
    ("a.go", "package a\nfunc (s *AppSuite) TestA() {\n\ts.Equal(1, x)\n\ts.Require().NoError(err)\n}", {"TestA": 2}),
    ("a.go", "package a\nfunc FuzzA(f *testing.F) {\n\tcheckTotal(f, 1)\n}", {"FuzzA": 1}),
    ("a.rs", "#[test]\nfn a() {\n    debug_assert!(x);\n    check_total(1);\n    insta::assert_snapshot!(x);\n}", {"a": 3}),
    ("a.rb", "it { is_expected.to eq(1) }", {"is_expected.to eq(1)": 1}),
    ("a.rb", "it('a') { expect_offense(x) }", {"'a'": 1}),
    ("a.php", "<?php\nclass A {\n  /** @test */\n  function a() {\n    $this->assertCount(1, $x);\n  }\n}", {"A > a": 1}),
    ("a.kt", "class A : FunSpec({\n  test(\"a\") {\n    x shouldBe 1\n    Assertions.assertEquals(1, x)\n  }\n})", {"\"a\"": 2}),
    ("a.scala", "class A extends FunSpec {\n  describe(\"b\") {\n    it(\"a\") {\n      intercept[E] { run(1) }\n    }\n  }\n}", {"A > \"b\" > \"a\"": 1}),
    ("a.sbt", "lazy val app = project in file(\".\")", {}),
    ("a.dart", "void main() {\n  test('a', () => expect(x, 1));\n}", {"'a'": 1}),
    ("a.lua", "function TestA:testB()\n  luaunit.assertEquals(1, x)\nend", {"TestA:testB": 1}),
    ("a.lua", "function test(x)\n  run(x)\nend", {}),
    ("a.t", "subtest a => sub {\n  $t->get_ok('/');\n  $t->status_is(200);\n};", {"a": 2}),
    ("a.cs", "class A {\n  [Fact]\n  void B() {\n    CollectionAssert.AreEqual(a, b);\n  }\n}", {"A > B": 1}),
    ("a.cpp", "BOOST_AUTO_TEST_CASE(a) {\n  BOOST_TEST(x);\n}", {"(a)": 1}),
)
# Other ways to write what a rule reports. None: nothing is wrong.
FORMS = (
    ("a.py", "try:\n    run(1)\n    run(2)\nexcept (ValueError, Exception) as e:\n    pass", "hidden-error"),
    ("a.py", "with contextlib.suppress(Exception):\n    run(1)\n    run(2)", "hidden-error"),
    ("a.py", "try:\n    run(1)\n    run(2)\nexcept:\n    pass", "hidden-error"),
    ("a.js", "run(1).catch((error) => {});", "hidden-error"),
    ("A.java", "class A {\n  void f() {\n    try {\n      run(1);\n      run(2);\n    } catch (Exception e) {\n      return null;\n    }\n  }\n}", "hidden-error"),
    ("a.cs", "class A {\n  void F() {\n    try {\n      run(1);\n      run(2);\n    } catch {\n    }\n  }\n}", "hidden-error"),
    ("a.rb", "begin\n  run(1)\n  run(2)\nrescue StandardError => e\n  nil\nend", "hidden-error"),
    ("a.rb", "begin\n  run(1)\n  run(2)\nrescue StandardError\nend", "hidden-error"),
    ("a.swift", "func f() {\n  do {\n    try run(1)\n    run(2)\n  } catch let e {\n    print(e)\n  }\n}", "printed-only-error"),
    ("a.rs", "#![allow(warnings)]", "blanket-suppression"),
    ("a.py", "with contextlib.suppress(KeyError):\n    run(1)\n    run(2)", None),
    ("a.rs", "fn f() {\n    match run(1) {\n        Ok(x) => x,\n        Err(_) => (),\n    }\n}", "hidden-error"),
    ("a.rs", "fn f() {\n    match run(1) {\n        Ok(x) => x,\n        Err(e) => eprintln!(\"{e}\"),\n    }\n}", "printed-only-error"),
    ("a.php", "<?php\ntry {\n  run(1);\n  run(2);\n} catch (A | Exception $e) {\n}", "hidden-error"),
    ("a.dart", "void f() {\n  try {\n    run(1);\n    run(2);\n  } on Exception {\n  }\n}", "hidden-error"),
    ("a.ex", "def f do\n  run(1)\n  run(2)\nrescue\n  _ -> nil\nend", "hidden-error"),
    ("a.R", "f <- function() {\n  try({\n    run(1)\n    run(2)\n  }, silent = TRUE)\n  run(3)\n}", "hidden-error"),
    ("a.R", "f <- function() {\n  x <- try(run(1), silent = TRUE)\n  run(x)\n}", None),
    ("a.go", "package a\nfunc f() {\n\tfor {\n\t\tbreak\n\t\trun(1)\n\t}\n}", "unreachable-code"),
    ("a.rb", "def f(x)\n  if x == 1\n    return 1\n    run(1)\n  end\nend", "unreachable-code"), ("a.rb", "def f(x)\n  return if x\n  run(1)\nend", None),
    ("a.sh", "f() {\n  if [ \"$1\" = 1 ]; then\n    return 1\n    run 1\n  fi\n}", "unreachable-code"),
    ("a.php", "<?php\nforeach ($a as $b) {\n  break;\n  run($b);\n}", "unreachable-code"), ("a.pl", "for my $b (@a) {\n  next;\n  run($b);\n}", "unreachable-code"),
    ("a.R", "for (b in a) {\n  break\n  run(b)\n}", "unreachable-code"),
    ("a.ex", "run(%{small: 1, large: 2, small: 3})", "repeated-key"), ("a.ex", "run(small: 1, small: 3)", None), ("a.lua", "run({ [\"a\"] = 1, [\"a\"] = 3 })", "repeated-key"),
    ("a.swift", "run([\"a\": 1, \"a\": 3])", "repeated-key"), ("a.pl", "my %s = (small => 1, small => 3);", "repeated-key"), ("a.R", "run(list(a = 1, a = 3))", "repeated-key"),
    ("a.R", "run(c(a = 1, a = 3))", None), ("a.cs", "class A { void F() { Run(new D { [\"a\"] = 1, [\"a\"] = 3 }); } }", "repeated-key"),
    ("a.go", "package a\nfunc f(x int) {\n\tif x == 1 {\n\t}\n}", "empty-branch"), ("a.swift", "func f(x: Int) {\n  if x == 1 {\n    run(1)\n  } else {\n  }\n}", "empty-branch"),
    ("a.rb", "def f(x)\n  if x\n    run(1)\n  else\n  end\nend", "empty-branch"), ("a.rb", "begin\n  run(1)\nrescue ArgumentError => e\n  raise e\nend", "pointless-handler"),
    ("a.py", "try:\n    run(1)\nexcept ValueError as e:\n    raise e", "pointless-handler"), ("a.py", "try:\n    run(1)\nexcept ValueError as e:\n    raise other", None),
    ("a.cs", "class A { void F() { try { Run(1); } catch (IOException) { throw; } } }", "pointless-handler"),
    ("a.kt", "val s = hashMapOf<String, Int>(\"a\" to 1, \"a\" to 3)", "repeated-key"), ("a.kt", "val s = listOf(\"a\" to 1, \"a\" to 3)", None),
    ("a.scala", "object A { val s = Map(\"a\" -> 1, \"a\" -> 3) }", "repeated-key"), ("a.sh", "declare -Ax s=([a]=1 [a]=3)", "repeated-key"),
    ("A.java", "class A {\n  Map m = Map.of(\"a\", 1, \"a\", 3);\n}", "repeated-key"), ("A.java", "class A {\n  Map m = Map.of(\"a\", 1, \"b\", 1);\n}", None),
    ("a.scala", "object A { def f() = try { run(1) } catch { case e: IOException => throw e } }", "pointless-handler"),
    ("A.java", "class A {\n  void f(int x) {\n    System.out.println(\"x = \" + x);\n  }\n}", "debug-leftover"), ("a.go", "package a\nfunc f(x int) {\n\tfmt.Printf(\"x: %v\\n\", x)\n}", "debug-leftover"),
    ("a.rs", "fn f(x: i32) {\n    println!(\"x: {:?}\", x);\n}", "debug-leftover"), ("a.cpp", "void f(int x) {\n  std::cout << \"x: \" << x << std::endl;\n}", "debug-leftover"),
    ("a.sh", "echo \"x: $x\"", None), ("a.go", "package a\nfunc f(x int) {\n\tlog.Printf(\"x: %v\", x)\n}", None),
    ("a.sh", "if [ \"$a\" = \"$a\" ]; then\n  run 1\nfi", "self-comparison"),
    ("a.rs", "fn f() {\n    loop {\n        break;\n        run(1);\n    }\n}", "unreachable-code"),
    ("a.js", "switch (a) {\n  case 1:\n    return 1;\n    run(1);\n}", "unreachable-code"),
    ("a.js", "function f(a) {\n  return a;\n  for (const b of a) run(b);\n}", "unreachable-code"),
    ("a.c", "int f(void) {\n  goto end;\n  run(1);\nend:\n  return 1;\n}", "unreachable-code"),
    ("a.cpp", "int f() {\n  throw E();\n  run(1);\n}", "unreachable-code"),
    ("a.rb", "def f\n  raise 'x'\n  run(1)\nend", "unreachable-code"), ("a.rb", "def f(x)\n  raise 'x' if x\n  run(1)\nend", None),
    ("a.php", "<?php\nfunction f() {\n  throw new E();\n  run(1);\n}", "unreachable-code"),
    ("a.scala", "object A {\n  def f() = {\n    throw new E\n    run(1)\n  }\n}", "unreachable-code"),
    ("a.dart", "void f() {\n  throw E();\n  run(1);\n}", "unreachable-code"),
    ("a.lua", "while a do\n  break\n  run(1)\nend", "unreachable-code"),
    ("a.pl", "sub f {\n  die 'x';\n  run(1);\n}", "unreachable-code"), ("a.pl", "sub f {\n  die 'x' if $x;\n  run(1);\n}", None),
    ("a.R", "f <- function() {\n  stop('x')\n  run(1)\n}", "unreachable-code"),
    ("a.py", "if a and b and c:\n    run(1)\nif a and b and c:\n    run(2)", "repeated-condition"), ("a.py", "if a and b:\n    run(1)\nif a and b:\n    run(2)", None),
    ("a.ts", "if (a || !b || c) { run(1); }\nif (a || !b || c) { run(2); }", "repeated-condition"),
    ("a.go", "package a\nfunc f() {\n\tif a && b && c {\n\t\trun(1)\n\t}\n\tif a && b && c {\n\t\trun(2)\n\t}\n}", "repeated-condition"),
)

PAREN = ("if (x > 1) {", "} else if (x > 1) {", "} else {", "}")
PLAIN = ("if x > 1 {", "} else if x > 1 {", "} else {", "}")
DOLLAR = ("if ($x > 1) {", "} elsif ($x > 1) {", "} else {", "}")
# How to write `if`, an `else if` with the same condition, `else` and the end.
DECISIONS = {"Python": ("if x > 1:", "elif x > 1:", "else:", ""), "Ruby": ("if x > 1", "elsif x > 1", "else", "end"), "Go": PLAIN, "Rust": PLAIN, "Swift": PLAIN,
             "Lua": ("if x > 1 then", "elseif x > 1 then", "else", "end"), "Bash": ("if test $x -gt 1; then", "elif test $x -gt 1; then", "else", "fi"),
             "Elixir": ("if x > 1 do", None, "else", "end"), "Perl": DOLLAR, "PHP": tuple(part.replace("elsif", "elseif") for part in DOLLAR)}
VARIABLES = {"TypeScript": "const {} = ", "Go": "{} := ", "Java": "int {} = ", "Rust": "let {} = ", "C#": "var {} = ", "PHP": "${} = ", "Kotlin": "val {} = ", "Swift": "let {} = ",
             "C": "int {} = ", "C++": "auto {} = ", "Scala": "val {} = ", "Dart": "final {} = ", "Lua": "local {} = ", "R": "{} <- ", "Bash": "local {}=", "Perl": "my ${} = "}


def app_with(sample, code, *, name="gather", inputs=("x",)):
    """The application with one more function."""
    head, end = sample["function"]
    listed = ", ".join(sample["parameter"].format(item) for item in inputs)
    return sample["app"].format(f"{head.format(name, listed)}\n{textwrap.indent(code, '    ')}\n{end.format()}\n")


def with_test(sample, code, mark=""):
    return sample["test"].format(mark, textwrap.indent(code, "    ") + "\n")


class LanguageTests(RuleCase):
    def test_forms_of_tests(self):
        for path, code, checks in CHECKS:
            with self.subTest(code=code):
                self.assertEqual({name: len(test.asserts) for name, test in facts.read(path, f"{code}\n").tests.items()}, checks)

    def test_forms_of_findings(self):
        for path, code, rule in FORMS:
            with self.subTest(code=code):
                self.assertEqual([found for find in rules.FILE_RULES for found, *_ in find(facts.read(path, f"{code}\n"))], [rule] if rule else [])

    def test_forms_of_functions(self):
        for path, code, inputs, depth in (
            ("A.java", "class A {\n  void f(int a, int... rest) {\n    run(1);\n  }\n}", ["a", "rest"], 0),
            ("a.kt", "fun f(a: Int, vararg rest: Int) {\n  when (a) {\n    1 -> if (b) {\n      run(1)\n    }\n  }\n}", ["a", "rest"], 2),
            ("a.kt", "fun f() {\n  if (a) {\n    run(1)\n  } else if (b) {\n    run(2)\n  }\n}", [], 1),
            ("a.cpp", "void f(int a) {\n  for (auto b : c) {\n    if (a) { run(1); }\n  }\n}", ["a"], 2),
            ("a.ts", "class A {\n  private f = (a: number) => {\n    run(a);\n  };\n}", ["a"], 0),
            ("a.js", "const f = (a) => {\n  run(a);\n};", ["a"], 0),
            ("a.js", "exports.f = (a) => {\n  run(a);\n};", ["a"], 0),
            ("a.lua", "M.f = function(a)\n  run(a)\nend", ["a"], 0),
            ("a.js", "function* f(a) {\n  yield a;\n}", ["a"], 0),
        ):
            with self.subTest(code=code):
                function, = facts.read(path, f"{code}\n").functions
                self.assertEqual((function.name, function.parameters, function.branches[0]), ("f", inputs, depth))

    def check_statements(self, _language, sample, name, _, app):
        run = sample["step"].format(1)
        broken = lambda action: sample.get("try", "").format(action)
        mark = sample["comment"]
        everything, rethrown = [], re.fullmatch(r"(throw|raise)( [$]?[a-z]+)?;?", sample.get("handled", ""))
        for rule, code in (
            ("hidden-error", broken("")), ("hidden-error", sample.get("empty") and broken(sample["empty"])),
            ("printed-only-error", broken(sample.get("print"))), ("placeholder", sample["unfinished"]),
            ("blanket-suppression", sample["suppress"]), ("narration", sample["loop"]),
            ("pointless-handler", rethrown and broken(sample["handled"])),
            ("edit-note", f"{mark} Changed to use the new client\n{run}"), ("debug-leftover", f"{sample['debug']}\n{run}"),
            ("commented-out-code", f"{sample['commented']}\n{run}"), ("unreachable-code", f"{sample['return']}\n{run}"),
        ):
            if rule in sample.get("without", ()) or not code:
                continue
            self.check({name: app}, {name: app_with(sample, code)}, rule)
            everything.append(code)
        notes = "\n".join(f"{mark} {text}\n{run}" for text in ("... existing code ...", "\U0001F680 start the work", "1. prepare part", "2. prepare part", "3. prepare part"))
        self.check({name: app}, {name: app_with(sample, notes)}, "chat-leftover", "decorative-emoji", "numbered-steps")
        everything = "\n".join([*everything, notes])
        self.check({name: app_with(sample, everything)}, {name: app_with(sample, f"{run}\n{everything}")})  # none of it is new
        fine = (run if rethrown else broken(sample.get("handled")), broken(f"{mark} the cache is rebuilt later\n"), f"{mark} Old version of macOS might not allow this",
                f"{mark} The server closes idle connections after a minute", f"{run}\n{sample['return']} {mark} nothing is left to do")
        self.check({name: app}, {name: app_with(sample, "\n".join(fine))})

    def check_tests(self, _language, sample, name, test, app):
        exact, second = sample["exact"], sample["second"]
        both = f"{exact}\n{second}"
        for label, old, new, mark, expected in (
            ("removed check", both, exact, "", ["weakened-test"]), ("looser check", exact, sample["loose"], "", ["weakened-test"]),
            ("skipped", exact, exact, sample["skip"], ["skipped-test"]),
            ("mocked", exact, f"{sample.get('mock')}\n{exact}", "", ["mocked-test"]),
        ):
            if label == "mocked" and "mock" not in sample:
                continue
            self.check({name: app, test: with_test(sample, old)}, {test: with_test(sample, new, mark)}, *expected)
        files = {name: app, test: with_test(sample, exact)}
        self.check(files, {test: with_test(sample, f"{sample['wait']}\n{exact}")}, "fixed-wait")
        other = files[test].replace("4", "5")
        self.check(files, {test: other}, "changed-expectation")
        self.check(files, {test: other, name: app.replace("2", "3")})  # so did the code
        self.check(files, {test: files[test].replace("2", "5")})  # another input
        self.check(files, {test: None}, "removed-test")
        if not test.endswith((".sh", ".bash", ".bats")):  # where every command is a check
            self.check({name: app}, {test: with_test(sample, sample["step"].format(1))}, "empty-test")
        self.check(files, {test: files[test].replace("oubles", "ounts")})  # renamed

    def check_functions(self, language, sample, name, test, app):
        run, mark = sample["step"].format(1), sample["comment"]
        many = lambda count: "\n".join(sample["step"].format(number) for number in range(count))
        opening, closing = sample.get("if", ("", ""))
        nest = sample.get("nest") or (lambda depth: "\n".join([*(opening.format(level) for level in range(depth)), run, *[closing.format()] * depth]))
        for _, rule, accepted, slop in (
            ("long", "overgrown-function", many(90), many(130)), ("deep", "overgrown-function", nest(5), nest(6)),
            ("branches", "overgrown-function", "\n".join([nest(1)] * 20), "\n".join([nest(1)] * 25)),
            ("emptied", "emptied-function", f"{many(3)}\n{sample['return']}", sample["fixed"]),
        ):
            self.check({name: app_with(sample, accepted)}, {name: app_with(sample, slop)}, rule)
        private = app_with(sample, run, name="tidyNames")
        self.check({name: app}, {name: private}, "unused-function", skip=())
        self.check({name: app}, {name: app_with(sample, run, name="handleStuff")}, "vague-name")
        other = name.replace("pp.", "ther.")
        copied = app_with(sample, sample["copy"])
        self.check({name: copied}, {other: copied.replace("gather", "collect").replace("oad", "ead")}, "copied-function")
        steps = "\n".join(sample["step"].format(f'"a value that is long enough {number}"') for number in range(9))
        longer = app_with(sample, f"{many(40)}\n{steps}", name="collect").replace("oad", "ead")
        self.check({name: app}, {name: app_with(sample, steps), other: longer}, "repeated-steps")
        first, again, otherwise, end = DECISIONS.get(language, PAREN)
        decide = lambda *codes: app_with(sample, "\n".join(code if code in (first, again, otherwise, end) else f"    {code}" for code in codes if code))
        second = sample["step"].format(2)
        self.check({name: app}, {name: decide(first, run, otherwise, second, end)})
        self.check({name: app}, {name: decide(first, run, otherwise, run, end)}, "repeated-branch")
        if again:
            self.check({name: app}, {name: decide(first, run, again, second, end)}, "repeated-branch")
        nothing = {"Python": "pass", "Bash": ":"}.get(language, "")
        condition = next(text for text in ("$x > 1", "test $x -gt 1", "x > 1") if text in first)
        always = {"Python": "True", "R": "TRUE", "Perl": "1"}.get(language, "true")
        same = "[ $x = $x ]" if language == "Bash" else condition.replace("1", condition.split()[0])
        equal = "[ $x = {} ]" if language == "Bash" else condition.replace("> 1", "== {}")
        chain = lambda count: "\n".join([*(f"{(again if number else first).replace(condition, equal.format(number))}\n    {sample['step'].format(number)}" for number in range(count)), end])
        block = lambda *codes: "\n".join(codes)
        self.check({name: app}, {name: app_with(sample, block(first, f"    {nothing}", otherwise, f"    {run}", end, first.replace(condition, always), f"    {run}", end,
                                                              first.replace(condition, same), f"    {run}", end, chain(5) if again else ""))},
                   "empty-branch", "fixed-condition", "self-comparison", *(["long-choice"] if again else []))
        self.check({name: app}, {name: app_with(sample, block(first, f"    {mark} the cache has it already", f"    {nothing}", otherwise, f"    {run}", end, chain(4) if again else ""))})
        kept = VARIABLES.get(language, "{} = ").format("kept") + run
        self.check({name: app}, {name: app_with(sample, f"{kept}\n{run}")}, "unused-variable")
        use = sample["step"].format("$kept" if language in ("PHP", "Perl", "Bash") else "kept")
        self.check({name: app}, {name: app_with(sample, f"{kept}\n{use}")})
        named = lambda letters: "\n".join([*(VARIABLES.get(language, "{} = ").format(letter) + run for letter in letters), many(8)])
        self.check({name: app}, {name: app_with(sample, named("abcd"))})
        self.check({name: app}, {name: app_with(sample, named("abcdf"))}, "cryptic-names")
        crowded = lambda count: "; ".join([run.rstrip(";")] * count) + ";" * run.endswith(";")
        self.check({name: app}, {name: app_with(sample, crowded(3))})
        self.check({name: app}, {name: app_with(sample, crowded(4))}, "crowded-line")
        public = lambda new: sample["app"].format(sample["public"].format(new))
        self.check({name: public("tidyNames"), "README.md": "Call tidyNames.\n"}, {name: public("tidy")}, "stale-docs")
        if not sample["parameter"]:
            return
        inputs = [f"input{number}" for number in range(8)]
        self.check({name: app}, {name: app_with(sample, run, inputs=inputs[:7])})
        self.check({name: app}, {name: app_with(sample, run, inputs=inputs)}, "overgrown-function")
        use = sample["step"].format("$limit" if "$" in sample["parameter"] else "limit")
        self.check({name: app_with(sample, f"{run}\n{use}", inputs=("x", "limit"))}, {name: app_with(sample, run, inputs=("x", "limit"))},
                   "ignored-input")

    def check_optional_rules(self, language, sample, name, _, app):
        first, _, otherwise, end = DECISIONS.get(language, PAREN)
        step, mark, given = sample["step"].format, sample["comment"], "$x" if "$" in sample["parameter"] or language == "Bash" else "x"
        condition = next(text for text in ("$x > 1", "test $x -gt 1", "x > 1") if text in first)
        negated = f"not {given}" if language in ("Python", "Lua", "Elixir") else "! test $x" if language == "Bash" else f"!{given}"
        decide = lambda test: "\n".join([first.replace(condition, test), f"    {step(1)}", otherwise, f"    {step(2)}", end])
        many = lambda count: "\n".join(step(number) for number in range(count))
        leave = "\n".join([first, f"    {'return x' if language == 'Elixir' else sample['return']}", end])
        text = lambda count: "\n".join([step('"the first page"')] * count)
        values = {"Python": "True, False, None", "Go": "true, false, nil", "Rust": "true, false, None", "Swift": "true, false, nil", "Ruby": "true, false, nil", "Lua": "true, false, nil",
                  "Elixir": "true, false, nil", "R": "TRUE, FALSE, NULL", "C": "true, false, NULL"}.get(language, "true, false, null")
        flag = {"TypeScript": "{}: boolean", "Go": "{} bool", "Java": "boolean {}", "Rust": "{}: bool", "C#": "bool {}", "PHP": "${} = false", "Kotlin": "{}: Boolean", "Swift": "_ {}: Bool",
                "C": "bool {}", "C++": "bool {}", "Scala": "{}: Boolean", "Dart": "bool {}", "R": "{} = FALSE"}.get(language, "{}=False")
        flagged = lambda count: app_with({**sample, "parameter": flag}, step(1), inputs=[f"flag{number}" for number in range(count)])
        guarded = lambda count: sample["try"].replace(next(call for call in ("save(x)", "Save(x)", "save($x)") if call in sample["try"]), "\n    ".join(
            step(number).replace("{", "{{").replace("}", "}}") for number in range(count))).format("")
        dated = [f"{mark} Changed for the shop on 2026-03-01\n{step(1)}", f"{mark} Changed for the shop\n{step(1)}"]
        cases = {
            "long-line": [step(f'"{"x" * 150}"'), step(f'"{"x" * 90}"')], "open-task": [f"{mark} TODO: check the size\n{step(1)}", f"{mark} what is left to do\n{step(1)}"],
            "dated-comment": dated, "undocumented-function": [many(12), f"{mark} Runs everything\n{many(12)}"], "negated-condition": [decide(negated), decide(condition)],
            "magic-number": [decide(condition.replace("1", "37")), decide(condition)], "repeated-text": [text(4), text(3)], "fixed-pause": [sample["wait"], step(1)],
            "local-address": [step('"http://localhost:3000/a"'), step('"https://example.com/a"')],
            "bare-values": language != "Bash" and [step(values), step(values.replace(values.split(", ")[1], "4"))],
            "many-exits": language != "Elixir" and ["\n".join([leave] * 8), "\n".join([leave] * 7)], "plain-print": language != "Bash" and "print" in sample and [sample["print"], step(1)],
            "unused-input": sample["parameter"] and [f"{step(1)}\n{step(2)}", f"{step(1)}\n{step(given)}"],
            "forwarding-function": sample["parameter"] and [step(given), step(1)],
            "long-try": language not in ("Go", "Rust", "R", "Lua") and "try" in sample and [guarded(45), guarded(20)],
            "many-flags": language not in ("Python", "Ruby", "Lua", "Elixir", "Perl", "Bash") and [flagged(3), flagged(2)],
        }
        for rule, codes in cases.items():
            for code, expected in zip(codes or (), (True, False)):
                with self.subTest(rule, expected=expected):
                    source = code if rule == "many-flags" else app_with(sample, code)
                    self.assertEqual(rule in {found for find in optional.optional_rules(140) for found, *_ in find(facts.read(name, source))}, expected, source[-600:])


def add_tests():
    """One test per check and language, so that a failure names both and they can run side by side."""
    for check in [name for name in vars(LanguageTests) if name.startswith("check_")]:
        for language, sample in SAMPLES.items():
            def test(self, check=check, language=language, sample=sample):
                getattr(self, check)(language, sample, *sample["files"], sample["app"].format(""))
            label = language.lower().replace("+", "p").replace("#", "sharp")
            setattr(LanguageTests, f"{check.replace('check_', 'test_')}_{label}", test)


add_tests()

if __name__ == "__main__":
    unittest.main()
