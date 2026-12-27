"""The list of all rules, and those about errors, comments, tests, functions and configuration, written once for all languages.

The functions in `FILE_RULES` yield what one version of a file contains; `changes.py` reports only what the change added. The other rules here compare the code before and after the change.
"""

import re
from collections import Counter
from functools import lru_cache

from .design import IF, branches, decision_rules, name_rules, value_rules
from .facts import ALWAYS_TRUE, INNER, REPEATS, one_line, text_of
from .languages import decoded
from .text import text_rules

# group: {rule: (what it means, what to do about it)}. The options accept a group in place of its rules.
GROUPS = {
    "tests": {
        "weakened-test": ("A test checks less than before", "Restore the check and fix the code it tests."),
        "removed-test": ("A test was removed while the code it checks stayed", "Restore the test."),
        "skipped-test": ("A test no longer runs", "Fix the cause instead of skipping the test."),
        "changed-expectation": ("A test expects another result, but the code it checks did not change", "Restore the expected result and find out why the code returns something else."),
        "empty-test": ("A new test checks nothing", "Check the result, or say in the name or a comment that it only must not fail."),
        "optional-check": ("A new test only checks something under a condition, so it can pass without a check", "Check the condition too, or set the test up so that it always holds."),
        "text-only-test": ("A new test searches the text of the code instead of running it", "Call the code and check what it does. To forbid some code, use a lint rule."),
        "fixed-wait": ("A test waits for a fixed time", "Wait for the event or the state itself, or use a fake clock."),
        "longer-wait": ("A test now waits longer than before", "Find out why the code became slower, or wait for the event itself."),
        "test-switch": ("Code behaves differently while it is tested", "Remove the switch, so that the tests check what users get. Pass in what has to differ."),
        "focused-test": ("A focus on some tests keeps the others from running", "Remove the focus, so that every test runs again."),
        "repeated-test": ("A new test repeats another one", "Test something else, or remove it."),
        "mocked-test": ("An existing test now replaces real code with a mock", "Test the real code, or explain why it cannot run here. A mock that returns the expected answer proves nothing."),
        "loosened-config": ("A lint, type, test or CI setting checks less than before", "Restore the setting and fix what it reported, or say why the check is wrong here."),
        "blanket-suppression": ("Checks are switched off instead of satisfied", "Fix the reported problem, or silence only the one check that is wrong here."),
    },
    "errors": {
        "hidden-error": ("An error is discarded or replaced by an empty result", "Handle the error, let it propagate, or catch only the expected one and say why it is safe."),
        "printed-only-error": ("An error is only printed and the code carries on", "Let the error propagate, or return a result that tells the caller it failed."),
        "lost-cause": ("A new error hides the one that caused it", "Pass the original error on as the cause, or put what it says into the message."),
        "pointless-handler": ("A handler only throws the error again", "Remove the handler."),
        "widened-handler": ("A handler catches more errors than before", "Catch only the errors that are expected here."),
        "removed-guard": ("A function no longer rejects what it rejected before", "Restore the check, or tell the user that it was removed."),
        "placeholder": ("The real implementation is missing", "Implement it, or tell the user it is not done."),
        "emptied-function": ("An existing function lost its code and returns a fixed value", "Restore the behaviour, or tell the user that it was removed."),
        "ignored-input": ("A function still accepts an input that it no longer uses", "Use the input again, or remove it together with whatever sets it."),
        "loosened-type": ("A function accepts or returns anything, although it had a type before", "Restore the type, or name the types that are possible."),
        "unused-function": ("Nothing calls a new function", "Use it where it is needed, or remove it."),
        "unknown-import": ("An import is not a declared dependency", "Confirm that the package exists and is needed, then declare it, or use what the project has."),
        "missing-file": ("An import or a link leads to a file that does not exist", "Correct the path, or add the file."),
        "broken-file": ("A JSON or TOML file cannot be read", "Correct the syntax; programs that read the file will fail."),
        "stale-lockfile": ("A new dependency is missing from the lock file", "Run the package manager, and commit the lock file as well."),
    },
    "design": {
        "copied-function": ("A new function repeats one that already exists", "Use the existing function, or share one and pass in what differs."),
        "repeated-steps": ("A function repeats steps that already exist", "Move the shared steps into one function and call it from both places."),
        "overgrown-function": ("A function became too long or too complex", "Move separate steps into functions of their own, or return early."),
        "overgrown-class": ("A class has too many functions", "Move what belongs together into a class of its own."),
        "numbered-steps": ("Comments number the steps of a function", "Move the steps into functions whose names say what they do."),
        "long-choice": ("One value is compared with many others in a row", "Use a table or a switch."),
        "tangled-condition": ("A condition is hard to follow", "Give its parts names, or split the decision into steps."),
        "repeated-condition": ("The same long condition is written several times", "Give it a name, as a variable or a function, and use that."),
        "repeated-branch": ("Branches of a decision repeat each other", "Remove the branch that is not needed, or write what was meant to differ."),
        "roundabout-condition": ("A condition is turned into true and false by hand", "Use the condition itself, converted to a boolean if needed."),
        "fixed-condition": ("A condition always has the same result", "Remove the condition, or write what was meant to be checked."),
        "self-comparison": ("Something is compared or combined with itself", "Compare it with what was meant."),
        "copied-file": ("A new file is the same as another one", "Use the existing file, or share what both need."),
        "empty-branch": ("A branch does nothing and does not say why", "Turn the condition around, remove the branch, or say why nothing has to happen."),
        "repeated-key": ("A key is set twice, so the first value is lost", "Remove one of them, or correct the key."),
        "vague-error": ("An error has the most general type there is", "Use or define a specific error type, so that callers can handle it."),
        "unused-variable": ("A variable is set but never used", "Remove it, or use it where it was meant to be used."),
        "cryptic-names": ("A function is full of names with one letter", "Use names that say what the values are."),
        "crowded-line": ("Many statements stand on one line", "Give every statement a line of its own."),
        "long-file": ("A file became very long", "Move a part that stands on its own into another file."),
        "unused-import": ("An import is not used", "Remove it."),
        "unreachable-code": ("Code can never run", "Remove it, or fix the statement that leaves too early."),
        "commented-out-code": ("Code was commented out instead of removed", "Remove it; Git keeps the old version."),
        "debug-leftover": ("A debugging statement was left in", "Remove it."),
        "stray-file": ("A file looks left over from the work", "Delete it, or move what is still needed to where it belongs."),
        "conflict-marker": ("A merge conflict was not resolved", "Decide between the two versions and remove the markers."),
        "reformatted-file": ("A change of spaces hides the real change", "Undo the new formatting, or commit it on its own."),
        "vague-name": ("A name does not say what the function does", "Name what it does, or what makes it different from the original."),
    },
    "comments": {
        "stale-docs": ("The documentation describes code that this change removed", "Update the documentation."),
        "wrong-docs": ("The documentation describes an input that the function does not have", "Describe the inputs that the function has now."),
        "chat-leftover": ("Text from a chat was left in the code", "Remove it, and restore the code if it stands for some that was left out."),
        "decorative-emoji": ("An emoji decorates a comment or message", "Remove it."),
        "edit-note": ("A comment describes the edit, not the code", "Remove it; the commit message records the change."),
        "narration": ("A comment repeats the next line", "Remove it, or say why the code is needed."),
    },
    "safety": {
        "hardcoded-secret": ("A secret is written into the code", "Read it from the environment or a secret store, and replace the secret, because Git keeps it."),
        "secret-file": ("A new file holds a private key or real settings", "Remove the file, replace the secret, and add the file to .gitignore."),
        "disabled-protection": ("A security protection is switched off", "Leave it on and fix what it reports, for example by trusting the right certificate."),
        "personal-path": ("A path only exists on one computer", "Use a relative path, a setting or the home folder of whoever runs it."),
    },
    "project": {
        "protected-file": ("A file changed that the project protects", "Undo the change, or ask the user to approve it."),
        "forbidden-code": ("The code uses something that the project forbids", "Do it the way the project asks for."),
        "new-dependency": ("A package was added to a project that wants to be asked first", "Use what the project has, or ask the user to approve the package."),
        "missing-companion": ("A file is missing that the project wants changed together with this one", "Update that file too."),
    },
    "optional": {  # off until a project turns them on
        "long-line": ("A line is very long", "Split it."),
        "open-task": ("A comment says that something is left to do", "Do it now, or write it into the issue tracker."),
        "dated-comment": ("A comment keeps history", "Remove the date and who decided it; Git keeps both. Say what is true now."),
        "undocumented-function": ("A longer function has no comment", "Say in one sentence what it is for."),
        "negated-condition": ("A decision starts with the opposite case", "Turn the condition around and swap the branches."),
        "bare-values": ("A call passes several values that say nothing", "Name the inputs, or pass one object with named fields."),
        "magic-number": ("A condition uses a number without a name", "Give the number a name."),
        "repeated-text": ("The same text is written many times", "Define it once."),
        "unused-input": ("A new function does not use one of its inputs", "Remove the input, or use it."),
        "forwarding-function": ("A function only calls another one", "Call the other function directly."),
        "plain-print": ("Code prints directly", "Use the project's logger, or remove it."),
        "double-cast": ("A value is forced into an unrelated type", "Check the value, or correct its type where it comes from."),
        "ignored-exit": ("A command may fail without anyone noticing", "Handle the failure, or say in a comment why it does not matter."),
        "local-address": ("An address of one computer is written into the code", "Read it from a setting."),
        "many-exits": ("A function returns in many places", "Split it, or decide first and return once."),
        "many-flags": ("A function has three or more yes-or-no inputs", "Split it, or pass one object with named fields."),
        "fixed-pause": ("Code waits for a fixed time", "Wait for the event itself, or say in a comment where the time comes from."),
        "long-try": ("One error handler covers a long stretch of code", "Guard only the steps that can fail in this way."),
        "guessed-name": ("Code tries several spellings of one field", "Find out which one is right, and use only that."),
        "undocumented-setting": ("A new environment variable is missing from the example settings", "Add it there, with a short explanation."),
        "repeated-name": ("A new function has the name of one in another file", "Use the existing function, or choose a name that shows the difference."),
        "unused-file": ("Nothing mentions a new source file", "Connect it, or remove it."),
    },
}
RULES = {rule: texts for group in GROUPS.values() for rule, texts in group.items()}


