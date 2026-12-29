#!/usr/bin/env python3
"""Behaviour tests for .githooks: private data must not be committed or pushed."""

import os
import shutil
import subprocess
import tempfile
import unittest

PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
NOREPLY = "1+dev@users.noreply.github.com"

# Joined at run time, so that this file passes the check itself
PRIVATE = {
    "email": "someone" + "@" + "mail.test",
    "lan ip": "192.168" + ".0.50",
    "token": "ghp" + "_" + "a" * 36,
    "private key": "-----BEGIN OPENSSH " + "PRIVATE KEY-----",
    "login": "password" + ": 'hunter2hunter2'",
    "home directory": "/ho" + "me/someone/x",
    "private word": "secrethost",
}


class TestPrivateDataGuard(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.repo = os.path.join(tmp.name, "repo")
        self.env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_") and k != "CI"}
        self.env.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1")
        remote = os.path.join(tmp.name, "remote.git")
        subprocess.run(["git", "init", "-q", "--bare", remote], check=True, env=self.env)
        subprocess.run(["git", "init", "-q", "-b", "master", self.repo], check=True, env=self.env)
        hooks = os.path.join(self.repo, ".githooks")
        shutil.copytree(os.path.join(PROJECT_ROOT, ".githooks"), hooks)
        for name in os.listdir(hooks):
            os.chmod(os.path.join(hooks, name), 0o755)
        self.write(".gitignore", "NOTES.md\n")
        self.write(".git/info/private-patterns", "# comment\nsecrethost\n")
        for args in (["user.name", "dev"], ["user.email", NOREPLY], ["core.hooksPath", ".githooks"]):
            self.git("config", *args)
        self.git("remote", "add", "origin", remote)
        self.git("add", ".")
        self.assertEqual(self.git("commit", "-qm", "first").returncode, 0)

    def write(self, name, text):
        with open(os.path.join(self.repo, name), "w", encoding="utf-8") as f:
            f.write(text)

    def git(self, *args):
        return subprocess.run(["git", *args], cwd=self.repo, env=self.env, capture_output=True, text=True)

    def commit(self, text, *options, message="change", name="file.txt"):
        self.write(name, text + "\n")
        self.git("add", "-f", name)
        return self.git("commit", "-qm", message, *options)

    def test_clean_commit_and_push_pass(self):
        res = self.commit("@unittest.skip\nCUSTOM_NTP_IPS: '192.168.1.1'\nallow 192.168.0.0/16\ndev@example.com\npassword: 'changeme'")
        self.assertEqual(res.returncode, 0, res.stderr)
        res = self.git("push", "origin", "master")
        self.assertEqual(res.returncode, 0, res.stderr)

    def test_private_content_is_not_committed(self):
        for name, text in PRIVATE.items():
            with self.subTest(name):
                res = self.commit("harmless\nsee " + text)
                self.assertNotEqual(res.returncode, 0)
                self.assertIn("BLOCKED", res.stderr)

    def test_private_content_is_not_pushed(self):
        """--no-verify skips pre-commit, and a later clean-up leaves it in history."""
        for name, text in PRIVATE.items():
            with self.subTest(name):
                self.assertEqual(self.commit("see " + text, "--no-verify").returncode, 0)
                self.assertEqual(self.commit("clean").returncode, 0)
                res = self.git("push", "origin", "master")
                self.assertNotEqual(res.returncode, 0)
                self.assertIn("file.txt", res.stderr)
                self.git("reset", "-q", "--hard", "HEAD~2")

    def test_commit_message_is_checked(self):
        self.commit("clean", message="fix " + PRIVATE["lan ip"])
        self.assertIn("commit message", self.git("push", "origin", "master").stderr)

    def test_personal_commit_email_is_blocked(self):
        self.git("config", "user.email", PRIVATE["email"])
        self.assertIn("noreply", self.commit("clean").stderr)
        self.assertEqual(self.commit("clean", "--no-verify").returncode, 0)
        self.assertNotEqual(self.git("push", "origin", "master").returncode, 0)

    def test_ignored_file_cannot_be_forced_in(self):
        self.assertIn("local-only file", self.commit("clean", name="NOTES.md").stderr)

    def test_ci_does_not_print_the_value(self):
        self.commit("see " + PRIVATE["email"], "--no-verify")
        res = subprocess.run([".githooks/check-private", "tree"], cwd=self.repo,
                             env={**self.env, "CI": "true"}, capture_output=True, text=True)
        self.assertEqual(res.returncode, 1)
        self.assertIn("file.txt", res.stderr)
        self.assertNotIn(PRIVATE["email"], res.stderr)


if __name__ == "__main__":
    unittest.main(verbosity=2)
