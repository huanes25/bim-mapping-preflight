import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"


class MalformedInputTests(unittest.TestCase):
    def call(self, analysis):
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder) / "input.json"
            source.write_bytes(analysis)
            out = Path(folder) / "out.json"
            result = subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "openbim_preflight.workflow",
                    "propose",
                    "--analysis",
                    str(source),
                    "--mapping",
                    str(EXAMPLES / "mapping.json"),
                    "--catalog",
                    str(EXAMPLES / "catalog.json"),
                    "--out",
                    str(out),
                ],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(result.returncode, 1, result.stderr)
            self.assertNotIn("Traceback", result.stderr)
            self.assertFalse(out.exists())

    def test_invalid_json(self):
        self.call(b"{broken")

    def test_duplicate_keys(self):
        self.call(b'{"entities":[],"entities":[]}')

    def test_invalid_utf8(self):
        self.call(b"\xff")

    def test_nonfinite(self):
        self.call(b'{"entities":[],"x":NaN}')

    def test_too_deep(self):
        self.call(("[" * 41 + "]" * 41).encode())

    def test_too_large(self):
        self.call(b" " * (2 * 1024 * 1024 + 1))

    def test_wrong_nested_type(self):
        self.call(json.dumps({"entities": [{"geometry": None}]}).encode())

    def test_excessive_entities(self):
        self.call(json.dumps({"entities": [{}] * 501}).encode())

    def test_duplicate_catalog_in_validate(self):
        with tempfile.TemporaryDirectory() as folder:
            catalog = Path(folder) / "catalog.json"
            catalog.write_text('{"objects":[{"catalog_id":"x"},{"catalog_id":"x"}]}')
            out = Path(folder) / "out.json"
            result = subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "openbim_preflight.workflow",
                    "validate",
                    "--plan",
                    str(EXAMPLES / "draft-plan.json"),
                    "--catalog",
                    str(catalog),
                    "--out",
                    str(out),
                ],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(result.returncode, 1)
            self.assertFalse(out.exists())
            self.assertNotIn("Traceback", result.stderr)
