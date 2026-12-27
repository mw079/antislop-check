"""Rules about the design of new code: conditions that say too much, too little or nothing, unused values and vague errors.

They look at the syntax tree, at shapes that the grammars share. Only Elixir writes `if` as a call and needs a few lines of its own.
"""

import re
from collections import Counter
from itertools import islice

from .facts import ELSE_IF, INNER, LONGEST_CODE, line_of, one_line, text_of
from .languages import decoded

IF = re.compile(r"if(_statement|_expression)?|conditional_statement")
ELSE = re.compile(r"el(se|s?if)\w*")
CHOICE = re.compile(r"(conditional|ternary)(_expression)?")
JOINS = {"&&": "and", "and": "and", "||": "or", "or": "or"}
MAX_JOINS, MAX_CHOICES = 4, 3  # what one condition may join if it mixes `and` and `or`, and how many choices may stand in one expression
MIN_REPEATED = 2  # `and` and `or` in a condition from which it should be written only once
MIN_CASES = 5  # comparisons of one value in a chain of `else if`
CASE = re.compile(r"([$\w.\[\]>-]+?)\s*(?:===?|eq|-eq|=)\s*(?:[\"'][^\"']*[\"']|[\d.]+|[\w.:]*[A-Z]\w*)")
SAME = re.compile(r"===?|[<>]=?|&&|\|\||and|or|[-/]|eq|-eq|is")
SIGN = re.compile(rf"{SAME.pattern}|=|\w*operator\w*")  # their types: most grammars name them by what they say
VALUES = re.compile("(?!.*(type|pattern|generic)).*")
BOOLEAN = re.compile(r"true|false|boolean(_literal)?", re.IGNORECASE)
FIXED = re.compile(r"(\|\||or) true|(&&|and) false", re.IGNORECASE)
TABLE = re.compile(r"dictionary|object|hash|table_constructor|set_or_map_literal|array_creation_expression|map_content|initializer_expression|dictionary_literal"
                   r"|list_expression|arguments|value_arguments|argument_list|array")
MAKES_TABLE = re.compile(r"(?:\blist|\b(?:\w+M|m)apOf|\b\w*Map|\bMap\.of)(?:<[^()]*>|\[[^()]*\])?\s*")  # in R, Kotlin, Scala and Java
HANDLER = re.compile(r"(catch|except|rescue)(_clause|_block)?")
BINDS = re.compile(r":=|\blet\b|\bcase\b")  # a condition that also names a value
TRUTH = re.compile(r"(?:return\b)?[\s({]*(true|false)[\s)};]*", re.IGNORECASE)
DECLARES = re.compile(r"(variable|init)_declarator|let_declaration|property_declaration|va[lr]_definition|initialized_variable_definition|short_var_declaration"
                      r"|assignment_statement|assignment_expression|variable_assignment")
DECLARED = re.compile(r"variable_declaration|declaration_command")  # what stands around, or on the left of, an assignment that also declares
ELSEWHERE = re.compile(r"\b(override|implicit|given|using|static|export|global|our|extern|lazy)\b")  # used outside of what can be seen
BESIDE = re.compile(r"binding|modifier|specifier|builtin|type|annotation")  # `let`, `mut`, `final` or a type before the name
NAME = re.compile(r"[$]?([^\W\d_]\w*)")
BLOCK = re.compile(r"program|module|source_file|chunk|body_statement|then"
                   r"|(?!heredoc|function_expression|enum|interface|type|object|match|switch|class)\w*(block|statement_list|statements|body|compound_statement|braced_expression)")
CROWDED = 4  # statements of one block on one line
COMMON_LETTERS = set("eijknxyz")  # one-letter names that everybody knows
MAX_LETTERS, SHORT_FUNCTION = 4, 8  # other one-letter names in a function, and the lines from which they are hard to follow


def parts(node):
    return [child for child in node.named_children if "comment" not in child.type]


