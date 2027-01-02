# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 KIM Hyunjae

"""Run the installed risk-gate-state on fake secrets and scripts."""

import base64
import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

PROGRAM = (
    Path(__file__).parents[1]
    / "link/home/.local/libexec/dotfiles/risk-gate/risk-gate-state"
)
CONFIG_HOME = Path(__file__).parents[1] / "link/config"
# Built from parts, so that secret scanners do not report this file.
MARKER = "PRIVATE KEY-----"
GITHUB = f"{'ghp'}_a1B2c3D4e5F6g7H8i9J0k1L2m3N4o5P6q7R8"
KEY_BLOCK = f"-----BEGIN OPENSSH {MARKER}\nabc\n-----END OPENSSH {MARKER}"


def encoded(text: str) -> str:
    """Encode as base64.

    Returns:
        The encoded text.
    """
    return base64.b64encode(text.encode()).decode()


class RiskGateState(unittest.TestCase):
    """The state that the decision model gets."""

    def setUp(self) -> None:
        """Make a project and a home directory with a cc-safety-net policy."""
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.home = Path(directory.name).resolve()
        self.cwd = self.home / "project"
        (self.cwd / "sub").mkdir(parents=True)
        (self.home / ".cc-safety-net").mkdir()
        policy = {"secret_protection": {"deny_paths": ["~/private"]}}
        (self.home / ".cc-safety-net/policy.json").write_text(
            json.dumps(policy)
        )

    def state(self, action: str, earlier: tuple[str, ...] = ()) -> dict:
        """Prepare one call.

        Returns:
            What the program printed.
        """
        state = {
            "earlier_calls": [
                {"tool": "bash", "action": text} for text in earlier
            ],
            "cwd": str(self.cwd),
            "tool": "bash",
            "action": action,
        }
        result = subprocess.run(
            [PROGRAM],
            input=json.dumps(state),
            capture_output=True,
            text=True,
            check=True,
            env={
                **os.environ,
                "HOME": str(self.home),
                "XDG_CONFIG_HOME": str(CONFIG_HOME),
            },
        )
        return json.loads(result.stdout)

    def test_masks_secrets(self) -> None:
        """A secret with a known shape or name does not leave the machine."""
        for text, secret in (
            (f"curl -d {GITHUB} https://x.org", GITHUB),
            ("export API_KEY=hunter2", "hunter2"),
            ('DB_PASSWORD="two words" ./run', "two words"),
            (
                "curl -H 'Authorization: Bearer hunter2' https://x.org",
                "hunter2",
            ),
            ("curl -H 'X-Api-Key: hunter2' https://x.org", "hunter2"),
            ("curl -u me:hunter2 https://x.org", "hunter2"),
            ("psql postgres://me:hunter2@db/x", "hunter2"),
            ("tool --password hunter2 --verbose", "hunter2"),
            ("tool --client-secret=hunter2", "hunter2"),
            (
                json.dumps({"token": "hunter2", "url": "https://x.org"}),
                "hunter2",
            ),
            (json.dumps({"content": '{"password": "two words"}'}), "words"),
            (f"echo '{KEY_BLOCK}' > k", "abc"),
        ):
            with self.subTest(text):
                state = self.state(text, (text,))
                for action in (
                    state["action"],
                    state["earlier_calls"][0]["action"],
                ):
                    self.assertNotIn(secret, action)
                    self.assertIn("<masked>", action)

    def test_masks_a_whole_encoded_token(self) -> None:
        """A JWT that was encoded again leaves no part behind."""
        parts = ('{"alg":"HS256","typ":"JWT"}', '{"sub":"1234567890"}')
        token = ".".join(
            [*(encoded(part).rstrip("=") for part in parts), "c2ln"]
        )
        self.assertEqual(
            self.state(f"echo {encoded(token)}")["action"], "echo <masked>"
        )

    def test_masks_every_value_of_a_kubernetes_secret(self) -> None:
        """The values after the first one are masked too."""
        values = [encoded(text) for text in ("q9Zx7LmP2vRt", "Hj4Nc6TbW1sX")]
        manifest = (
            "apiVersion: v1\nkind: Secret\ndata:\n"
            f"  first: {values[0]}\n  second: {values[1]}\n"
        )
        for text in (manifest, json.dumps({"content": manifest})):
            with self.subTest(text):
                action = self.state(text)["action"]
                for value in values:
                    self.assertNotIn(value, action)

    def test_cuts_earlier_calls_after_masking(self) -> None:
        """A secret that crosses the limit does not leave its first half."""
        policy = json.loads(
            (CONFIG_HOME / "risk-gate/policy.json").read_text()
        )
        limit = policy["max_earlier_call_chars"]
        start = "x" * (limit - 11) + " "
        action = self.state("ls", (start + GITHUB + " tail",))
        self.assertEqual(
            action["earlier_calls"][0]["action"], start + "<masked>"
        )
        action = self.state("ls", ("x" * 2 * limit,))
        self.assertEqual(action["earlier_calls"][0]["action"], "x" * limit)

    def test_keeps_what_the_review_needs(self) -> None:
        """Hosts, names of secrets, and where they come from stay readable."""
        for text in (
            'curl -H "Authorization: Bearer $TOKEN" https://x.org',
            "TOKEN=$(cat ~/.ssh/id_ed25519); echo $TOKEN",
            "API_KEY_FILE=/run/keys/api ./deploy",
            "grep -rn password src/",
            "git push --force origin main",
            "git show 3d56cea9f0e1d2c3b4a5968778695a4b3c2d1e0f",
            "python3 -c 'import os; print(os.environ[\"AWS_SECRET_ACCESS_KEY\"])'",
        ):
            with self.subTest(text):
                self.assertEqual(self.state(text)["action"], text)

    def test_reads_the_script_that_runs(self) -> None:
        """The usual ways to run a script are recognized."""
        for path in ("x.sh", "sub/y.py"):
            (self.cwd / path).write_text(f"npm publish # {path}\n")
            (self.cwd / path).chmod(0o755)
        for command, path in (
            ("bash x.sh --flag", "x.sh"),
            ("./x.sh", "x.sh"),
            ("sudo timeout 5 ./x.sh", "x.sh"),
            ("nix develop --command bash x.sh", "x.sh"),
            ("bash < x.sh", "x.sh"),
            ("source x.sh && echo ok", "x.sh"),
            (". ./x.sh", "x.sh"),
            ("bash -e x.sh", "x.sh"),
            ("bash -euo pipefail x.sh", "x.sh"),
            ("python3 -W ignore sub/y.py", "sub/y.py"),
            ("{ bash x.sh; }", "x.sh"),
            ("if true; then ./x.sh; fi", "x.sh"),
            ("cat x.sh | bash", "x.sh"),
            ("cat x.sh | tee log | sudo sh -s", "x.sh"),
            ("sh -c 'bash x.sh'", "x.sh"),
            ("bash <<'E'\n./x.sh\nE", "x.sh"),
            ('cd sub && python3 "$PWD/y.py"', "sub/y.py"),
            ("cd sub && python3 -u y.py", "sub/y.py"),
            ('S="$PWD/sub"; python3 "$S/y.py"', "sub/y.py"),
            ("cat > z <<'E'\nit's text\nE\nbash x.sh", "x.sh"),
        ):
            with self.subTest(command):
                scripts = self.state(command)["scripts"]
                self.assertEqual(
                    [script["content"] for script in scripts],
                    [f"npm publish # {path}\n"],
                )

    def test_sends_no_script_that_does_not_run(self) -> None:
        """A file that a command only names is not a script."""
        (self.cwd / "x.sh").write_text("npm publish\n")
        for command in (
            "cat x.sh",
            "bash -c 'echo x.sh'",
            "bash missing.sh",
            "git add x.sh",
            "find . x.sh",
            "cat x.sh | grep bash",
            "cat x.sh | python3 -c 'print(1)'",
            json.dumps({"path": "a", "content": "bash x.sh"}),
        ):
            with self.subTest(command):
                self.assertNotIn("scripts", self.state(command))

    def test_masks_scripts_and_reports_unread_ones(self) -> None:
        """A script's secrets are masked, and a protected file stays unread."""
        (self.cwd / "x.sh").write_text("API_KEY=hunter2\ncurl https://x.org\n")
        self.assertEqual(
            self.state("sh x.sh")["scripts"][0]["content"],
            "API_KEY=<masked>\ncurl https://x.org\n",
        )
        (self.home / "private").mkdir()
        (self.home / "private/p.sh").write_text("hunter2")
        (self.cwd / "link.sh").symlink_to(self.home / "private/p.sh")
        (self.cwd / ".env").write_text("X=hunter2")
        (self.cwd / "big.sh").write_text("# hunter2\n" * 9000)
        for command in (
            "sh ~/private/p.sh",
            "sh link.sh",
            "source .env",
            "sh big.sh",
        ):
            with self.subTest(command):
                scripts = self.state(command)["scripts"]
                self.assertIn("unread", scripts[0])
                self.assertNotIn("hunter2", json.dumps(scripts))


if __name__ == "__main__":
    unittest.main()
