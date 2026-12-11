import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"


class CLITests(unittest.TestCase):
    def run_cli(self, *args):
        return subprocess.run(
            [sys.executable, "-m", "openbim_preflight.workflow", *map(str, args)],
            capture_output=True,
            text=True,
            check=False,
        )

    def test_examples_and_no_overwrite(self):
        with tempfile.TemporaryDirectory() as folder:
            output = Path(folder) / "output.json"
            args = [
                "propose",
                "--analysis",
                EXAMPLES / "analysis.json",
                "--mapping",
                EXAMPLES / "mapping.json",
                "--catalog",
                EXAMPLES / "catalog.json",
                "--out",
                output,
            ]
            first = self.run_cli(*args)
            self.assertEqual(first.returncode, 0, first.stderr)
            self.assertEqual(
                json.loads(output.read_text()),
                json.loads((EXAMPLES / "expected-proposal.json").read_text()),
            )
            self.assertNotEqual(self.run_cli(*args).returncode, 0)

    def test_failed_preflight_is_exit_two(self):
        with tempfile.TemporaryDirectory() as folder:
            output = Path(folder) / "report.json"
            result = self.run_cli(
                "validate",
                "--plan",
                EXAMPLES / "draft-plan.json",
                "--catalog",
                EXAMPLES / "catalog.json",
                "--out",
                output,
            )
            self.assertEqual(result.returncode, 2, result.stderr)
            self.assertFalse(json.loads(output.read_text())["passes_preflight"])