def branches(node):
    """Yield (condition, its text, the code of the branch) of an `if` and what follows it. The last `else` has no condition."""
    if node.type == "call":  # Elixir
        condition = node.named_children[1]
        inside = parts(node.named_children[-1])
        yield condition, text_of(condition), " ".join(text_of(item) for item in inside if item.type != "else_block")
        yield from ((None, "", " ".join(map(text_of, parts(item)))) for item in inside if item.type == "else_block")
        return
    waiting = [node]  # not a function that calls itself, because a chain can be longer than Python allows
    while waiting:
        node = waiting.pop()
        inner = parts(node) if ELSE.fullmatch(node.type) or node.type == "control_structure_body" else [node]
        if not ELSE_IF.fullmatch(node.type):
            if len(inner) != 1 or not IF.fullmatch(inner[0].type):
                yield None, "", " ".join(map(text_of, inner))
                continue
            node = inner[0]
        first, rest = divided(node)
        yield from first
        waiting += reversed(rest)


def divided(node):
    """The first branch of an `if`, with an empty `else` if it has one, and the nodes of the other branches."""
    opening = next((child.start_byte for child in node.children if child.type == "{"), node.end_byte)  # Swift calls more than the condition so
    conditions = [item for item in node.children_by_field_name("condition") if item.is_named and item.start_byte < opening]
    if not conditions:  # everything up to a bracket that belongs to the `if` itself, or else the first part
        closing = next((child.start_byte for child in node.children if child.type == ")"), 0)
        conditions = [item for item in parts(node) if item.end_byte <= closing] or parts(node)[:1]
    if not conditions:
        return [], []
    opened = next((position for position, child in enumerate(node.children) if child.type == "else" and not child.named_children), None)
    start = node.children[0].end_byte - node.start_byte
    end = max(child.end_byte for child in [conditions[-1], *node.children] if child.end_byte <= opening) if opening < node.end_byte else conditions[-1].end_byte
    code, rest, after = [], [], False
    for child in node.children:
        after = after or child.type == "else"
        if child.is_named and child.start_byte >= end and (child.named_children or child.type != "else") and "comment" not in child.type:
            (rest if after or ELSE.fullmatch(child.type) else code).append(child)
    found = [(conditions[0].parent, decoded(node.text[start:end - node.start_byte]), " ".join(map(text_of, code)))]
    if opened is not None and not rest:
        found.append((None, "", ""))
    return found, rest


def continues(node):
    """Whether an `if` belongs to the `else` of another one."""
    before, parent = node.prev_sibling, node.parent
    return before is not None and before.type == "else" or ELSE.fullmatch(parent.type) is not None or (
        parent.type == "control_structure_body" and parent.named_child_count == 1 and parent.prev_sibling is not None and parent.prev_sibling.type == "else")


def bare(text):
    return " ".join(text.split()).strip("{}();: ")


def joins(node, end):
    """How often the condition in the head of this node says `and` and `or`."""
    found, stack = Counter(), [node]
    while stack:
        item = stack.pop()
        if item.start_byte < end and not INNER.fullmatch(item.type) and "string" not in item.type:
            found[JOINS.get(item.type, "")] += 1
            stack += item.children
    return found


def choices(node):
    """How many choices such as `a ? b : c` stand inside each other."""
    deepest, stack = 0, [(node, 0)]
    while stack:
        node, depth = stack.pop()
        chosen = CHOICE.fullmatch(node.type) is not None
        if chosen or node.type == "parenthesized_expression":
            deepest = max(deepest, depth + chosen)
            stack += ((child, depth + chosen) for child in node.named_children)
    return deepest


def asked(node, found):
    """The first condition of an `if` with these branches, and how often it says `and` and `or`."""
    text = found[0][1] if found else ""
    return text, joins(node, node.start_byte + node.text.find(text.encode()) + len(text.encode()) if text else 0)


