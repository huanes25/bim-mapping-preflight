import copy
import unittest
from openbim_preflight.workflow import propose, validate_plan, create_draft


class BoundaryTests(unittest.TestCase):
    def setUp(self):
        sha = "a" * 64
        self.a = {
            "status": "ANALYZED",
            "complete": True,
            "source": {"sha256": sha},
            "units": {"name": "Millimeters"},
            "entities": [{"handle": "1", "layer": "TEST", "kind": "INSERT", "geometry": {}}],
        }
        self.m = {
            "context": {"source_sha256": sha, "units_validated": True, "transform_validated": True},
            "rules": [
                {
                    "id": "r",
                    "enabled": True,
                    "match": {"layer": "TEST", "kind": "INSERT"},
                    "target": {"catalog_id": "fixture"},
                    "knowledge_kind": "PROJECT_SPECIFIC",
                    "geometry_rule": "BLOCK_INSERTION",
                    "confidence": 1.0,
                    "approval": {
                        "approved_by": "Reviewer",
                        "decision_id": "synthetic",
                        "source_sha256": sha,
                    },
                }
            ],
        }
        self.c = {"objects": [{"catalog_id": "fixture"}]}

    def test_false_string_is_not_boolean_approval(self):
        self.m["context"]["units_validated"] = "false"
        self.assertEqual(
            propose(self.a, self.m, self.c)["proposals"][0]["classification"], "REVIEW"
        )

    def test_unrecognized_knowledge_fails_closed(self):
        self.m["rules"][0].pop("knowledge_kind")
        self.assertEqual(
            propose(self.a, self.m, self.c)["proposals"][0]["classification"], "UNKNOWN"
        )

    def test_duplicate_catalog_rejected(self):
        self.c["objects"].append(copy.deepcopy(self.c["objects"][0]))
        with self.assertRaises(ValueError):
            propose(self.a, self.m, self.c)

    def test_boolean_confidence_rejected(self):
        self.m["rules"][0]["confidence"] = True
        with self.assertRaises(ValueError):
            propose(self.a, self.m, self.c)

    def test_malformed_plan_returns_failure_without_semantic_crash(self):
        p = create_draft()
        p["WALLS"] = [None]
        r = validate_plan(p, self.c)
        self.assertFalse(r["passes_preflight"])
        self.assertTrue(any(x["code"] == "SCHEMA_VALIDATION" for x in r["errors"]))