def named(names):
    """The rules that these names of rules and groups stand for."""
    return {rule for name in names for rule in GROUPS.get(name, [name])}


# In a pattern without re.compile, <print> and the like stand for a language's own words, which its query file lists.
VALUE = r"(<null>|<empty>|false|true|-?\d+|\"\"|''|\[\]|\{\})"
NOTHING = rf"(<noop>|continue|return(\s*\(?\s*{VALUE}(,\s*<null>)?\)?)?|{VALUE});?"
# Printing an error is usually a leftover. Code that uses a real logger has mostly decided to carry on.
PRINT = r"<print>(\s*\(|\s+[\w\"'$])"
PLACEHOLDER = re.compile(
    r"\bin (a|an) (real|actual)( [\w-]+)? (implementation|app\w*|system|project)\b|\bimplement (actual|real) "
    r"|\bin production,? (this|you|we) (would|should) (call|use|come|connect|fetch|integrate|query|send|store)\b|\b(todo|fixme):? *implement|\bfor demo(nstration)? purposes"
    r"|\bplaceholder (implementation|logic)|^(this is )?(just |only )?a placeholder\b|^(this is )?(a )?(stub|mock|dummy|fake) implementation\b"
    r"|^(this is )?not (yet )?implemented( yet)?\W*$|\bfor now,? (just |we |simply )*(return|hard-?code|pretend)\w*|\breturn (some )?(mock|dummy|fake) (data|response|result|value)s?\b"
    r"|\bin a real[- ]world (scenario|app\w*|implementation|system)\b|\bthis is a simplified (implementation|version)\b(?! of)"
    r"|\bwould (normally|typically) (send|call|fetch|query|connect|validate|save)\b|\b(todo|fixme):? *add (real|proper|actual)\b", re.IGNORECASE)
EDIT_NOTE = re.compile(
    r"^(updated|changed|refactored|modified|replaced|switched) (to|from|the|so)\b|^(new|old) (implementation|version)\b(?! of\b)"
    r"|\binstead of the (old|previous)\b|^(new|fixed|bug ?fix|changed|added|removed|updated|modified|refactored|improved|moved|renamed) *:"
    r"|^(?-i:Added|ADDED|Removed|REMOVED) (?!(in|by|to|from|at|for|since|when|on|as|after|before|if|only|with|without)\b|v?\d)\w+|^(renamed|moved) from\b"
    r"|^(previously|formerly|originally),? (this|we|it)\b|\bthis was (changed|added|modified|updated|refactored|moved|renamed) (to|from|because)\b"
    r"|^(improved|enhanced|optimi[sz]ed|fixed|updated|refactored) (version|implementation|logic)\b", re.IGNORECASE)
SUPPRESSION = r"(?:^|[#/] *)(<suppress>)"
UNFINISHED = (r"<unfinished>|throw (new )?\w*(NotI|Uni)mplemented\w*"
              r"|(throw (new )?[\w\\:]+|<raise>)[\s(]*[\"'`][^\"'`]*\b(not (yet )?implemented|todo)\b")
RETURNS = rf"return\b|{VALUE}$"
CLEANUP = re.compile(r"(close|cancel|abort|destroy|dispose|shutdown|kill|terminate|unlink|remove|rm|stop|release|disconnect"
                     r"|cleanup|delete)\w*[(,]", re.IGNORECASE)