def decides(node, found, identity):
    """What is wrong with an `if` and its other branches."""
    line, explained = line_of(node), "comment" in str(node)
    conditions = [bare(text) for condition, text, _ in found if condition]
    codes = [bare(code) for _, _, code in found]
    truths = [match and match[1].lower() for match in map(TRUTH.fullmatch, codes)]
    binds = any(map(BINDS.search, conditions))
    cases = [CASE.fullmatch(text.strip("[] ")) for text in conditions]
    if len(cases) >= MIN_CASES and all(cases) and len({case[1] for case in cases}) == 1:
        yield "long-choice", line, f"{cases[0][1]} is compared with {len(cases)} values in a row", identity
    if not explained and (always := next((text for text in conditions if re.fullmatch("true|false|[01]", text, re.IGNORECASE)), None)):
        yield "fixed-condition", line, f"This condition is always {always}", identity
    if not explained and not binds and not node.has_error and any(code.strip("{};: \t\r\n") in ("", "pass") for _, _, code in found):
        yield "empty-branch", line, "A branch of this decision does nothing", identity
    again = next((text for text, count in Counter(conditions).items() if count > 1), None)
    if again:
        yield "repeated-branch", line, f"This checks {again[:80]} twice, so the second branch can never run", identity
    elif len(found) > 1 and found[-1][0] is None and codes[0] and len(set(codes)) == 1 and not binds and not explained:
        yield "repeated-branch", line, "Every branch does the same", identity
    elif not binds and not explained:
        after, before = node.next_named_sibling, node.prev_named_sibling
        if len(found) == 1 and after and "return" in codes[0] and not (before and IF.fullmatch(before.type)):  # not one of several guards
            truths += [match and match[1].lower() for match in [TRUTH.fullmatch(bare(text_of(after)))]]
        if len(truths) == 2 and set(truths) == {"true", "false"}:
            yield "roundabout-condition", line, "This turns a condition into true and false by hand", identity


def operands(node):
    """What is wrong with a comparison or combination of two values, such as `a == a` or `a or true`."""
    left, sign, right = node.children
    if sign.end_byte - sign.start_byte > 3:
        return
    one, sign, other = map(one_line, node.children)
    compares = SAME.fullmatch(sign) or sign == "=" and node.parent.type == "test_command"
    if compares and one == other and "(" not in one and re.match(r"(\"?[$@])?[A-Za-z]", one):  # calls can return something else each time
        yield "self-comparison", line_of(node), f"Both sides are the same: {one[:60]} {sign} {other[:60]}", f"{one} {sign}"
    elif BOOLEAN.fullmatch(right.type) and FIXED.fullmatch(f"{sign} {other}"):
        yield "fixed-condition", line_of(node), f"This is always {other.lower()}", f"{one} {sign}"


def is_table(node):
    """Perl lists are tables in a hash, arguments are one in calls like `list(...)`, and arrays only in Bash."""
    if node.type == "list_expression":
        return node.parent.type == "anonymous_hash_expression" or "%" in text_of(node.parent).split("=")[0]
    if node.type == "array":
        return node.parent.type == "variable_assignment"
    if "argument" not in node.type:
        return True
    called = node.parent.parent if node.parent.type == "call_suffix" else node.parent
    before = decoded(called.text[:node.start_byte - called.start_byte][-60:])
    return bool(re.search(f"(?:{MAKES_TABLE.pattern})$", before))


def pair_key(node, item, position):
    """The key of `"a" to 1`, `"a" -> 1`, `{ "a", 1 }`, `[a]=1` or of every other argument, or None."""
    pair = item.named_children[0] if item.type == "value_argument" and item.named_child_count == 1 else item
    parts = pair.named_children
    if pair.type == "infix_expression" and text_of(parts[1]) in ("to", "->") or pair.type == node.type == "initializer_expression" and len(parts) == 2:
        return text_of(parts[0])
    if node.type == "array":
        return (match := re.match(r"\[([^\]]+)\]=", text_of(item))) and match[1]
    return text_of(item) if node.type == "argument_list" and position % 2 == 0 and node.named_child_count % 2 == 0 else None


