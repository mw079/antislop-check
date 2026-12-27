"""Rules about what stands in lines and comments: traces of a chat, decoration, wrong documentation and secrets."""

import re
from functools import lru_cache

from .facts import LONGEST_CODE, line_of

EMOJI = "[\U0001F300-\U0001FAFF\u2705\u274C\u2728\u26A1\u2B50\u26A0\u2757\u2753]"
DECORATED = re.compile(rf"^\W*{EMOJI}", re.MULTILINE)
PRINTED = rf"<print>\W{{0,3}}[a-z]?[\"'`](?:\\n|\W)*{EMOJI}"
CODE = r"(code|file|function|class|component|methods?|functions?|imports|logic|implementation)"
CHAT = re.compile(  # code that was left out, and sentences to the person who asked for the change
    rf"^\W*(\.\.\.|…)\W*(existing|rest|remaining|other|same|previous|unchanged)\b|\b(rest|remainder) of (the |your )?(\w+ )?{CODE} (here|unchanged|stays|remains|goes|is the same|as before)\b"
    rf"|\b(existing|previous|other|remaining) (\w+ )?{CODE} (here$|unchanged|stays|remains|goes here|omitted|as before)|\bas an ai (language )?(model|assistant)\b|^(certainly|sure|absolutely)[!,] "
    r"|\bhere('s| is) (the|your|an?) (updated|fixed|corrected|complete|modified|improved|revised|full) (\w+ )?(code|version|file|function|implementation)\b"
    r"|\b(as you (requested|asked)|per your request|let me know if you)\b|^as requested\b|^i('ve| have) (added|updated|changed|fixed|removed|made|modified|implemented|refactored|created|moved)\b"
    r"|\b(add|put|insert|write) your (\w+ )?(code|logic|implementation) here\b|\bother (methods|functions|parts|code) (remains?|stays?|is|are) (unchanged|the same)\b", re.IGNORECASE)
STEP = re.compile(r"\W*(?:step )?(\d+)[.):] +[A-Za-z]", re.IGNORECASE)
MIN_STEPS = 3
# Not in R, where one text often documents several functions and every line of it starts with a quote.
PARAMETER = re.compile(r"^[^\w\n']*[@\\:]param(?:\[[\w,]+\])?\s+(?:\{.*?\}+\s*)?+([^\w\n{<-]*\w[^\n]*)", re.MULTILINE)
TAGGED = re.compile(r"<param name=\"(\w+)\"|^- Parameter (\w+):", re.MULTILINE)  # in C# and Swift
SECTION = re.compile(r"[\s/*]*(?:- )?(?:Args|Arguments|Parameters)(:?)\s*")  # in Python and Swift, with an input on each line below it
ENTRY = re.compile(r"[\s/*]*(?:- )?(\w+) *(?:\([^()]*(?:\([^()]*\))?[^()]*\))? *(:|$)")
ANY_INPUT = re.compile(r"\.\.\.|\*\*|\{|arguments")  # the function takes more than its names say

KNOWN_SECRET = re.compile(r"\b(AKIA[0-9A-Z]{16}|gh[pousr]_[A-Za-z0-9]{36}|github_pat_\w{40,}|xox[abprs]-[\w-]{20,}|sk-[\w-]{32,}|sk_live_\w{20,}|AIza[\w-]{35}|glpat-[\w-]{20})(?![\w-])"
                          r"|-----BEGIN [A-Z ]*PRIVATE KEY-----|\bBearer (?=[\w.-]*\d)[\w.-]{20,}"
                          r"|://[^\s/:@\"'<>{}$%]+:(?=[^\s/@]*\d)[^\s/@\"'<>{}$%*]{8,}@(?!localhost|127\.|[\w.-]*example|host)")
NAMED_SECRET = re.compile(r"(?:password|passwd|secret|api_?key|(?:auth|access)_?token|private_?key)"
                          r"[\"']?\s*(?::\s*\w+\s*)?(?::=|=>|=|:|<-)\s*([\"'])(?=[^\"']*\d)(?=[^\"']*[A-Za-z])(?!.*(?:example|changeme|your|test|dummy|xxx))"
                          r"[^\"'\s{}$<>%]{12,}\1", re.IGNORECASE)