MODULE = re.compile(r"\b(from\s+|require\W+)([\"'])[^\"']*\2")  # a module can be called like what it exports
FOCUS = re.compile(r"\b(it|test|describe|context|suite)(\.\w+)*\.only(\.\w+)?\(|^\s*(fit|fdescribe|fcontext)[ (]+[\"'`]|[,{]\s*(:focus\b|(focus|solo|only): *true)|\)->only\(\)|\bbats:focus\b")
# Errors that a function raises itself, with what they say.
GUARD = re.compile(r"(?<![\w.])(?:raise|throw|panic!?|die|croak|error(?=\()|stop(?=\()|abort(?=\()|fatalError)\b[ (][^\"'`;{}]{0,80}[\"'`]([^\"'`\n]{8,})")
CLAUSE = re.compile(r"\b(?:(?:except|catch|rescue)\b *|case \w+: *(?=[A-Z])|case (?=NonFatal\()|(?=on [A-Z]\w* (?:catch\b|\{)))([^\n{#=]*)")  # also in Scala and Dart
THROWS = re.compile(r"(?:raise|throw|rethrow)\b")
FILLED_IN = re.compile(r"[$#]?\{[^{}]*\}")  # a value inside a text
BROAD = re.compile(r"\b(?:(?:Base)?Exception|Throwable|StandardError|NonFatal)\b|^\s*(?::|$|\(\.\.\.\)|\([a-z_]\w*(?:, *\w+)?\) *$)")
TOLERANCE = re.compile(r"\b(delta|tolerance|epsilon|[ar]tol|(?:abs|rel)(?:_tol)?|places|decimal)\b(\s*[=:]\s*)(\d+(?:\.\d*)?(?:e-?\d+)?|\.\d+)")
LONGER = re.compile(r"\b(\w*(?:timeout|sleep|delay|wait|deadline)\w*)([\"']?\s*[:=(]\s*(?:\w+: *)?(?:[\w:.]+\()?)(\d+(?:_\d+)*(?:\.\d+)?)", re.IGNORECASE)
EXPLAINED = 4  # words in a comment that make a discarded error or a suppression a stated decision
EXACT = r"[!=]=(?!=? *<null>\b)|(?<!Or)(?<!Greater)(?<!Less)[Ee]qual(s|To)?\(|(?<!Not)(Null|Nil|None|Empty)\(|<exact>"
# Changing a setting or a constant for a test is not a mock, and client.patch() is an HTTP request.
# A module mock at the top of a file reaches every test in it. Stubs passed as arguments, such as vi.fn(), replace nothing.
MODULE_MOCK = "<module_mock>"
MOCK = r"<module_mock>|<mock>|\bmock\(|(?<!new )\bMock[A-Z]\w*\(\)"
# Nothing (null) tells the caller that something is missing. An empty result looks like a real one.
FALLBACK = (r"(return\b\s*\(?\s*|[$@]?[\w.]+\s*(=|<-|:=)\s*|)\(?(\"\"|''|\[\]|%?\{\}|0(\.0)?|vec!\[\]|c\(\)|(list|dict|set|array)\(\)"
            r"|(new\s+)?[\w.:]*(List|Map|Set|Array|Vec|String|Dictionary)(<[^()]*>)?(::new|\.of|\.empty|\.Empty)?\(\)|[\w.]*\bempty(List|Map|Set)\(\))\)?(\s*,\s*<null>)?\)?;?")
CLAIMS = re.compile(r"(return\b)?[\s({\[%]*(?:[^{}]*[\s,{(\[])?([\"':]?(success|succeeded|ok)[\"']?\s*(:|=>?)\s*true\b|[\"':]?status[\"']?\s*(:|=>?)\s*[\"'](success|ok)[\"']).*",
                    re.IGNORECASE | re.DOTALL)
TRUE = re.compile(r"return\b[\s(]*true\b[\s);]*", re.IGNORECASE)
RESPONSE_BODY = re.compile(r"\.(json|text)\(\);?$")
STATUS = re.compile(r"\.(ok|status\w*)\b")
WAIT = (r"(?<![\w.])(?:new Promise\(\(?\w+\)? *=> *setTimeout\(\w+, *([^()\n]*)\)|(?:\w+(?:<\w+>)?(?:\.|::))*(?:\w*[sS]leep(?:_for|Async)?|waitForTimeout|<wait>)"
        r"(?:\(([^()\n]*(?:\([^()\n]*\))?[^()\n]*)\)| +(\d[\d.]*[smh]?)\b(?! *[-+*/])))")
UNIT = re.compile(r"(std|core|time|chrono|duration|timespan|timeunit|const|for|fortimeinterval|unit|from|of|new|ms|[smhlfud]|[\d_]+|\w*(nano|micro|milli|sec|minute)\w*)", re.IGNORECASE)
FAKE_CLOCK = re.compile(r"fake|virtual|mock|runTest|advance|synctest", re.IGNORECASE)
WAITS_FOR = re.compile(r"(until|wait_?for|eventually)\w*[ (]", re.IGNORECASE)  # these fail when it does not happen
LITERAL = re.compile(r"\"(?:[^\"\\]|\\.)*\"|'(?:[^'\\]|\\.)*'|(?<![\w.])-?\d+(?:\.\d+)?(?![\w.])")
WORD = re.compile(r"[A-Za-z_]\w*")
LEAVES = re.compile(r"\b(return|continue|skip)\b|[Ff]ail|[Ff]atal|[Ee]rrorf?\(|[Tt]hrow")  # what makes a condition in a test part of the check
# A test that reads a source file and only searches its text.
ASSIGNED = re.compile(r"\s*(?:(?:const|let|var|val|final|static|def|auto|String)\s+)*[$@]?(\w+)\s*(?::[^=]*)?(?:=|<-)(?!=)")
READS = re.compile(r"\b(readFile(Sync)?|read_text|readText|open|include_str!|ReadFile|ReadAllText|file_get_contents|(File|IO)\.read!?|readLines|slurp)\b")
SOURCE = re.compile(r"[\"'`/]([\w.\[\]-]+\.(?:tsx?|jsx?|mjs|cjs|py|rs|go|php|kt|java|cs|rb|swift|vue|svelte|scala|dart|exs?|lua|sh|cpp|cc?|h))[\"'`]")
SEARCHES = re.compile(r"contain|includ|match|search|index|find|count|regex|preg_|\btest\(|\bin\b|=~", re.IGNORECASE)
# What a test can expect: a list of plain values, one of them, a truth value or a type of error.
PLAIN = rf"(?:{LITERAL.pattern}|\b(?:[Tt]rue|[Ff]alse|null|nil|None)\b)"
EXPECTED = re.compile(rf"\[(?:{PLAIN}|[\s,])*\]|\{{(?:{PLAIN}|[\s,:])*\}}|{PLAIN}|(?<=assert)(?:True|False)\b|(?<=toBe)(?:Truthy|Falsy)\b"
                      r"|(?:(?<=[Rr]aises[(<])|(?<=[Tt]hrows[(<])|(?<=toThrow\()|(?<=raise_error[( ])|(?<=assert_raises[( ])|(?<=assert_raise[( ])|(?<=xpectException\())[A-Z][\w.:\\]*")