def repeated_keys(node):
    """(line, key) of every key that a table sets again."""
    if not is_table(node):
        return
    known = set()
    items = node.named_children
    if len(items) == 1 and items[0].type == "keywords":  # Elixir
        items = items[0].named_children
    for position, item in enumerate(items):
        sign = next((child for child in item.children if child.type in (":", "=>", "=")), None)
        if key := pair_key(node, item, position):
            pass
        elif item.next_sibling is not None and item.next_sibling.type in (":", "=>"):  # keys and values follow each other
            key = text_of(item)
        elif sign is None and item.type == "pair" and item.named_child_count == 2:
            key = text_of(item.named_children[0])
        elif sign is None or not re.fullmatch("pair|field|array_element_initializer|assignment_expression|binary_operator|argument", item.type):
            continue
        else:
            key = decoded(item.text[:sign.start_byte - item.start_byte])
        key = re.sub(r"^\[([\"'].*[\"'])\]$", r"\1", key.strip()).strip(": ")
        key = re.sub(r"^([\"'`])(.*)\1$", r"\2", key, flags=re.DOTALL)
        if key in known:
            yield line_of(item), key
        if not re.search(r"[(\[{#]", key):  # these can stand for another key each time
            known.add(key)


def variable(node, language):
    """The name that this node gives to a value, if nothing but the code around it can use that."""
    sign = next((child for child in node.children if child.type in ("=", ":=", "<-")), None)
    parent = node.parent
    if sign is None or re.search("argument|parameter|class|field|object|enum|attribute|template_body", parent.type):
        return None
    left = [child for child in node.named_children if child.end_byte <= sign.start_byte and not BESIDE.search(child.type)]
    if not left or node.type == "assignment_expression" and parent.type != "expression_statement":
        return None  # the second is a value that is used where it stands
    # In some languages every assignment declares a variable. In others it can set one from elsewhere, unless it says so.
    plain = "assignment" in node.type and not any(DECLARED.fullmatch(item.type) for item in (parent, left[0]))
    if plain and not language.fill("<assigns>").fullmatch(node.type):
        return None
    target = left[0]
    while target.named_child_count and not NAME.fullmatch(text_of(target)):
        inner = [child for child in target.named_children if not BESIDE.search(child.type)]
        if len(inner) != 1 or re.search("subscript|index|member|field|attribute|call|tuple|array|object|list_pattern", target.type):
            return None
        target = inner[0]
    name = NAME.fullmatch(text_of(target))
    return name and name[1]


def crowded_lines(facts, known):
    """Numbers of the lines, except known ones, that hold several statements of one block."""
    wanted = {number for number, line in enumerate(facts.lines, 1) if line.count(";") >= CROWDED - 1 and len(line) <= LONGEST_CODE and line.strip() not in known}
    found = set()
    for node in facts.named(BLOCK) if wanted else ():
        if node.named_child_count >= CROWDED:
            found.update(line for line, count in Counter(line_of(item) for item in parts(node) if item.text != b";" and "case" not in item.type).items() if count >= CROWDED)
    return sorted(found & wanted)  # some grammars list the parts of one statement in the same way


def passes_on(node, language):
    """Whether this handler, the only one of its `try`, does nothing but throw what it caught."""
    if sum(item.type == node.type for item in node.parent.children) > 1 or "comment" in str(node):
        return False
    body = node.named_children[-1] if node.named_children else node
    thrown = re.fullmatch(r"(?:case\b([^=]*)=>\s*)?(?:throw|raise|rethrow)(?: +([$]?\w+))?;?", text_of(body).strip("{} \t\r\n"))
    head = decoded(node.text[:body.start_byte - node.start_byte])
    return bool(thrown) and (not thrown[2] or language.fill("<caught>").fullmatch(thrown[2]) is not None or thrown[2] in re.findall(r"[$]?\w+", f"{head} {thrown[1]}"))


def ifs(facts):
    return [*facts.named(IF), *(node for node in facts.nodes["call"] if node.text.startswith(b"if ") and node.children[-1].type == "do_block")]  # the second in Elixir


