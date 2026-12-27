"""Read one version of one file into facts that mean the same in every language."""

import re
from collections import defaultdict
from dataclasses import dataclass, field
from functools import cached_property
from itertools import takewhile

from tree_sitter import QueryCursor

from .languages import decoded, language_of

LONGEST_CODE = 1000  # characters; a longer line holds data
# <skip> and the like stand for a language's own words, which its query file lists.
SKIP_CALL = r"((skip|pending)$|(skip|pending)[ (][\"']|<skip>)\b"
SETUP = r"(\w+ )*(setUp(Class|Module|\b|[A-Z(])|(setup|before(Each|All)?)\b)|<setup>"
NESTING = re.compile(r"(if|for|for_in|for_range|foreach|enhanced_for|while|do|loop|try|try_with_resources|with|using|switch|match|when|select|conditional|c_style_for|repeat|\w+_switch)"
                     r"_(statement|expression|loop)|if|unless|while|until|for|case|begin")
ELSE_IF = re.compile(r"el(se_?|s)?if(_\w+)?")
# Checks that can never fail: `assert True`, `assertEquals(4, 4)`, `assert x == x`, `expect(1).toBe(1)` and `[ 1 = 1 ]`.
PLAIN = r"([^\s,()]+|\"[^\"]*\"|'[^']*')"
ALWAYS_TRUE = re.compile(rf"""(?![^(\s]*(?:not|false|unequal|refute))(?:
    [\w.:>$-]*(?:assert|expect|require|\bok\b)[\w.:>$-]*!?[\s(]+(?:t,\ *)?true\)?(?:,\ *["'].*)?(?:\.to\w+\((?:true)?\))?
    |[\w.:>$-]*(?:assert|expect|require)[\w.:>$-]*(?:eq|same)\w*!?[\s(]+(?:t,\ *)?{PLAIN},\ *\1
    |assert[\s(]+{PLAIN}\ (?:={{2,3}}|is)\ \2
    |expect\({PLAIN}(?:,\ *|\)\.(?:to\w+|to[.\ ](?:eq|equal|be))[(\ ]+)\3
    |\[+\ {PLAIN}\ (?:==?|-eq)\ \4\ \]+)[);]*""", re.IGNORECASE | re.VERBOSE)
COMMENT_MARKS = ("#", "//", "*", "/*", "--")
BODY = re.compile("block|statement|^begin$|braced")
INNER = re.compile(r"(function|class|method)_(definition|declaration|body|item)|(singleton_)?method|class|(arrow|anonymous|local)_function\w*"
                   r"|(function|closure)_expression|func_literal|lambda\w*|anonymous_subroutine_expression")
REPEATS = re.compile("while|for_|foreach|^for$|loop|until|repeat|closure|async_block|comment")
ENDLESS = re.compile(rb"(while\s*\(?\s*(true|1)\b|for\s*(\(\s*;\s*;\s*\)|\{)|loop\b)", re.IGNORECASE)
EXPRESSION = re.compile("^(array|parenthesized_expression|string|integer|number)$|call|infix|macro|^return|identifier$|literal$|^(null|nil|none|true|false|unit)$")


