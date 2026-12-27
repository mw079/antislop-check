import atexit
import contextlib
import functools
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from antislop.__main__ import main  # noqa: E402

GIT_SETTINGS = {"GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"}


@functools.cache
def template():
    """An empty repository to copy, which is faster than creating one for every case."""
    folder = tempfile.mkdtemp()
    atexit.register(shutil.rmtree, folder, ignore_errors=True)
    subprocess.run(["git", "init", "-q", "-b", "main", "--template=", folder], check=True, env={**os.environ, **GIT_SETTINGS})
    with open(Path(folder, ".git/config"), "a") as config:
        config.write("[user]\nname = Test\nemail = test@example.invalid\n[core]\nautocrlf = false\n[maintenance]\nauto = false\n")
    return Path(folder, ".git")


class Project:
    """A temporary Git repository with some committed files."""

    def __init__(self, files=None):
        self.directory = tempfile.TemporaryDirectory()
        self.root = Path(self.directory.name).resolve()
        shutil.copytree(template(), self.root / ".git")
        if files:
            self.write(files)
            self.commit()

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.directory.cleanup()

    def git(self, *args):
        subprocess.run(["git", *args], cwd=self.root, check=True, capture_output=True, env={**os.environ, **GIT_SETTINGS})

    def commit(self):
        self.git("add", "-A")
        self.git("commit", "-qm", "Change")

    def write(self, files):
        """Write files by name; None deletes one."""
        for name, content in files.items():
            path = self.root / name
            if content is None:
                path.unlink()
                continue
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(content if isinstance(content, bytes) else content.encode())

    def run(self, *args):
        """Run the command here and return its status and output."""
        output, errors, previous = io.StringIO(), io.StringIO(), os.getcwd()
        os.chdir(self.root)
        try:
            with contextlib.redirect_stdout(output), contextlib.redirect_stderr(errors):
                status = main(list(args))
        finally:
            os.chdir(previous)
        return status, output.getvalue(), errors.getvalue()

    def review(self, *args):
        status, output, errors = self.run("-o", "json", *args)
        assert status < 2, errors
        return json.loads(output)


class RuleCase(unittest.TestCase):
    def check(self, before, after, *expected, skip=("unused-function",)):
        """Expect exactly these rules for a change. A failure names the change, and the next cases still run."""
        with self.subTest(after=after), Project(before) as project:
            project.write(after)
            findings = project.review(*(part for rule in skip for part in ("--skip", rule)))["findings"]
            self.assertEqual(sorted({finding["rule"] for finding in findings}), sorted(expected))