UNPROTECTED = re.compile(
    r"\bverify\s*=\s*False\b|rejectUnauthorized[\"']?\s*:\s*false|InsecureSkipVerify\s*[:=]\s*true|NODE_TLS_REJECT_UNAUTHORIZED\W+0"
    r"|CURLOPT_SSL_VERIFY(PEER|HOST)\W+(false|0L?)\b|_create_unverified_context\b(?!\\)"
    r"|\b(CERT|(SSL_)?VERIFY)_NONE\b(?!\\)|danger_accept_invalid_(certs|hostnames)\(true|\bchmod\w*\W(?:.{0,40}[^\w&] *)?(?<!& )(0?o?777|a\+rwx)\b"
    r"|\bcurl\b.*\s(-[a-zA-Z]*k|--insecure)\b|--no-check-certificate(?![|(])|StrictHostKeyChecking[= ]no"
    r"|(badCertificateCallback|ServerCertificate(Custom)?ValidationCallback)\s*\+?=.*(true|DangerousAcceptAny)|\bcsrf\w*\W+(false|disable\(\)|.*(\bit\.|::)disable\b)"
    r"|\bcheck_hostname\s*=\s*False|\bverify_(ssl|peer|peer_name|hostname|signature|certs?)[\"']?\s*(=>|[:=])\s*(false|0)\b|[\"']verify[\"']\s*=>\s*false|\bssl\W.*\bverify: *false"
    r"|\bssl_?verify(peer|host)?\s*(=|\s)\s*(false|0)\b|NO_VERIFY=(true|1)\b|HostnameVerifier\b.*\btrue\b"
    r"|\bNoopHostnameVerifier\b|InsecureIgnoreHostKey\(|skip_before_action\s+:verify_authenticity_token"
    r"|contentSecurityPolicy: *false|\bverify *= *[\"']none\b|\bUnsafeLoader\b|\byaml\.unsafe_load\(|\burllib3\.disable_warnings\(", re.IGNORECASE)
# One of these is in every line that the patterns above fit. Looking for them first saves most of the time a line takes.
SECRET_WORDS = ("passw", "secret", "key", "token")
UNPROTECTED_WORDS = ("verif", "unauthorized", "_none", "invalid_", "chmod", "curl", "certificate", "hostkey", "csrf", "hostname", "securitypolicy", "unsafe", "disable_warnings")
HOME = re.compile(r"(?<!placeholder=)[\"'`](file://)?(/Users/(?!Shared)|/home/|[A-Z]:\\{1,2}Users\\{1,2}(?!Public))"
                  r"(?!(user(name)?|runner|ubuntu|vscode|node|app|me|you|name|foo|test|example)\b)\w[\w.-]*[/\\]")


def described(text):
    """(place, name and what follows it) of every input that a documentation describes."""
    for pattern in (PARAMETER, TAGGED):
        yield from ((match.start(), match[1] or match[2]) for match in pattern.finditer(text))
    lines = text.split("\n")
    places = [sum(len(line) + 1 for line in lines[:number]) for number in range(len(lines))]
    depths = [len(line) - len(line.lstrip(" \t/*")) for line in lines]
    underlined = [bool(re.fullmatch(r"\s*-{3,}\s*", line)) for line in [*lines[1:], ""]]
    for number, line in enumerate(lines):
        section = SECTION.fullmatch(line)
        if not section or not (section[1] or underlined[number]):
            continue
        depth, flat = None, line.startswith("- ")  # a comment of several lines keeps no indentation
        for below in range(number + 1 + underlined[number], len(lines)):
            if not lines[below].strip(" \t/*"):
                continue
            if depths[below] < depths[number] + (not underlined[number] and not flat) or underlined[below] or flat and re.match("- [A-Z]", lines[below]):
                break
            depth = depth or depths[below]
            entry = ENTRY.match(lines[below])
            if entry and depths[below] == depth and lines[below].startswith("- " * flat) and (entry[2] or underlined[number]):
                yield places[below] + entry.start(1), entry[1]


def documented_inputs(facts):
    """(line, name) of every input that the documentation of a function describes, although the function has no such input."""
    ends = {comment.last + 1: comment for comment in facts.comments}
    for function in facts.functions:
        header = function.header
        inside = function.statements[0] if function.statements and function.statements[0][0] in "\"'" else ""
        above = ends.get(function.line)
        if "(" not in header or ANY_INPUT.search(header):
            continue
        for line, text in ((above and above.line, above and above.text), (function.line + header.count("\n"), inside)):
            for place, words in described(text or ""):
                # The type can stand before the name. In PHP the name starts with a dollar sign.
                names = re.findall(r"\$(\w+)" if "$" in header else r"\w+", re.sub(r"<[^>]*>|\([^)]*\)", "", words))[:1 if "$" in header else 2]
                if names and not any(re.search(rf"\b{name}\b", header) for name in names):
                    yield line + text.count("\n", 0, place), names[0], function.name