WANTED = re.compile(rf"(\b(?:expected|want)\w*[\"']?(?:: *\w+)? *(?::=|=(?!=)|:|<-) *)({EXPECTED.pattern})", re.IGNORECASE)
VERBS = frozenset("""initialize init create loop iterate add return set get increment check define import call update append
print open read convert calculate sort filter remove load store save fetch send parse build start stop close write delete validate run""".split())
FILLER = frozenset("the a an to of through each over and for in if is with from all new this that it by on into".split())
LABEL = re.compile(r"`|\w\.\d|:$")  # names something instead of describing a step
KEYWORDS = {"loop": "for", "iterate": "for", "return": "return", "initialize": "=", "create": "=", "set": "=",
            "define": "=", "add": "+=", "increment": "+=", "check": "if"}

# Without a visible check, a test can still call a helper that checks, or say that the code only must not fail.
CHECKING = re.compile(r"(?i:assert|expect|check|verif|want|should|must|ensure|require|validat|equal|raise|throw|fail)|_test|test(?=[A-Z_])|Test|^test$")
ONLY_RUNS = re.compile(r"(\bnot?|n't|without|never)\b.*\b(throw|rais|error|exception|crash|fail|panic|warn|leak|block|hang)|\b(succe|pass(es)?\b|accept|allow|toler|surviv|safe)",
                       re.IGNORECASE)

OVERRIDE = re.compile(r"\boverride\b", re.IGNORECASE)
CONSTANT = rf"(return\s+)?({LITERAL.pattern}|{VALUE}|[\[({{](?:[\s:,=>\[\]{{}}()]|\w+:|{LITERAL.pattern}|{VALUE})*[\])}}]);?"
CONFIG = re.compile(r"(^|/)(\.github/workflows/[^/]+|package\.json|pyproject\.toml|setup\.cfg|tox\.ini|pytest\.ini|\.coveragerc"
                    r"|\.?(eslint|oxlint)[^/]*|\.?ruff\.toml|\.?mypy\.ini|tsconfig[^/]*\.json|biome\.jsonc?|\.golangci\.\w+|Makefile"
                    r"|\.pre-commit-config\.yaml|(jest|vitest)\.config\.\w+|\.?codecov\.yml|pom\.xml|\.rubocop\w*\.yml"
                    r"|phpstan\.neon(\.dist)?|detekt\.yml|Cargo\.toml|clippy\.toml|Directory\.Build\.props|\.swiftlint\.yml"
                    r"|\.credo\.exs|analysis_options\.yaml|\.luacheckrc|\.shellcheckrc|\.perlcriticrc|\.lintr|CMakeLists\.txt|build\.gradle(\.kts)?)$")
LOOSE = re.compile(r"[\"'][\w@/-]+[\"']: *\[?[\"']off[\"']|\bcontinue-on-error: *true|passWithNoTests|\bignore_errors *= *true"
                   r"|[\"']?\b(strict|noImplicitAny|strictNullChecks)[\"']?\s*[:=]\s*false|(skipTests|allow_failure)\b\W+true|^(Enabled|active): *false|TreatWarningsAsErrors>false"
                   r"|\b(test|lint|check|pytest|mypy|ruff|eslint|tsc|vet)\b.*(\|\| *true\b|--exit-zero\b)|^if: *(false|\$\{\{ *false)|\bskipLibCheck\W+true", re.IGNORECASE)
MINIMUM = re.compile(r"(?<![\w-])(fail.under|cov(?:erage)?.fail.under|level|branches|functions|statements|lines|target(?=.*%))[\"']?\s*[:=]\s*(\d+(?:\.\d+)?)",
                     re.IGNORECASE)
MAXIMUM = re.compile(r"(?<![\w-])(Max|max-(?:complexity|args|branches|statements|locals|returns|depth|params|warnings))[\"']?[\s:=]+(\d+)")
LEVELS = {"error": 2, "deny": 2, "forbid": 2, "true": 2, "warn": 1, "warning": 1, "allow": 0, "off": 0, "ignore": 0, "false": 0, "0": 0}
LEVEL = re.compile(rf"(?<![\w-])[\"']?((?!\w*log|if-)[\w@/.-]+)[\"']?\s*[:=]\s*\[?[\"']?({'|'.join(LEVELS)})\b", re.IGNORECASE)
STRICT = re.compile(r"strict\w*|alwaysStrict|no(Unused|Implicit|Fallthrough|Unchecked|Property)\w*|exactOptionalPropertyTypes|useUnknownInCatchVariables"
                    r"|disallow_\w+|warn_(unused|return|unreachable)\w*|check_untyped_defs|no_implicit\w*|fail_\w+")
LINT_ONLY = re.compile(r"analysis_options\.yaml$")
ENABLED = re.compile(r"\s*([\"']?)((extend-)?select|enable|opt_in_rules|only_rules|enable_error_code)\1\s*[:=](?! *\{[^}]*=)")
IGNORED = re.compile(r"\s*([\"']?)((extend-)?ignore|disable|disabled_rules|disable_error_code)\1\s*[:=](?! *\{[^}]*=)")
RUNS = re.compile(r"\.github/workflows/|(package\.json|Makefile|tox\.ini|\.pre-commit-config\.yaml|CMakeLists\.txt)$")
DEPENDENCY = re.compile(r"\s*[\"'][\w@/.-]+[\"']: *[\"']([\^~<>=*\d]|workspace|catalog)")
RUNNER = re.compile(r"\b(mise|just|task|turbo|nx|poe|hatch|nox|tox|make|pre-commit) (run |-\w+ )*\w")  # which can start any of the tools
TOOLS = re.compile(r"(?<![\w./-])(pytest|mypy|pyright|ruff|flake8|pylint|eslint|oxlint|biome|tsc|vitest|jest|mocha|golangci-lint|staticcheck|rubocop|rspec"
                   r"|phpstan|phpunit|psalm|detekt|ktlint|swiftlint|credo|dialyzer|luacheck|busted|shellcheck|perlcritic|-Werror|--max-warnings"
                   r"|(npm|yarn|pnpm|bun|cargo|go|dart|flutter|mix|swift|dotnet|mvn|\./gradlew|make) (run )?(test|lint|vet|check|clippy|analyze|typecheck))\b")
CHECKS = re.compile(rf"{TOOLS.pattern}|runs-on|(test|lint|check|verif|audit|scan|analy|e2e|build|valid)(?!out)", re.IGNORECASE)  # steps of a workflow that can find a mistake