class Block:
    """A function, class, test or error handler. Its span is its body, so two functions compare equal whatever they are called."""

    def __init__(self, language, source, node, name=None, body=None, tried=None, inputs=None):
        span = body or node  # some grammars leave an empty body out
        self.language, self.name, self.named, self.body, self.span = language, name and text_of(name), name, body, span
        self.guarded, self.inputs = tried, inputs  # what an error handler guards, and the parameters if they are not next to the body
        self.line, self.offset, self.start, self.end = line_of(node), node.start_byte, span.start_byte, span.end_byte
        self.text = decoded(source[node.start_byte:max(node.end_byte, span.end_byte)])  # the body can follow the node
        self.asserts, self.always_true = [], False  # checks that can never fail are left out of the others
        self.skipped = self.may_skip = False  # always, or under some condition
        self.reachable = False  # a framework or another project may call it
        self.inner = []  # texts of the functions directly inside this one

    @cached_property
    def statements(self):
        """The statements directly inside it."""
        return statements_in(self.body)

    @cached_property
    def tried(self):
        """The statements that an error handler guards."""
        node = self.guarded
        return [] if node is None else statements_in(node) if BODY.search(node.type) else [text_of(node)]

    def __contains__(self, other):
        return self.start <= other.start < self.end

    @cached_property
    def last(self):
        """The number of its last line."""
        return self.line + self.text.count("\n")

    @cached_property
    def header(self):
        """What stands before the body, such as the name and the parameters."""
        return decoded(self.text.encode()[:max(0, self.start - self.offset)])

    @cached_property
    def tokens(self):
        """Every token except comments, in order. A string is one token."""
        found, stack = [], [self.span]
        while stack:
            node = stack.pop()
            if node.child_count and "string" not in node.type:
                stack.extend(reversed([child for child in node.children if "comment" not in child.type]))
            elif node.start_byte < self.end:
                found.append(node.text)
        return tuple(found)

    def places(self, pattern):
        """Where the pattern fits the code of the block, and not just the contents of a string: (match, nodes around it)."""
        for match in pattern.finditer(self.text):
            position = self.offset + len(self.text[:match.start()].encode())
            around = list(upward(self.body and self.body.descendant_for_byte_range(position, position + 1)))
            if not any("string" in node.type and node.start_byte < position for node in around):
                yield match, around

    def uses(self, pattern):
        return any(True for _ in self.places(pattern))

    def waits(self, pattern):
        """(line, text) of what fits in the test itself, not in a loop that polls or a function that stands in for slow work."""
        for match, around in self.places(pattern):
            inside = around[:around.index(self.body)] if self.body in around else []
            if not any(INNER.fullmatch(node.type) or REPEATS.search(node.type) for node in inside):
                yield self.line + self.text.count("\n", 0, match.start()), match

    @cached_property
    def code_lines(self):
        """How many there are, without those of functions inside, which are measured themselves."""
        def count(text):
            return sum(bool(line.strip()) and not line.strip().startswith(COMMENT_MARKS) for line in text.split("\n"))

        return count(self.text) - sum(map(count, self.inner))

    @cached_property
    def branches(self):
        """How many conditions, loops and handlers are inside each other, and how many there are. An `else if` is not deeper than its `if`."""
        deepest, count, stack = 0, 0, [(self.body, 0)]
        while stack:
            node, depth = stack.pop()
            deepest = max(deepest, depth)
            for child in node.named_children:
                if INNER.fullmatch(child.type):
                    continue
                chained = child.type.startswith("if") and (
                    node.type == "else_clause" or any(item.prev_sibling and item.prev_sibling.type == "else" for item in (node, child)))
                nested = nests(child, self.language)
                count += bool(nested or ELSE_IF.fullmatch(child.type))
                stack.append((child, depth + bool(nested and not chained)))
        return deepest, count

    @cached_property
    def parameters(self):
        """Names of the parameters that callers pass by position."""
        parent, names = self.body.parent, []
        group = self.inputs or next((child for child in (*parent.children_by_field_name("parameters"), *parent.named_children)
                                     if re.search("param", child.type) and not re.search("type_param|^parameter$", child.type)), parent)
        items = group.named_children
        if group is parent or any(item.type == "parameter" for item in items):
            items = [item for item in items if item.type == "parameter"]  # without default values and attributes
        for item in items:
            if text_of(item) == "*":
                break  # callers name the rest
            if item.type.startswith("optional_formal") or item.type == "parameter_declaration" and not (
                    item.child_by_field_name("name") or item.child_by_field_name("declarator")) or item.child_by_field_name("default"):
                continue  # named by the callers, or only a type
            if item.type == "spread_parameter":
                item = item.named_children[-1]
            named = [node for node in item.children_by_field_name("name") if "type" not in node.type]
            for node in named or [item.child_by_field_name("pattern") or innermost(item)]:
                words = re.findall(r"\w+", text_of(node))
                word = words and words[0 if node is item else -1]  # `mut name` and `ref name` end in the name
                if word and not re.search("comment|self|keyword|block", item.type) and word not in ("self", "cls", "this"):
                    names.append(word)
        return names


@dataclass
class Comment:
    line: int
    text: str  # without markers; neighbouring comment lines are joined with newlines
    code: str  # the line a single-line comment stands above

    @cached_property
    def last(self):
        return self.line + self.text.count("\n")