def numbered_steps(facts):
    """Functions whose comments count the steps inside them: (function, how many)."""
    steps = {}
    for comment in facts.comments:
        around = [function for function in facts.functions if function.line < comment.line <= function.last]
        if around and (match := STEP.match(comment.text)):
            function = min(around, key=lambda function: function.end - function.start)
            steps.setdefault(function.start, (function, set()))[1].add(int(match[1]))
    for function, numbers in steps.values():
        if numbers.issuperset(range(1, MIN_STEPS + 1)):
            yield function, len(numbers)


# Asking whether a test is running, by a well-known variable, module or function, or by a flag of the project's own.
TEST_SWITCH = re.compile(
    r"\w*_ENV\b[\"'\])]*\s*[!=]==?\s*[\"']test(ing)?[\"']|[\"']test(ing)?[\"']\s*[!=]==?\s*[\w.]*_ENV\b|\bPYTEST_CURRENT_TEST\b|[\"']pytest[\"'] (not )?in sys\.modules"
    r"|(getenv|environ\.get)\([\"'](IS_|UNIT_)?TEST(S|ING)?(_MODE)?[\"']|\benv\.(JEST_WORKER_ID|VITEST|(IS_)?TEST(ING)?(_MODE)?)\b(?!\s*=[^=])"
    r"|\brunningUnitTests\(\)|\btesting\.Testing\(\)|\bMix\.env(\(\))? *[!=]= *:test\b|\bXCTestConfigurationFilePath\b|\bFLUTTER_TEST\b|\bcfg!\(test\)"
    r"|\b(if|unless|elif)\b[ (!]*(not )?[$@]?(\w+(\.|->))*_?(is|in)_?(unit)?_?test(ing|s)?(_?mode|_?env(ironment)?)?(\(\))?\s*(\)|:|\{|then|&&|\|\||and\b|or\b|$)", re.IGNORECASE)


@lru_cache(maxsize=100_000)
def line_rules(language, line):
    """(rule, message, whether it also counts in a comment) for one line. Most lines are the same before and after a change."""
    found, lower = [], line.lower()
    if language.fill(PRINTED).search(line):
        found.append(("decorative-emoji", "An emoji decorates this message", True))
    if KNOWN_SECRET.search(line) or any(word in lower for word in SECRET_WORDS) and NAMED_SECRET.search(line) and not line.strip().startswith(("iex>", ">>>")):
        found.append(("hardcoded-secret", "This looks like a real secret", True))
    if ("test" in lower or "jest" in lower) and TEST_SWITCH.search(line):
        found.append(("test-switch", "This behaves differently while it is tested", False))
    if any(word in lower for word in UNPROTECTED_WORDS) and (match := UNPROTECTED.search(line)):
        found.append(("disabled-protection", f"This switches off a protection: {match[0]}", False))
    if match := HOME.search(line):
        found.append(("personal-path", f"This path exists on one computer only: {match[0][1:]}", False))
    return found


def text_rules(facts):
    """Rules about comments, documentation and the text of each line."""
    for comment in facts.comments:
        if match := CHAT.search(comment.text.replace("\n", " ")):
            yield "chat-leftover", comment.line, f"This comes from a chat, not from the code: {match[0].strip()}", comment.text
        elif DECORATED.search(comment.text):
            yield "decorative-emoji", comment.line, "An emoji decorates this comment", comment.text
    for line, name, function in documented_inputs(facts):
        yield "wrong-docs", line, f"{function} has no input {name}", f"{function} {name}"
    for function, count in numbered_steps(facts):
        yield "numbered-steps", function.line, f"Comments count {count} steps inside {function.name}", function.name
    commented = facts.commented.union(*(range(line_of(node), line_of(node) + node.text.count(b"\n") + 1) for node in facts.root.children if node.type == "pod"))
    for number, line in enumerate(facts.lines, 1):
        for rule, message, anywhere in line_rules(facts.language, line) if len(line) <= LONGEST_CODE else ():
            if anywhere or number not in commented:
                yield rule, number, message, line.strip()
