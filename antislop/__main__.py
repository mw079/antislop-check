import argparse
import gc
import os
import sys
from pathlib import Path

from .changes import review
from .git import Change, repository
from .hook import AGENTS, EVENTS, run_hook
from .output import render
from .rules import GROUPS, RULES
from .setup import init


def installed_version():
    from importlib.metadata import PackageNotFoundError, version  # slow, and rarely needed
    try:
        return version("antislop-check")
    except PackageNotFoundError:
        return "(source checkout)"


def path_filter(change, paths):
    """Whether a path in the repository is one of the given files or inside one of the given directories."""
    root = change.root
    wanted = [Path(os.path.abspath(path)) for path in paths]
    wanted = [path if path.is_relative_to(root) else path.resolve() for path in wanted]  # a link can lead here
    for path in wanted:
        if not path.is_relative_to(root):
            raise ValueError(f"{path} is outside the repository")
        if not path.exists() and not any(old and (root / old).is_relative_to(path) for old, _ in change.paths):  # it can be deleted
            raise ValueError(f"{path} does not exist")
    return (lambda name: any((root / name).is_relative_to(path) for path in wanted)) if wanted else None


def main(argv=None):
    """Run the command and return its exit status."""
    argv = sys.argv[1:] if argv is None else list(argv)
    if argv[:1] == ["init"]:
        return init(argv[1:])
    parser = argparse.ArgumentParser(
        prog="antislop", description="Review what a Git change adds, without running any of its code.",
        epilog="`antislop init` connects a repository to Claude Code, Codex and Cursor.")
    parser.add_argument("paths", nargs="*", help="report only findings in these files or directories")
    scope = parser.add_mutually_exclusive_group()
    scope.add_argument("--staged", action="store_true", help="review what is staged instead of the working tree")
    scope.add_argument("--base", metavar="REF", help="review everything since the branch left REF")
    parser.add_argument("-o", "--output", choices=("text", "agent", "json"), default="text")
    for option, meaning in (("--skip", "turn a rule or a group of rules off"), ("--only", "use just this rule or group"), ("--on", "turn an optional rule on, or all with `optional`")):
        parser.add_argument(option, action="append", choices=[*GROUPS, *RULES], default=[], metavar="RULE", help=meaning)
    parser.add_argument("--exit-zero", action="store_true", help="end with status 0 even if there are findings")
    parser.add_argument("--rules", action="store_true", help="list the rules and exit")
    parser.add_argument("--hook", choices=EVENTS, help="run as a coding-agent hook, reading the event on stdin")
    parser.add_argument("--agent", choices=AGENTS, help="the agent to answer in a hook (default: detected)")
    parser.add_argument("-V", "--version", action="store_true", help="show the version and exit")
    args = parser.parse_args(argv)
    if args.version:
        print(f"antislop {installed_version()}")
        return 0
    if args.rules:
        width = max(map(len, RULES))
        print("\n\n".join("\n".join([f"{group}:", *(f"  {rule:{width}}  {RULES[rule][0]}" for rule in members)]) for group, members in GROUPS.items()))
        return 0
    if args.hook and (args.paths or args.staged):
        parser.error("--hook cannot be combined with paths or --staged")
    gc.disable()  # a review is over before there is anything worth collecting
    try:
        if args.hook:
            return run_hook(args.hook, agent=args.agent, skip=args.skip, select=args.only, on=args.on, base=args.base)
        change = Change(repository(Path.cwd()), args.base, staged=args.staged)
        result = review(change, skip=args.skip, select=args.only, on=args.on, only=path_filter(change, args.paths))
    except (OSError, ValueError) as error:
        print(f"antislop: {error}", file=sys.stderr)
        return 2
    report = render(result, args.output)
    encoding = sys.stdout.encoding or "utf-8"
    try:
        print(report.encode(encoding, "backslashreplace").decode(encoding), flush=True)
    except BrokenPipeError:  # the reader has seen enough, as in `antislop | head`
        os.dup2(os.open(os.devnull, os.O_WRONLY), sys.stdout.fileno())
    return 1 if result.findings and not args.exit_zero else 0


if __name__ == "__main__":
    raise SystemExit(main())