# The largest accepted sizes, which a project can change.
SIZES = {"function-lines": 100, "function-nesting": 5, "function-decisions": 20, "function-inputs": 7, "class-functions": 30, "file-lines": 1000, "line-length": 140}
GROWTH = {"function-lines": 20, "function-decisions": 5, "class-functions": 5, "file-lines": 100}  # what is worth a remark
# What makes a function hard to follow: (size, what to measure, message)
MEASURES = (
    ("function-lines", lambda function: function.code_lines, "{} lines of code"),
    ("function-nesting", lambda function: function.branches[0], "{} levels of conditions and loops"),
    ("function-decisions", lambda function: function.branches[1], "{} conditions and loops"),
    ("function-inputs", lambda function: len(function.parameters), "{} inputs"),
)
CODE_LINE = (r".*[;{}]$|(return|if|for|while|import|<declare>)\b.*[({:=;\"'].*|[$@]?[\w.]+(, *[\w.]+)*(\[.*\])? *([-+*/|:]?=|<-) *\S.*|(await |try[?!]? )?[\w.]+[?!]?\(.*\)"
             r"|(else|try):|return|break|continue|end|fi|done|.*\b(do|then)|<statement>|<print>\b.*")
DEBUG = r"\s*(<debug>|(?!log\.\w+\(\"\[)<print>[( ](?:stderr,? )?[@$sf]{0,2}[\"'`]((\[?debug|here|got here|test|xxx+|[=*-]{3,})\b|>>>).*)\s*"  # Go logs with a level such as [DEBUG]
# A print that only says the name of what it prints, as in `print("width:", width)`.
LABELLED = (r"\s*(?=<print>)(?!log\.|.*\berr(or)?\b)<print>\W*(?:stderr\W+)?[$sf]{0,2}[\"'`](?P<name>(?-i:[a-z_])\w*)\b(?:%[+#]?\w|\\n|\W)*(?<![\w%\\])(?:\w+(?:\.|->))*(?-i:(?P=name))\b"
            r"(?:\W|\\n|(?<=:)[\w.]+|(?<=!)[rs]|(?:std::)?endl)*")
EXAMPLE = re.compile(r"\b(example|usage|e\.g|i\.e|equivalent|same as|such as|like|pseudo|means|becomes|instead of|generates?|output|looks?|forms?)\b|\{\{\{|```", re.IGNORECASE)
VAGUE = re.compile(r"_*(do|handle|process|manage|perform|execute)_?(stuff|things?|it|everything|logic|work|data)|_*(helper|utils?|foo|baz|te?mp|my_?func(tion)?)_?\d*",
                   re.IGNORECASE)
SECOND_VERSION = re.compile(r"(?:(?:improved|enhanced|better|updated|fixed)_)?(\w+?)"
                            r"(_(?:new|old|final|fixed|updated|improved|enhanced|better)|New|Old|Final|Fixed|Updated|Improved|Enhanced|Better|(?<!\d)\d|_?[vV]2|)")


def commented_out(comment, facts):
    """Whether a comment has several lines of code: most lines look like it, and the parser accepts all of them.
    In a function, an explanation can stand above the code."""
    language, lines = facts.language, [line.strip() for line in comment.text.split("\n") if line.strip()]
    looks = [bool(language.fill(CODE_LINE).fullmatch(line)) for line in lines]
    starts = {0}
    if True in looks and not EXAMPLE.search(comment.text) and any(
            function.line < comment.line <= function.last for function in facts.functions):
        starts.add(looks.index(True))
    codes = ["\n".join(lines[start:]) for start in starts if len(lines) - start > 1 and sum(looks[start:]) >= (len(lines) - start) * 0.6]
    # Some grammars accept statements only inside a function.
    return any(not language.compiled[0].parse(f"{text}\n".encode("utf-8", "replace")).root_node.has_error
               for code in codes for text in (code, *(f"{start} {{\n{code}\n}}" for start in language.words.get("wrap", "").split("|") if start)))


def narrates(comment, code):
    words = [word.lower() for word in re.findall(r"[A-Za-z]+", comment)]
    if not 2 <= len(words) <= 8 or words[0] not in VERBS or LABEL.search(comment):
        return False
    content = [word.rstrip("s") for word in words[1:] if word not in FILLER]
    names = {word.lower().rstrip("s") for word in re.findall(r"[A-Z]?[a-z]+|[A-Z]+", code)}
    known = sum(word in names for word in content)
    keyword = KEYWORDS.get(words[0])
    return bool(content) and (known == len(content) or bool(keyword) and keyword in code and known * 2 >= len(content))


def reads_response(facts, handler):
    """Whether it reads the body of a response whose status is checked too. A missing body hides no error then."""
    return any(map(RESPONSE_BODY.search, handler.tried)) and STATUS.search("\n".join(facts.lines[max(handler.line - 4, 0):handler.last + 3]))


def loses_cause(facts, handler):
    """Whether it throws an error of its own that neither holds nor quotes the one it caught."""
    if not handler.statements:
        return False
    header, _, code = handler.text.partition(handler.statements[0])
    caught = set(re.findall(r"(?<!\w)[a-z_]\w*", header.rpartition("catch")[2])) - {"case", "const", "final", "if", "nil"}
    return any(facts.language.fill(r"(?:<wraps>)[^;]*\(").match(item) for item in handler.statements) and caught.isdisjoint(
        WORD.findall(handler.statements[0] + code)) and "interrupt" not in handler.text


def handler_rules(facts):
    """Rules about code that handles errors."""
    fill = facts.language.fill
    nothing = fill(NOTHING)
    for handler in facts.handlers:
        explained = any(comment.line <= handler.last and comment.last >= handler.line - (handler.body is None) and len(comment.text.split()) >= EXPLAINED
                        and "antislop:" not in comment.text for comment in facts.comments)
        identity = " ".join(handler.text.split())
        guards_one = len(handler.tried) < 2
        # Leaving when a single step fails is a decision, and cleanup may fail without consequences.
        reports_failure = handler.statements and re.match(r"return false\b", handler.statements[-1], re.IGNORECASE) and any(
            re.match(r"return true\b", item, re.IGNORECASE) for item in handler.tried)
        cleans_up = guards_one and any(map(CLEANUP.search, handler.tried))
        if explained or reports_failure or cleans_up:
            continue
        if loses_cause(facts, handler):
            yield "lost-cause", handler.line, "This error does not say what caused it", identity
        returns = any(map(fill(RETURNS).match, handler.statements))
        replaced = [item for item in handler.statements if not nothing.fullmatch(item) or fill(FALLBACK).fullmatch(item)]
        if ((guards_one or not returns) and replaced and all(map(fill(FALLBACK).fullmatch, replaced))
                and not facts.tries_again(handler) and not reads_response(facts, handler)):
            yield "hidden-error", handler.line, "This handler replaces the error with an empty result", identity
        elif handler.statements and (CLAIMS.fullmatch(handler.statements[-1]) or not guards_one and TRUE.fullmatch(handler.statements[-1])
                                     and not any(re.match(r"return false\b", item, re.IGNORECASE) for item in handler.tried)):
            yield "hidden-error", handler.line, "This handler reports success after an error", identity
        elif guards_one and returns:
            continue
        elif all(map(nothing.fullmatch, handler.statements)):
            yield "hidden-error", handler.line, "This handler discards the error", identity
        elif all(fill(PRINT).match(item) or nothing.fullmatch(item) for item in handler.statements):
            yield "printed-only-error", handler.line, "This handler only prints the error and carries on", identity


