"""Tests for hooks/git-guard.py. Run: python3 -m unittest discover tests"""
import importlib.util, json, os, subprocess, sys, tempfile, unittest

HOOK = os.path.join(os.path.dirname(__file__), "..", "hooks", "git-guard.py")
spec = importlib.util.spec_from_file_location("git_guard", HOOK)
guard = importlib.util.module_from_spec(spec)
spec.loader.exec_module(guard)

BLOCKED = [
    # direct forms
    "git reset --hard",
    "git reset --hard HEAD~1",
    "git push --force",
    "git push -f origin main",
    "git push --force-with-lease origin main",
    "git push origin +main",
    "git clean -f",
    "git clean -fd",
    "git checkout -- app.py",
    "git checkout -f main",
    "git checkout .",
    "git restore app.py",
    "git restore --staged --worktree app.py",
    "git switch --discard-changes main",
    "git switch -f main",
    # options before the subcommand, other paths to git
    "git -C sub reset --hard",
    "git -c core.pager=cat reset --hard",
    "/usr/bin/git reset --hard",
    # inside a longer command line
    "cd repo && git reset --hard",
    "git status; git clean -f",
    "git fetch | git reset --hard",
    "sudo git reset --hard",
    "FOO=1 git reset --hard",
    "env FOO=1 git push --force",
    # nested shells and substitutions
    'bash -c "git reset --hard"',
    "sh -c 'git push -f'",
    'eval "git push --force"',
    "echo $(git clean -f)",
    'echo "$(git reset --hard)"',
    "echo `git reset --hard`",
    "bash <<EOF\ngit reset --hard\nEOF",
    # line continuation
    "git reset \\\n --hard",
]

ALLOWED = [
    "git status",
    "git diff",
    "git log --oneline -5",
    "git add app.py",
    'git commit -m "fix: stop using reset --hard"',
    "git push origin main",
    "git push -u origin feature/x",
    "git pull --rebase",
    "git stash",
    "git reset --soft HEAD~1",
    "git reset HEAD app.py",
    "git clean -n",
    "git clean -fdn",
    "git clean --dry-run -f",
    "git checkout main",
    "git checkout -b feature/x",
    "git switch main",
    "git restore --staged app.py",
    # the words appear, but git does not run them
    'echo "git reset --hard"',
    "grep 'git push --force' notes.md",
    "cat <<EOF\ngit reset --hard\nEOF",
    "git log # git reset --hard",
    "ls -la",
]


class CheckTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)

    def test_blocked(self):
        for command in BLOCKED:
            with self.subTest(command=command):
                self.assertIsNotNone(guard.check(command, self.dir.name))

    def test_allowed(self):
        for command in ALLOWED:
            with self.subTest(command=command):
                self.assertIsNone(guard.check(command, self.dir.name))

    def test_checkout_of_an_existing_file_is_blocked(self):
        # "git checkout NAME" is a branch switch unless NAME is a file in the working tree
        open(os.path.join(self.dir.name, "app.py"), "w").close()
        self.assertIsNotNone(guard.check("git checkout app.py", self.dir.name))
        self.assertIsNone(guard.check("git checkout release", self.dir.name))

    def test_dash_c_directory_is_used_for_the_file_check(self):
        os.mkdir(os.path.join(self.dir.name, "sub"))
        open(os.path.join(self.dir.name, "sub", "app.py"), "w").close()
        self.assertIsNotNone(guard.check("git -C sub checkout app.py", self.dir.name))


class HookTest(unittest.TestCase):
    """The hook as Claude Code runs it: JSON on stdin, a deny decision or nothing on stdout."""

    def run_hook(self, payload):
        return subprocess.run([sys.executable, HOOK], input=payload, capture_output=True, text=True, timeout=10)

    def test_denies_a_blocked_command(self):
        r = self.run_hook(json.dumps({"tool_input": {"command": "git reset --hard"}, "cwd": "/"}))
        out = json.loads(r.stdout)["hookSpecificOutput"]
        self.assertEqual(out["permissionDecision"], "deny")
        self.assertIn("git reset --hard", out["permissionDecisionReason"])

    def test_says_nothing_for_an_allowed_command(self):
        r = self.run_hook(json.dumps({"tool_input": {"command": "git status"}, "cwd": "/"}))
        self.assertEqual(r.stdout, "")
        self.assertEqual(r.returncode, 0)

    def test_ignores_input_it_cannot_read(self):
        for payload in ("", "not json", json.dumps({"tool_input": {}})):
            with self.subTest(payload=payload):
                r = self.run_hook(payload)
                self.assertEqual(r.stdout, "")
                self.assertEqual(r.returncode, 0)


if __name__ == "__main__":
    unittest.main()