def decision_rules(facts):
    """What is wrong with conditions, and which ones are written several times."""
    repeated = {}
    for node in ifs(facts):
        later = continues(node)
        found = list(islice(branches(node), 1 if later else None))
        if not later:
            yield from decides(node, found, one_line(node))
        text, count = asked(node, found)
        if count["and"] + count["or"] >= MIN_REPEATED:
            repeated.setdefault(bare(text), []).append(line_of(node))
        if count["and"] + count["or"] > MAX_JOINS and min(count["and"], count["or"]) > 1:
            yield "tangled-condition", line_of(node), f"One condition joins {count['and'] + count['or'] + 1} parts with both and and or", bare(text)
    for node in facts.named(CHOICE):
        if not CHOICE.fullmatch(node.parent.type) and node.parent.type != "parenthesized_expression" and (count := choices(node)) > MAX_CHOICES:
            yield "tangled-condition", line_of(node), f"One expression makes {count} choices inside each other", one_line(node)
        items = parts(node)
        values = items[::2] if any(child.type == "if" for child in node.children) else items[1:]
        if {text_of(item).lower() for item in values} == {"true", "false"}:
            yield "roundabout-condition", line_of(node), "This turns a condition into true and false by hand", one_line(node)
    for text, lines in repeated.items():
        if len(lines) > 1:
            yield "repeated-condition", sorted(lines)[1], f"{len(lines)} decisions in this file ask the same: {text[:80]}", text


def name_rules(facts):
    """Variables that nothing uses, and functions whose names say nothing."""
    words = Counter(re.findall(r"\w+", "\n".join(facts.lines)))
    letters = {(function.start, function.end): {name for name in function.parameters if len(name) == 1} for function in facts.functions}
    for node in facts.named(facts.language.fill(f"<assigns>|{DECLARES.pattern}")):
        name = variable(node, facts.language)
        around = name and [span for span in letters if span[0] <= node.start_byte < span[1]]
        if around and len(name) == 1:
            letters[max(around)].add(name)
        elif around and words[name] == 1 and not ELSEWHERE.search(facts.lines[line_of(node) - 1]):
            yield "unused-variable", line_of(node), f"{name} is set but never used", name
    for function in facts.functions:
        cryptic = {name for name in letters[function.start, function.end] if name.lower() not in COMMON_LETTERS}
        if len(cryptic) > MAX_LETTERS and function.code_lines >= SHORT_FUNCTION:
            yield "cryptic-names", function.line, f"{function.name} uses {len(cryptic)} names of one letter: {', '.join(sorted(cryptic))}", function.name


def value_rules(facts):
    """Vague errors, handlers without a purpose, comparisons that say nothing and keys that are set twice."""
    vague = facts.language.fill(r"(?:raise|throw)[\s(]+(?:new\s+)?(<vague>)\s*(?:[(;,]|$)", re.MULTILINE)
    nodes = facts.nodes
    for node in (*nodes["raise"], *nodes["throw"], *(node for node in nodes["identifier"] if node.text == b"raise")):
        text = decoded(facts.source[node.start_byte:node.start_byte + 300])
        if (match := vague.match(text)) and not re.search("implement", text.split("\n")[0], re.IGNORECASE):
            yield "vague-error", line_of(node), f"Callers cannot tell this {match[1]} from any other error", bare(text.split("\n")[0])
    for node in facts.named(HANDLER):
        if passes_on(node, facts.language):
            yield "pointless-handler", line_of(node), "This handler only throws the error again", one_line(node)
    for node in (sign.parent for kind, signs in nodes.items() if SIGN.fullmatch(kind) for sign in signs):
        if node.child_count == 3 and VALUES.fullmatch(node.type):
            yield from operands(node)
    for node in facts.named(TABLE):
        for line, key in repeated_keys(node) if node.child_count != 3 else ():
            yield "repeated-key", line, f"{key} is set twice here", key