@dataclass
class Facts:
    language: object
    lines: list
    root: object
    source: bytes  # what the grammar read; the text of the root leaves out blank lines at the top
    comments: list = field(default_factory=list)
    functions: list = field(default_factory=list)
    handlers: list = field(default_factory=list)
    imports: list = field(default_factory=list)  # (line, name)
    files: list = field(default_factory=list)  # (line, path from this file) of imports that name a file
    silenced: list = field(default_factory=list)  # (line, text)
    imported: list = field(default_factory=list)  # (line, name) that an import makes available in the file
    unreachable: list = field(default_factory=list)  # (line, text) of code after a statement that always leaves
    scopes: list = field(default_factory=list)  # classes and test groups
    in_tests: list = field(default_factory=list)  # (first, last) line of tests that stand next to the code they check
    setups: list = field(default_factory=list)  # code that runs before every test
    tests: dict = field(default_factory=dict)  # name including its class or group: Block

    @cached_property
    def nodes(self):
        """Every node by its type, so that a rule only visits those it is about."""
        found, cursor = defaultdict(list), self.root.walk()  # twice as fast as reading the children of each node
        while True:
            node = cursor.node
            found[node.type].append(node)
            if cursor.goto_first_child():
                continue
            while not cursor.goto_next_sibling():
                if not cursor.goto_parent():
                    return found

    def named(self, pattern):
        return [node for kind, group in self.nodes.items() if pattern.fullmatch(kind) for node in group if node.is_named]

    @cached_property
    def commented(self):
        """Numbers of the lines that hold a comment."""
        return {number for comment in self.comments for number in range(comment.line, comment.last + 1)}

    def tries_again(self, block):
        """Whether it stands in an endless loop, which polls until something works."""
        around = upward(self.root.descendant_for_byte_range(block.offset, block.end))
        return any(ENDLESS.match(node.text) for node in takewhile(lambda node: node.parent and not INNER.fullmatch(node.type), around))

    def in_text(self, number, before):
        """Whether the place after these characters of a line is inside a string."""
        place = (number - 1, len(before.encode("utf-8", "replace")))
        return any("string" in node.type for node in upward(self.root.descendant_for_point_range(place, place)))

    @cached_property
    def shared_setup(self):
        """The file without its tests."""
        source, end, parts = self.source, 0, []
        for test in sorted(self.tests.values(), key=lambda test: test.start):
            parts.append(source[end:test.offset])
            end = max(end, test.end)
        return decoded(b"".join([*parts, source[end:]]))


def text_of(node):
    return decoded(node.text)


def one_line(node):
    return " ".join(text_of(node).split())


def line_of(node):
    return node.start_point[0] + 1


def last_line(node):
    """Some grammars end a comment after its line break, at the start of the next line."""
    return node.end_point[0] + bool(node.end_point[1])


def innermost(node):
    """The declared name in `char *name[3]`, which C wraps in declarators, or in `name \\\\ default`."""
    while inner := node.child_by_field_name("declarator") or (
            node.child_by_field_name("left") if node.type == "binary_operator" else None):
        node = inner
    return node


def nests(node, language):
    return NESTING.fullmatch(node.type) or (
        node.type == "call" and node.children[-1].type == "do_block" and language.fill("<nests>").fullmatch(text_of(node.children[0])) is not None)


def statements_in(body):
    if body is None:
        return []  # some grammars leave an empty body out
    if EXPRESSION.search(body.type):
        return [text_of(body)] if body.text else []  # damaged code can lack it
    if body.named_child_count == 1 and body.named_children[0].type in ("statement_list", "statements", "block"):
        body = body.named_children[0]
    pattern = body.child_by_field_name("pattern")  # of a `case`, whose statements follow it directly
    return [text_of(child) for child in body.named_children
            if child != pattern and child.text and not re.search("comment|^(rescue|ensure|else|after|catch)(_block)?$", child.type)]


def upward(node):
    """The node and everything around it."""
    while node:
        yield node
        node = node.parent


def outermost(nodes):
    end = -1
    for node in sorted(nodes, key=lambda node: (node.start_byte, -node.end_byte)):
        if node.start_byte >= end:
            end = node.end_byte
            yield node


def file_name(name):
    """The path in an import. In `from ..shop.cart import x`, the first dot is this folder and every other one a folder above."""
    name = re.split("[\"']", name)[0]  # Dart can add other files for some platforms
    steps = re.fullmatch(r"(\.+)([\w.]*)", name)
    return f"./{'../' * (len(steps[1]) - 1)}{steps[2].replace('.', '/')}" if steps else name.removeprefix("/")