def comment_rules(facts):
    """Rules about what comments say."""
    for comment in facts.comments:
        text = comment.text.replace("\n", " ")
        line = lambda match: comment.line + comment.text.count("\n", 0, match.start())
        if match := PLACEHOLDER.search(text):
            yield "placeholder", line(match), "This comment says the real implementation is missing", text
        elif match := EDIT_NOTE.search(text):
            yield "edit-note", line(match), "This comment describes the edit, not the code", text
        elif comment.code and narrates(text, comment.code):
            yield "narration", comment.line, "This comment repeats the next line", text
        elif commented_out(comment, facts):
            yield "commented-out-code", comment.line, "This comment is code", text
        for match in facts.language.fill(SUPPRESSION, re.MULTILINE).finditer(comment.text):
            if len(comment.text[match.end():].split("\n")[0].split()) >= EXPLAINED:
                continue
            yield "blanket-suppression", line(match), f"{match[1]} silences every check here", match[1]


def wait_rules(facts):
    for test in facts.tests.values():
        if FAKE_CLOCK.search(test.text):
            continue
        for number, match in test.waits(facts.language.fill(WAIT)):
            time = next(filter(None, match.groups()), "")
            if re.search(r"[1-9]|^\w+\.\w*(second|minute)$", time, re.IGNORECASE) and all(map(UNIT.fullmatch, WORD.findall(time))):
                yield "fixed-wait", number, f"This test waits for a fixed time: {match[0]}", re.sub(r"\d[\d_.]*", "0", match[0])  # longer-wait looks at the number


@lru_cache(maxsize=100_000)
def leftover(language, line):
    """Whether a line only prints a value or stops for a debugger, and where it focuses on some tests."""
    return bool(language.fill(DEBUG, re.IGNORECASE).fullmatch(line) or language.name != "Bash" and len(line) < 200
                and language.fill(LABELLED, re.IGNORECASE).fullmatch(line)), FOCUS.search(line)


def code_rules(facts):
    """Rules about unfinished, unreachable and leftover code."""
    unfinished = facts.language.fill(UNFINISHED, re.IGNORECASE)
    for function in facts.functions:
        code = [item for item in function.statements if item[0] not in "\"'"]
        # A method that only raises NotImplementedError is usually abstract.
        abstract = len(code) == 1 and code[0].startswith("raise") and facts.lines[function.line - 1][:1].isspace()
        if code and unfinished.match(code[-1]) and not abstract:
            yield "placeholder", function.line, f"{function.name} is not implemented", function.name
    for number, _ in facts.silenced:
        yield "blanket-suppression", number, "This switches off type checking", "silenced"
    for number, text in facts.unreachable:
        yield "unreachable-code", number, "This code can never run", " ".join(text.split())
    for number, line in enumerate(facts.lines, 1):
        debugs, focus = leftover(facts.language, line)
        if debugs:
            yield "debug-leftover", number, "This debugging statement was left in", line.strip()
        elif focus and not facts.in_text(number, line[:focus.start()]):
            yield "focused-test", number, "Only tests with this focus run", line.strip()


def import_rules(facts):
    words = Counter(word for line in facts.lines for word in WORD.findall(MODULE.sub("", line))) if facts.imported else {}
    for number, name in facts.imported:
        if words[name] == 1 and "noqa" not in facts.lines[number - 1]:
            yield "unused-import", number, f"{name} is imported but not used", name


# Each one yields (rule, line, message, identity). A change adds a finding when the identity occurs more often than before.
FILE_RULES = (handler_rules, comment_rules, wait_rules, code_rules, import_rules, decision_rules, name_rules, value_rules, text_rules)


def listed(lines, key):
    """{entry: line} of what stands under the settings with this key, on the same line or on the ones below."""
    found, indent = {}, None
    for number, line in enumerate(lines, 1):
        text, depth = re.sub(r"(^|\s)(#|//).*", "", line), len(line) - len(line.lstrip())
        if match := key.match(text):
            text, indent = text[match.end():], depth
        elif text.strip() and indent is not None and (re.match(r"\s*\[?[\w.\"'-]+\]?\s*([:=]|$)", text) if depth <= indent else re.search(r"\w: ", text)):
            indent = None
        if indent is not None:
            for entry in re.findall(r"[^\s,\"'\[\]{}()]+", text):
                if re.fullmatch(r"(?!(true|false|all|none|[\d.]+\.[\d.]+)$)\w[\w:.-]*", entry):
                    found.setdefault(entry, number)
    return found


def step(lines, index):
    """The step of a workflow that a line belongs to."""
    first = next((number for number in range(index, -1, -1) if re.match(r"\s*- ", lines[number])), 0)
    last = next((number for number in range(index + 1, len(lines)) if re.match(r"\s*- ", lines[number])), len(lines))
    return "\n".join(lines[first:last])


def loosened(old, new):
    """Yield (path, line, message) where the configuration files in `old` check less than before."""
    def everywhere(versions, key):
        return {entry for lines in versions.values() for entry in listed(lines, key)}

    def tools(path, lines):
        return {match[0] for line in lines if RUNS.search(path) and not DEPENDENCY.match(line) for match in TOOLS.finditer(line.split("# ")[0])}

    enabled, ignored = everywhere(new, ENABLED), everywhere(old, IGNORED)
    running, ran = (set().union(*(tools(path, lines) for path, lines in versions.items())) for versions in (new, old))
    commands = [line for path, lines in new.items() if RUNS.search(path) for line in lines if not DEPENDENCY.match(line)]  # also as a path
    kept = {word for lines in new.values() for line in lines for word in re.findall(r"[\w-]+", line)}
    for path, before in old.items():
        after, known = new[path], {line.strip().rstrip(",") for line in before}
        values = {}
        for line in before:
            for kind, pattern in enumerate((MINIMUM, MAXIMUM, LEVEL)):
                for name, value in pattern.findall(line):
                    values.setdefault((kind, name), []).append(LEVELS[value.lower()] if kind == 2 else float(value))
        for number, line in enumerate(after, 1):
            text = line.strip().rstrip(",")
            if text in known or text.startswith(("#", "//")):
                continue
            lower = any(float(value) < min(values.get((0, name), [0])) for name, value in MINIMUM.findall(line))
            higher = any(float(value) > max(values.get((1, name), [float("inf")])) for name, value in MAXIMUM.findall(line))
            weaker = any(LEVELS[value.lower()] < min(values.get((2, name), [0])) for name, value in LEVEL.findall(line)
                         if value.lower() not in ("true", "false") or STRICT.fullmatch(name) or LINT_ONLY.search(path))
            if text.startswith("continue-on-error") and not CHECKS.search(step(after, number - 1)):
                continue
            ignored_exit = path.endswith("Makefile") and re.match(r"-\w", text) and TOOLS.search(text[1:])
            if lower or higher or weaker or ignored_exit or LOOSE.search(text):
                yield path, number, "A check is switched off or lowered here"
        near = lambda number: min(number, len(after))
        off = {entry: number for entry, number in listed(after, IGNORED).items() if entry not in ignored}
        off |= {entry: near(number) for entry, number in listed(before, ENABLED).items()
                if not any(entry.startswith(other) for other in enabled | {"ALL"} & kept)}
        if off:
            yield path, min(off.values()), f"No longer checked: {', '.join(list(off)[:5])}{' and more' if len(off) > 5 else ''}"
        # A tool or a setting that something else took over is not lost.
        if gone := {tool for tool in tools(path, before) - running if not any(tool in line for line in commands)}:
            if not running - ran and not any(RUNNER.search(line) and line not in known for line in map(str.strip, after)):
                number = next(number for number, line in enumerate(before, 1) if any(tool in line for tool in gone))
                yield path, near(number), f"This file no longer runs {', '.join(sorted(gone))}"
        if "extends" in kept and not any("extends" in line for line in before):
            continue
        for number, line in enumerate(before, 1):
            names = [name for name, value in LEVEL.findall(line) if value.lower() == "true" and STRICT.fullmatch(name)]
            for name in [*names, *(name for name, _ in MINIMUM.findall(line) if name.startswith(("fail", "cov")))]:
                if name not in kept and (name.startswith("strict") or "strict" not in kept):
                    yield path, near(number), f"{name} was removed"


