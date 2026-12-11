import copy
import json
import unittest
from pathlib import Path
from openbim_preflight.workflow import propose, validate_plan, promote, create_draft
from openbim_preflight.schema_validation import check


class WorkflowTests(unittest.TestCase):
    def setUp(self):
        self.analysis = {
            "status": "ANALYZED",
            "complete": True,
            "source": {"sha256": "a" * 64},
            "units": {"name": "Millimeters"},
            "entities": [
                {
                    "handle": "1A",
                    "layer": "PILOT",
                    "kind": "INSERT",
                    "geometry": {"block_name": "WC"},
                }
            ],
        }
        self.catalog = {
            "objects": [{"catalog_id": "fixture", "knowledge_kind": "PROJECT_SPECIFIC"}]
        }
        self.rules = {
            "context": {
                "source_sha256": "a" * 64,
                "units_validated": True,
                "transform_validated": True,
            },
            "rules": [
                {
                    "id": "r1",
                    "enabled": True,
                    "approval": {
                        "approved_by": "Reviewer",
                        "decision_id": "d1",
                        "source_sha256": "a" * 64,
                    },
                    "match": {"layer": "PILOT", "kind": "INSERT", "block_name": "WC"},
                    "target": {
                        "catalog_id": "fixture",
                        "discipline": "PLUMBING",
                        "category": "PlumbingFixtures",
                    },
                    "geometry_rule": "BLOCK_INSERTION",
                    "knowledge_kind": "PROJECT_SPECIFIC",
                    "confidence": 0.99,
                }
            ],
        }

    def status(self):
        return propose(self.analysis, self.rules, self.catalog)["proposals"][0]["classification"]

    def test_unmapped_line_never_wall(self):
        self.analysis["entities"][0] = {
            "handle": "1B",
            "layer": "PILOT",
            "kind": "LINE",
            "geometry": {},
        }
        self.assertEqual(self.status(), "UNKNOWN")

    def test_approved_exact_mapping_auto(self):
        self.assertEqual(self.status(), "AUTO")

    def test_high_score_without_approval_requires_review(self):
        self.rules["rules"][0]["approval"] = None
        self.assertEqual(self.status(), "REVIEW")

    def test_approval_does_not_transfer_to_other_dwg(self):
        self.analysis["source"]["sha256"] = "b" * 64
        self.assertEqual(self.status(), "REVIEW")

    def test_unitless_blocks_auto(self):
        self.analysis["units"]["name"] = "Undefined"
        self.assertEqual(self.status(), "REVIEW")

    def test_unknown_type_not_auto(self):
        self.rules["rules"][0]["target"]["catalog_id"] = "missing"
        self.assertEqual(self.status(), "UNKNOWN")

    def test_multiple_candidates_never_auto(self):
        second = copy.deepcopy(self.rules["rules"][0])
        second["id"] = "r2"
        self.rules["rules"].append(second)
        self.assertEqual(self.status(), "REVIEW")

    def test_standard_promotion_needs_evidence_and_decision(self):
        with self.assertRaises(ValueError):
            promote({"knowledge_kind": "PROJECT_SPECIFIC"}, None)
        x = promote(
            {"knowledge_kind": "PROJECT_SPECIFIC"},
            {
                "id": "approval1",
                "approved_by": "User",
                "scope": "new projects",
                "evidence": ["rule:A1"],
            },
        )
        self.assertEqual(x["knowledge_kind"], "STANDARD")
        self.assertIn("promotion_history", x)

    def test_blank_draft_is_not_executable(self):
        result = validate_plan(create_draft(), self.catalog)
        self.assertFalse(result["can_execute"])

    def test_bad_references_and_duplicate_ids(self):
        p = create_draft()
        base = {
            "id": "d1",
            "kind": "DOORS",
            "source": {"dwg_sha256": "a" * 64, "handles": ["1A"]},
            "geometry": {"kind": "POINT", "point": [0, 0, 0]},
            "level_ref": "missing",
            "type_ref": "fixture",
            "parameters": [],
            "relations": [{"role": "HOST", "target_id": "missing-wall"}],
            "confidence": 1,
            "validation_status": "VALIDATED",
            "knowledge_kind": "PROJECT_SPECIFIC",
        }
        p["DOORS"] = [base, copy.deepcopy(base)]
        codes = {e["code"] for e in validate_plan(p, self.catalog)["errors"]}
        self.assertTrue({"DUPLICATE_ID", "DANGLING_RELATION", "LEVEL_NOT_FOUND"}.issubset(codes))

    def test_unknown_knowledge_blocks_execution(self):
        p = create_draft()
        p["GRIDS"] = [
            {
                "id": "g1",
                "kind": "GRIDS",
                "knowledge_kind": "UNKNOWN",
                "validation_status": "VALIDATED",
                "confidence": 1,
                "source": {"dwg_sha256": "a" * 64, "handles": ["1"]},
                "geometry": {"kind": "LINE", "start": [0, 0, 0], "end": [1, 0, 0]},
                "level_ref": None,
                "type_ref": None,
                "parameters": [],
                "relations": [],
            }
        ]
        self.assertIn(
            "UNKNOWN_KNOWLEDGE", {e["code"] for e in validate_plan(p, self.catalog)["errors"]}
        )

    def test_cyclic_hosts_rejected(self):
        p = create_draft()
        for i, j in [("a", "b"), ("b", "a")]:
            p["WALLS"].append(
                {
                    "id": i,
                    "kind": "WALLS",
                    "knowledge_kind": "PROJECT_SPECIFIC",
                    "validation_status": "VALIDATED",
                    "confidence": 1,
                    "source": {"dwg_sha256": "a" * 64, "handles": [i]},
                    "geometry": {"kind": "LINE", "start": [0, 0, 0], "end": [1, 0, 0]},
                    "level_ref": None,
                    "type_ref": "fixture",
                    "parameters": [],
                    "relations": [{"role": "HOST", "target_id": j}],
                }
            )
        self.assertIn(
            "DEPENDENCY_CYCLE", {e["code"] for e in validate_plan(p, self.catalog)["errors"]}
        )

    def test_schema_rejects_missing_line_end(self):
        schema = json.loads(
            (Path(__import__("openbim_preflight").__file__).parent / "plan.schema.json").read_text(
                encoding="utf-8"
            )
        )
        p = create_draft()
        p["GRIDS"] = [
            {
                "id": "g",
                "kind": "GRIDS",
                "source": {"dwg_sha256": "a" * 64, "handles": ["1"]},
                "geometry": {"kind": "LINE", "start": [0, 0, 0]},
                "level_ref": None,
                "type_ref": None,
                "parameters": [],
                "relations": [],
                "confidence": 1,
                "validation_status": "PENDING",
                "knowledge_kind": "PROJECT_SPECIFIC",
            }
        ]
        self.assertTrue(check(p, schema))

    def test_valid_draft_schema(self):
        schema = json.loads(
            (Path(__import__("openbim_preflight").__file__).parent / "plan.schema.json").read_text(
                encoding="utf-8"
            )
        )
        self.assertEqual(check(create_draft(), schema), [])

    def test_partial_analysis_cannot_auto(self):
        self.analysis["complete"] = False
        self.assertEqual(self.status(), "REVIEW")

    def test_geometry_rule_must_fit_entity(self):
        self.rules["rules"][0]["geometry_rule"] = "VALIDATED_CLOSED_LOOP"
        self.assertEqual(self.status(), "REVIEW")

    def test_nonreusable_type_cannot_auto(self):
        self.catalog["objects"][0]["reusable"] = False
        self.assertEqual(self.status(), "UNKNOWN")

    def test_validated_plan_still_has_no_executor(self):
        p = create_draft()
        p.update(
            project_id="pilot",
            plan_id="intent1",
            state="APPROVED",
            source_dwgs=[{"path": "test.dwg", "sha256": "a" * 64}],
            coordinate_system={
                "status": "VALIDATED",
                "dwg_to_project": [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1],
            },
            validation={
                "approved_by": "Reviewer",
                "decision_id": "d1",
                "library_verified": True,
                "template_verified": True,
            },
        )
        for kind, i, geometry in [
            ("PROJECT_SETUP", "setup", {"kind": "NONE"}),
            ("LEVELS", "level", {"kind": "POINT", "point": [0, 0, 0]}),
        ]:
            p[kind] = [
                {
                    "id": i,
                    "kind": kind,
                    "source": {"dwg_sha256": "a" * 64, "handles": ["1A"]},
                    "geometry": geometry,
                    "level_ref": None,
                    "type_ref": None,
                    "parameters": [],
                    "relations": [],
                    "confidence": 1,
                    "validation_status": "VALIDATED",
                    "knowledge_kind": "PROJECT_SPECIFIC",
                }
            ]
        r = validate_plan(p, self.catalog)
        self.assertEqual(r["errors"], [])
        self.assertTrue(r["passes_preflight"])
        self.assertFalse(r["can_execute"])


if __name__ == "__main__":
    unittest.main()