def read(path, source):
    """The facts of one file."""
    language = language_of(path)
    parser, query = language.compiled
    raw = language.prepare(source).encode("utf-8", "replace")
    root = parser.parse(raw).root_node
    facts = Facts(language, source.split("\n"), root, raw)
    reachable, in_tests = set(), []
    found = {name: {} for name in ("comment", "assert", "scope", "test", "function", "handler")}
    for _, captures in QueryCursor(query).matches(root):
        parts = {name: nodes[0] for name, nodes in captures.items()}
        if node := parts.get("import"):
            facts.imports.append((line_of(node), text_of(node).strip("\"'").removeprefix("package:").split("::")[0]))
        elif node := parts.get("file"):
            facts.files.append((line_of(node), file_name(text_of(node).strip("\"'"))))
        elif node := parts.get("silenced"):
            facts.silenced.append((line_of(node), text_of(node)))
        elif node := parts.get("reachable"):
            reachable.add(node.id)
        elif node := parts.get("in_tests"):
            in_tests.append((node.start_byte, node.end_byte))
        elif node := parts.get("imported"):
            if not any(item.type.startswith("try") for item in upward(node)):  # which only asks whether a package is there
                facts.imported.append((line_of(node), text_of(node).split(".")[-1]))
        elif node := parts.get("unreachable"):
            if not re.search("comment|directive|preproc", node.type) and not node.parent.has_error:
                facts.unreachable.append((line_of(node), text_of(node)))
        for kind, nodes in found.items():
            if node := parts.get(kind):
                # A decorated definition also matches without its decorators; keep the larger one.
                key = parts.get(f"{kind}.body", node).id
                known, others = nodes.get(key, (node, {}))
                nodes[key] = min(node, known, key=lambda item: item.start_byte), others | parts
    blocks = {kind: [(node, Block(language, raw, node, *(parts.get(f"{kind}.{part}") for part in ("name", "body", "tried", "parameters")))) for node, parts in found[kind].values()]
              for kind in ("scope", "test", "function", "handler")}
    facts.files += [(line, name) for line, name in facts.imports if name.startswith(".")]
    facts.in_tests = [(raw.count(b"\n", 0, start) + 1, raw.count(b"\n", 0, end) + 1) for start, end in in_tests]
    for kind in ("function", "handler"):
        blocks[kind] = [(node, block) for node, block in blocks[kind] if not any(start <= block.start < end for start, end in in_tests)]
    facts.functions = [block for _, block in blocks["function"]]
    for block in facts.functions:
        block.name, block.reachable = block.name.split("::")[-1], block.named.id in reachable
    around = []
    for block in sorted(facts.functions, key=lambda item: (item.offset, -item.end)):
        while around and around[-1].end < block.end:
            around.pop()
        if around:
            around[-1].inner.append(block.text)
        around.append(block)
    facts.handlers = [block for _, block in blocks["handler"]]
    facts.scopes = [block for _, block in blocks["scope"]]
    setup, skip = language.fill(SETUP), language.fill(SKIP_CALL)
    facts.setups = [block for kind in ("function", "scope") for _, block in blocks[kind] if setup.match(block.text)]
    all_skipped = any(map(language.fill("<skips_all>").match, facts.lines))
    asserts = list(outermost(node for node, _ in found["assert"].values()))
    for node, test in sorted(blocks["test"], key=lambda pair: pair[1].start):
        # Where the grammar fails, a test can run into the next ones. Their checks are not its own.
        inside = [other for _, other in blocks["test"] if test.start < other.start < test.end]
        around = [(scope, block) for scope, block in blocks["scope"] if test in block]
        test.asserts = [one_line(item) for item in asserts if test.start <= item.start_byte < test.end
                        and not any(other.start <= item.start_byte < other.end for other in inside)]
        real = [item for item in test.asserts if not ALWAYS_TRUE.fullmatch(item)]
        test.asserts, test.always_true = real, len(real) < len(test.asserts)
        if not test.asserts and not test.always_true and test.statements and language.fill("<helper>").match(test.statements[-1]):
            continue
        mark = found["test"][test.body.id][1].get("test.mark", node)  # an attribute that stands before the test
        headers = [decoded(raw[item.start_byte:block.start]) for item, block in (*around, (mark, test))]
        headers.append(decoded(raw[test.end:max(node.end_byte, raw.find(b"\n", test.end))]))  # options can follow the test
        test.skipped = all_skipped or any(map(language.fill("<skipped>").search, headers)) or any(map(skip.match, test.statements))
        test.may_skip = test.uses(skip) and not language.fill("<slow>").search(test.text)
        test.name = " > ".join([block.name for _, block in around] + [test.name])
        facts.tests[test.name] = test
    facts.comments = list(join_comments([node for node, _ in found["comment"].values()], facts))
    return facts


def join_comments(nodes, facts):
    """Comments on neighbouring lines are read as one. A comment above a function documents it, so it gets no code."""
    documented = {block.line for block in facts.functions}

    def own_line(node):
        return not facts.lines[node.start_point[0]].encode("utf-8", "replace")[:node.start_point[1]].strip()

    def join(group):
        first, last = line_of(group[0]), last_line(group[-1])
        text = "\n".join(re.sub("^--+ *", "", line.strip("/#*! \t\r")) for node in group for line in text_of(node).rstrip("\n").split("\n"))
        above_code = first == last < len(facts.lines) and own_line(group[0]) and last + 1 not in documented
        return Comment(first, text, facts.lines[last].strip() if above_code else "")

    group = []
    for node in sorted(nodes, key=lambda node: node.start_byte):
        if group and not (own_line(node) and own_line(group[-1]) and line_of(node) == last_line(group[-1]) + 1):
            yield join(group)
            group = []
        group.append(node)
    if group:
        yield join(group)