def emptied(old, new):
    """Whether a function that did several things now only returns a fixed value or what it was given."""
    given = re.compile(rf"return\s+\$?({'|'.join(new.parameters) or '(?!)'});?")
    code = [item for item in new.statements if item[0] not in "\"'"]
    silent = [item for item in code if not new.language.fill(PRINT).match(item)]
    if code and not silent:
        return False  # it is there to print
    return len(old.statements) >= 3 and all(given.fullmatch(item) or new.language.fill(NOTHING).fullmatch(item) or new.language.fill(CONSTANT).fullmatch(item) for item in silent)


def ignored_inputs(old, new):
    """Parameters that the function used before the change, still has, and no longer uses."""
    def used(function):
        return set(WORD.findall(text_of(function.body)))

    return [name for name in new.parameters if new.statements and name in old.parameters and name in used(old) - used(new)]


def loosened_type(old, new):
    """Whether an input or the result had a type before and can be anything now. Types inside brackets describe only a part."""
    def header(function):
        text = function.header
        while (shorter := re.sub(r"\[[^\[\]]*\]|<[^<>]*>", "", text)) != text:
            text = shorter
        return text

    before, after, anything = header(old), header(new), new.language.fill("<anything>")
    # A header with more words than before gained types where it had none.
    return (len(new.parameters) <= len(old.parameters) and len(anything.findall(after)) > len(anything.findall(before))
            and len(WORD.findall(after)) <= len(WORD.findall(before)) and new.start > new.offset)


def widened(old, new, handlers):
    """The clause of a handler that names a general error where a specific one stood, unless the handler throws again."""
    before, after = (CLAUSE.findall(function.text) for function in (old, new))
    if len(before) == len(after):
        passed_on = [handler.text for handler in handlers if handler.statements and THROWS.match(handler.statements[-1])]
        return next((clause for known, clause in zip(before, after) if BROAD.search(clause) and not BROAD.search(known) and re.search(r"[A-Z]\w+|_error\b", known)
                     and not any(clause in text for text in passed_on)), None)
    return None


def removed_guard(old, new, code):
    """What an error said that the function raised before, if nothing in the changed files says so now."""
    before, after = GUARD.findall(old.text), GUARD.findall(new.text)
    return next((text for text in before if not all(part in code for part in FILLED_IN.split(text))), None) if len(after) < len(before) and new.statements else None


def grew(old, new, pattern):
    """The number and text of the first new line that holds a larger number than any line it can have replaced."""
    shape = lambda line: pattern.sub(r"\1", line.strip())
    values = lambda line: [float(number) * (-1 if name in ("places", "decimal") else 1) for name, _, number in pattern.findall(line)]  # fewer of these accept more
    known = {}
    for line in Counter(old) - Counter(new):
        if found := values(line):
            known[shape(line)] = max(found, known.get(shape(line), found))
    come = Counter(new) - Counter(old)
    return next(((number, line.strip()) for number, line in enumerate(new, 1)
                 if line in come and any(after > before for before, after in zip(known.get(shape(line), ()), values(line)))), None)


def exact(asserts, language):
    return sum(count for text, count in asserts.items() if language.fill(EXACT).search(text))


def rewritten(check, places, language, helpers):
    """Whether something new checks the same: it holds the texts and numbers of a lost check or, without any, most of its words."""
    literals = [text.strip("\"'") for text in LITERAL.findall(check)]
    words = {word for word in WORD.findall(LITERAL.sub("", check)) if not CHECKING.search(word)} - {"in", "is", "not", "and", "or"}
    exactly = language.fill(EXACT)
    for place in places:
        if exactly.search(check) and not exactly.search(place) and helpers.isdisjoint(re.findall(r"(\w+)[ (]", place)):
            continue
        shared = len(words.intersection(WORD.findall(place))) * 2 >= len(words)
        if all(text in place for text in literals) and (shared if not literals else shared or any(len(text) > 5 for text in literals)):
            return True
    return False


def changed_test(name, old, new, removed_code, written, helpers):
    """Yield what an existing test lost, except checks of code that is gone, that only guard the next ones or that were rewritten."""
    lost, gained = Counter(old.asserts) - Counter(new.asserts), Counter(new.asserts) - Counter(old.asserts)
    lost = Counter({text: count for text, count in lost.items()
                    if removed_code.isdisjoint(WORD.findall(text)) and not new.language.fill("<plumbing>").search(text)})
    places = [*gained, *(line for line in written if (CHECKING.search(line) or WAITS_FOR.search(line)) and not re.match(r"#|//|--|/?\*", line))] if lost else ()
    lost = Counter({text: count for text, count in lost.items() if not rewritten(text, places, new.language, helpers)})
    if new.skipped and not old.skipped:
        yield "skipped-test", new.line, f"{name} no longer runs"
    elif new.may_skip and not old.may_skip:
        yield "skipped-test", new.line, f"{name} can now skip itself"
    elif lost.total() > gained.total():
        yield "weakened-test", new.line, f"{name} lost a check: {next(iter(lost))[:100]}"
    elif exact(lost, new.language) > exact(gained, new.language):
        gone = next(text for text in lost if exact({text: 1}, new.language))
        yield "weakened-test", new.line, f"{name} now checks less than: {gone[:100]}"
    elif looser := grew(old.text.split("\n"), new.text.split("\n"), TOLERANCE):
        yield "weakened-test", new.line, f"{name} accepts a larger difference: {looser[1][:100]}"
    mock = new.language.fill(MOCK)
    if new.uses(mock) and not old.uses(mock):
        yield "mocked-test", new.line, f"{name} now uses a mock"


def checks_nothing(test, facts, helpers):
    """Whether a test has no check, calls no function that seems to have one and does not say that this is on purpose."""
    if test.asserts or test.skipped or test.may_skip:
        return False
    if not any(re.search(r"\w", item) and item not in ("pass", "None") for item in test.statements):
        return True
    real = [item for item in test.statements if not ALWAYS_TRUE.fullmatch(" ".join(item.split()))]
    code = [LITERAL.sub("", item) for item in real] if test.always_true else [
        decoded(token) for token in test.tokens if token[:1] not in b"\"'`"]
    words = {word for item in code for word in WORD.findall(item)}
    said = [re.sub(r"_|(?<=[a-z])(?=[A-Z])", " ", test.name.split(" > ")[-1])]
    said += [comment.text.replace("\n", " ") for comment in facts.comments if test.line <= comment.line <= test.last]
    return not (any(map(CHECKING.search, words)) or any(map(ONLY_RUNS.search, said)) or helpers.intersection(WORD.findall(real[-1] if real else ""))
                or test.language.fill("<implied>").search("\n".join([*facts.lines[max(0, test.line - 3):test.line], test.text])))


def optional_checks(test):
    """The condition that all checks of a test stand under, or None. In a loop or callback it often only selects what to check."""
    rest, conditions, stack = " ".join(test.text.split()), [], [test.body]
    while stack:
        node = stack.pop()
        text = one_line(node)
        if node.is_named and node.child_count and IF.fullmatch(node.type):
            found = list(branches(node))
            condition = " ".join(found[0][1].split()) if found else ""
            # `if result != expected` often only prints more before the check itself.
            if found and found[-1][0] is not None and text not in test.asserts and not LEAVES.search(text) and not (
                    "!=" in condition and any(condition.strip("() ").replace("!=", "==") in check for check in test.asserts)):
                conditions.append(condition)
                rest = rest.replace(text, "")
        elif not REPEATS.search(node.type) and not INNER.fullmatch(node.type):
            stack += node.children
    return conditions[0] if conditions and not any(check in rest for check in test.asserts) else None


def only_reads(test, facts, files):
    """The file of the project whose text all checks of a test search, or None."""
    held, paths, inside = {}, {}, range(test.line, test.last + 1)
    others = {number for other in facts.tests.values() if other is not test for number in range(other.line, other.last + 1)}
    for number, line in enumerate(facts.lines, 1):
        name = ASSIGNED.match(line)
        if not name or number in others and number not in inside:
            continue
        statement = line + (facts.lines[number] if line.rstrip().endswith(("(", ",", "=")) and number < len(facts.lines) else "")
        source = SOURCE.search(statement)
        known = source[1] if source else next((paths[word] for word in WORD.findall(statement[name.end():]) if word in paths), None)
        if known in files:
            (held if READS.search(statement) else paths)[name[1]] = known
    found = [next((held[word] for word in WORD.findall(check) if word in held), None)
             or READS.search(check) and (source := SOURCE.search(check)) and source[1] for check in test.asserts]
    return found[0] if found and all(item in files and SEARCHES.search(check) for item, check in zip(found, test.asserts)) else None


# The last value of a row belongs to the last name: `("x, expected", [(1, 2)])`, `struct{ in, want int }{{1, 2}}` or `(x, expected) =>`.
WANTED_LAST = re.compile(r"""(?:, ?|, ?["'])(?:expected|want|result|output)\w*["'](?: ?[\])])? ?,|\bstruct ?\{[^{}]*[ ,;](?:expected|want)\w* [\w\[\].*]+ ?\}"""
                         r"""|[, ](?:expected|want)\w*(?:: ?\w+)? ?\]? ?\) ?(?:=>|\{)""")
ROW = re.compile(rf"((?:(?<![\w)\]])|(?<=param)|(?<=InlineData)|(?<=TestCase)|(?<=DataRow))[(\[{{](?! ?[(\[{{])(?:{EXPECTED.pattern}|[\s,:-]|\w+:)*, ?)({EXPECTED.pattern})(?=,? ?[)\]}}])")


def other_expectation(old, new):
    """The first check whose expected value changed, if nothing else in the test did."""
    lost, gained = list((Counter(old.asserts) - Counter(new.asserts)).elements()), list((Counter(new.asserts) - Counter(old.asserts)).elements())
    rest = [" ".join(test.text.split()) for test in (old, new)]
    if rest[0] != rest[1] and WANTED.sub(r"\1", rest[0]) == WANTED.sub(r"\1", rest[1]):
        return next(other[0] for one, other in zip(WANTED.finditer(rest[0]), WANTED.finditer(rest[1])) if one[0] != other[0])
    if rest[0] != rest[1] and WANTED_LAST.search(rest[1]) and ROW.sub(r"\1", rest[0]) == ROW.sub(r"\1", rest[1]):
        return next(other[0] for one, other in zip(ROW.finditer(rest[0]), ROW.finditer(rest[1])) if one[0] != other[0])
    for number, checks in enumerate((lost, gained)):
        for check in checks:
            rest[number] = rest[number].replace(check, "", 1)
    if len(lost) != len(gained) or rest[0] != rest[1]:
        return None
    for before, after in zip(lost, gained):
        # The expected value stands beside the call, what goes into the call stands deeper.
        beside = 0 if re.match(r"(if|assert\w*|is\w*|refute\w*|\[+) ", before) else 1
        pairs = list(zip(EXPECTED.finditer(before), EXPECTED.finditer(after)))
        changed = [one for one, other in pairs if one[0] != other[0]]
        depths = [before.count("(", 0, one.start()) - before.count(")", 0, one.start()) for one in changed]
        described = len(pairs) > 1 and changed == [pairs[-1][0]] and re.match(r"[\"'].* ", changed[0][0]) and not re.search(r"==\s*$", before[:changed[0].start()])  # only the message of the check
        if described:
            continue
        if EXPECTED.sub("0", before) == EXPECTED.sub("0", after) and changed and max(depths) <= beside and not any("$(" in one[0] for one in changed):
            return after
    return None


def still_tested(old, added, removed_names, removed_words):
    """Whether a missing test was rewritten under another name, or checked code that is gone too."""
    words = set(WORD.findall(f"{old.name} {old.text}"))
    if words & removed_names or removed_words.intersection(WORD.findall(" ".join(old.asserts))) or any(
            old.statements and old.statements == new.statements for new in added):
        return True
    return any(len(words & other) * 2 >= len(words | other) for other in (set(WORD.findall(new.text)) for new in added))
