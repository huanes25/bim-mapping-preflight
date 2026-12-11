"""Offline correspondence and execution gate. Standard library only; no CAD/Revit writes."""

import argparse
import copy
import json
import math
from pathlib import Path
from .schema_validation import check

KINDS = "PROJECT_SETUP LEVELS GRIDS WALLS FLOORS DOORS WINDOWS STAIRS STRUCTURAL_COLUMNS STRUCTURAL_BEAMS STRUCTURAL_SLABS FOUNDATIONS PLUMBING_FIXTURES PIPES PIPE_FITTINGS ELECTRICAL_DEVICES LIGHTING CONDUITS COMMUNICATION_DEVICES VIEWS SHEETS ANNOTATIONS ROOMS ROOFS CEILINGS RAILINGS REBAR CIRCUITS SYSTEMS CONDUIT_FITTINGS".split()
NEED_LEVEL = set(KINDS) - {
    "PROJECT_SETUP",
    "LEVELS",
    "GRIDS",
    "VIEWS",
    "SHEETS",
    "ANNOTATIONS",
    "CIRCUITS",
    "SYSTEMS",
}
NEED_TYPE = set(KINDS) - {
    "PROJECT_SETUP",
    "LEVELS",
    "GRIDS",
    "VIEWS",
    "SHEETS",
    "ROOMS",
    "CIRCUITS",
    "SYSTEMS",
}


def create_draft():
    return dict(
        schema_version="1.0",
        plan_id="UNASSIGNED",
        project_id=None,
        state="DRAFT",
        units="METERS",
        coordinate_system={"status": "UNKNOWN", "dwg_to_project": None},
        source_dwgs=[],
        validation={
            "approved_by": None,
            "decision_id": None,
            "library_verified": False,
            "template_verified": False,
        },
        **{k: [] for k in KINDS},
    )


def promote(record, decision):
    if not isinstance(decision, dict) or not all(
        decision.get(k) for k in ["id", "approved_by", "scope", "evidence"]
    ):
        raise ValueError("Recorded human decision and evidence required.")
    result = copy.deepcopy(record)
    result.setdefault("promotion_history", []).append(
        {"from": record.get("knowledge_kind"), "to": "STANDARD", "decision": decision}
    )
    result["knowledge_kind"] = "STANDARD"
    return result


def propose(analysis, mapping, catalog):
    if (
        not isinstance(analysis, dict)
        or not isinstance(mapping, dict)
        or not isinstance(catalog, dict)
    ):
        raise ValueError("Inputs must be JSON objects.")
    if not isinstance(analysis.get("entities"), list) or not all(
        isinstance(e, dict) for e in analysis["entities"]
    ):
        raise ValueError("Analysis entities must be a list of objects.")
    if not isinstance(catalog.get("objects"), list) or any(
        not isinstance(o, dict) or not isinstance(o.get("catalog_id"), str) or not o["catalog_id"]
        for o in catalog["objects"]
    ):
        raise ValueError("Catalog objects need nonempty catalog_id values.")
    ids = [o["catalog_id"] for o in catalog["objects"]]
    if len(ids) != len(set(ids)):
        raise ValueError("Duplicate catalog_id.")
    if not isinstance(mapping.get("context", {}), dict) or not isinstance(
        mapping.get("rules", []), list
    ):
        raise ValueError("Invalid mapping context or rules.")
    for r in mapping.get("rules", []):
        if (
            not isinstance(r, dict)
            or not isinstance(r.get("id"), str)
            or not r["id"]
            or not isinstance(r.get("enabled"), bool)
        ):
            raise ValueError("Rules need an id and a boolean enabled field.")
        if not all(isinstance(r.get(k, {}), dict) for k in ("match", "target")) or (
            r.get("approval") is not None and not isinstance(r["approval"], dict)
        ):
            raise ValueError("Invalid rule structure.")
    if len({r["id"] for r in mapping.get("rules", [])}) != len(mapping.get("rules", [])):
        raise ValueError("Duplicate rule id.")
    if (
        not isinstance(analysis.get("source", {}), dict)
        or not isinstance(analysis.get("units", {}), dict)
        or any(not isinstance(e.get("geometry", {}), dict) for e in analysis["entities"])
    ):
        raise ValueError("Invalid analysis structure.")
    if (
        len(analysis["entities"]) > 500
        or len(mapping.get("rules", [])) > 500
        or len(catalog["objects"]) > 500
    ):
        raise ValueError("Input item limit exceeded.")
    types = {o["catalog_id"]: o for o in catalog["objects"]}
    sha = analysis.get("source", {}).get("sha256")
    context = mapping.get("context", {})
    rows = []
    for entity in analysis["entities"]:
        candidates = []
        for rule in mapping.get("rules", []):
            if not rule.get("enabled"):
                continue
            match = rule.get("match", {})
            if not match.get("layer") or not match.get("kind"):
                continue  # wildcard inference prohibited
            if entity.get("layer") != match["layer"] or entity.get("kind") != match["kind"]:
                continue
            if (
                match.get("block_name")
                and entity.get("geometry", {}).get("block_name") != match["block_name"]
            ):
                continue
            candidates.append(rule)
        row = {
            "source_handle": entity.get("handle"),
            "source_layer": entity.get("layer"),
            "classification": "UNKNOWN",
            "confidence": None,
            "candidates": [],
            "reasons": [],
            "validation_status": "PENDING",
        }
        for rule in candidates:
            target = rule.get("target", {})
            approval = rule.get("approval") or {}
            score = rule.get("confidence", 0)
            reasons = []
            if analysis.get("status") != "ANALYZED" or analysis.get("complete") is not True:
                reasons.append("ANALYSIS_NOT_COMPLETE")
            if (
                not isinstance(sha, str)
                or len(sha) != 64
                or any(c not in "0123456789abcdefABCDEF" for c in sha)
            ):
                reasons.append("SOURCE_FINGERPRINT_MISSING")
            if target.get("catalog_id") not in types:
                reasons.append("CATALOG_TYPE_NOT_FOUND")
            elif types[target["catalog_id"]].get("reusable") is False:
                reasons.append("TYPE_NOT_REUSABLE")
            if rule.get("knowledge_kind") not in ("STANDARD", "PROJECT_SPECIFIC"):
                reasons.append("UNKNOWN_KNOWLEDGE")
            if (
                not approval.get("approved_by")
                or not approval.get("decision_id")
                or approval.get("source_sha256") != sha
            ):
                reasons.append("MAPPING_NOT_APPROVED_FOR_THIS_DWG")
            if context.get("units_validated") is not True or analysis.get("units", {}).get(
                "name"
            ) in [None, "Undefined", "Unitless"]:
                reasons.append("UNITS_NOT_VALIDATED")
            if (
                context.get("transform_validated") is not True
                or context.get("source_sha256") != sha
            ):
                reasons.append("COORDINATE_CONTEXT_NOT_VALIDATED")
            if rule.get("geometry_rule") not in [
                "BLOCK_INSERTION",
                "VERIFIED_GRID_LINE",
                "VALIDATED_CENTERLINE",
                "VALIDATED_CLOSED_LOOP",
            ]:
                reasons.append("GEOMETRY_RULE_REQUIRES_INTERPRETATION")
            compatible = {
                "BLOCK_INSERTION": ["INSERT"],
                "VERIFIED_GRID_LINE": ["LINE", "ARC"],
                "VALIDATED_CENTERLINE": ["LINE", "ARC"],
                "VALIDATED_CLOSED_LOOP": ["POLYLINE"],
            }
            if entity.get("kind") not in compatible.get(rule.get("geometry_rule"), []):
                reasons.append("GEOMETRY_RULE_ENTITY_MISMATCH")
            if (
                rule.get("geometry_rule") == "VALIDATED_CLOSED_LOOP"
                and entity.get("geometry", {}).get("closed") is not True
            ):
                reasons.append("LOOP_NOT_CLOSED")
            if (
                isinstance(score, bool)
                or not isinstance(score, (int, float))
                or not math.isfinite(score)
                or not 0 <= score <= 1
            ):
                raise ValueError("Confidence must be finite between 0 and 1.")
            row["candidates"].append(
                {"rule_id": rule["id"], "target": target, "confidence": score, "reasons": reasons}
            )
        if len(candidates) > 1:
            row["classification"] = "REVIEW"
            row["reasons"] = ["AMBIGUOUS_RULES"]
        elif len(candidates) == 1:
            candidate = row["candidates"][0]
            row["confidence"] = candidate["confidence"]
            row["reasons"] = candidate["reasons"]
            if any(
                r in row["reasons"]
                for r in ["CATALOG_TYPE_NOT_FOUND", "TYPE_NOT_REUSABLE", "UNKNOWN_KNOWLEDGE"]
            ):
                row["classification"] = "UNKNOWN"
            else:
                row["classification"] = (
                    "AUTO" if not row["reasons"] and row["confidence"] >= 0.95 else "REVIEW"
                )
        else:
            row["reasons"] = ["NO_VERIFIED_MATCH"]
        rows.append(row)
    return {
        "schema_version": "1.0",
        "source_sha256": sha,
        "proposals": rows,
        "can_build": False,
        "notes": [
            "AUTO describes correspondence confidence, not permission to execute a building plan.",
            "No geometry is synthesized here. Group/pair parallel lines and approve boundaries before generating walls.",
        ],
    }


def validate_plan(plan, catalog):
    if not isinstance(catalog, dict) or not isinstance(catalog.get("objects"), list):
        raise ValueError("Invalid catalog.")
    entries = catalog["objects"]
    if any(
        not isinstance(o, dict) or not isinstance(o.get("catalog_id"), str) or not o["catalog_id"]
        for o in entries
    ):
        raise ValueError("Invalid catalog object.")
    catalog_ids = [o["catalog_id"] for o in entries]
    if len(set(catalog_ids)) != len(catalog_ids):
        raise ValueError("Duplicate catalog_id.")
    if len(entries) > 500:
        raise ValueError("Catalog limit exceeded.")
    errors = []

    def fail(code, object_id=None, message=None):
        errors.append({"code": code, "object_id": object_id, "message": message or code})

    schema = json.loads(
        (Path(__file__).resolve().parent / "plan.schema.json").read_text(encoding="utf-8")
    )
    schema_errors = check(plan, schema)
    for error in schema_errors:
        fail("SCHEMA_VALIDATION", message=error)
    if schema_errors:
        return {
            "schema_version": "1.0",
            "passes_preflight": False,
            "can_execute": False,
            "errors": errors,
            "object_count": 0,
            "executor_implemented": False,
            "notes": ["Schema errors prevent semantic checks."],
        }
    if plan.get("schema_version") != "1.0":
        fail("UNSUPPORTED_SCHEMA")
    if plan.get("state") != "APPROVED":
        fail("PLAN_NOT_APPROVED")
    if not plan.get("project_id") or plan.get("plan_id") in [None, "UNASSIGNED"]:
        fail("PROJECT_ID_MISSING")
    if plan.get("units") != "METERS":
        fail("PLAN_UNITS_MUST_BE_METERS")
    coordinates = plan.get("coordinate_system", {})
    matrix = coordinates.get("dwg_to_project")
    if (
        coordinates.get("status") != "VALIDATED"
        or not isinstance(matrix, list)
        or len(matrix) != 16
        or not all(
            isinstance(n, (int, float)) and not isinstance(n, bool) and math.isfinite(n)
            for n in matrix
        )
    ):
        fail("COORDINATES_NOT_VALIDATED")
    elif (
        abs(
            matrix[0] * (matrix[5] * matrix[10] - matrix[6] * matrix[9])
            - matrix[1] * (matrix[4] * matrix[10] - matrix[6] * matrix[8])
            + matrix[2] * (matrix[4] * matrix[9] - matrix[5] * matrix[8])
        )
        < 1e-12
    ):
        fail("SINGULAR_TRANSFORM")
    approval = plan.get("validation", {})
    if not approval.get("approved_by") or not approval.get("decision_id"):
        fail("APPROVAL_MISSING")
    if not approval.get("library_verified"):
        fail("LIBRARY_NOT_VERIFIED")
    if not approval.get("template_verified"):
        fail("TEMPLATE_NOT_VERIFIED")
    source_hashes = {s.get("sha256") for s in plan.get("source_dwgs", [])}
    if not source_hashes:
        fail("SOURCE_DWG_MISSING")
    types = {o["catalog_id"]: o for o in catalog["objects"]}
    objects = []
    for kind in KINDS:
        if not isinstance(plan.get(kind), list):
            fail("SECTION_MISSING", kind)
            continue
        for obj in plan[kind]:
            objects.append((kind, obj))
    if len(objects) > 500:
        raise ValueError("Plan object limit exceeded.")
    ids = {}
    levels = {o.get("id") for k, o in objects if k == "LEVELS"}
    if len(plan.get("PROJECT_SETUP", [])) != 1:
        fail("EXACTLY_ONE_PROJECT_SETUP_REQUIRED")
    if not levels:
        fail("LEVELS_MISSING")
    if not objects:
        fail("EMPTY_PLAN")
    for kind, obj in objects:
        i = obj.get("id")
        if not i:
            fail("OBJECT_ID_MISSING")
        if i in ids:
            fail("DUPLICATE_ID", i)
        ids[i] = (kind, obj)
        if obj.get("kind") != kind:
            fail("KIND_SECTION_MISMATCH", i)
        for key in [
            "source",
            "geometry",
            "level_ref",
            "type_ref",
            "parameters",
            "relations",
            "confidence",
            "validation_status",
            "knowledge_kind",
        ]:
            if key not in obj:
                fail("FIELD_MISSING", i, key)
        if obj.get("validation_status") != "VALIDATED":
            fail("OBJECT_NOT_VALIDATED", i)
        if obj.get("knowledge_kind") not in ["STANDARD", "PROJECT_SPECIFIC"]:
            fail("UNKNOWN_KNOWLEDGE", i)
        if obj.get("knowledge_kind") == "STANDARD" and not obj.get("standard_decision_id"):
            fail("STANDARD_DECISION_MISSING", i)
        if kind in NEED_LEVEL and obj.get("level_ref") not in levels:
            fail("LEVEL_NOT_FOUND", i)
        if kind in NEED_TYPE and obj.get("type_ref") not in types:
            fail("TYPE_NOT_FOUND", i)
        if obj.get("type_ref") in types and types[obj["type_ref"]].get("reusable") is False:
            fail("TYPE_NOT_REUSABLE", i)
        s = obj.get("source", {})
        if s.get("dwg_sha256") not in source_hashes or not s.get("handles"):
            fail("SOURCE_NOT_TRACEABLE", i)
        confidence = obj.get("confidence")
        if (
            isinstance(confidence, bool)
            or not isinstance(confidence, (int, float))
            or not math.isfinite(confidence)
            or not 0 <= confidence <= 1
        ):
            fail("INVALID_CONFIDENCE", i)
        geometry = obj.get("geometry", {})
        gkind = geometry.get("kind")
        if gkind not in ["NONE", "POINT", "LINE", "ARC", "POLYLINE", "LOOPS"]:
            fail("INVALID_GEOMETRY", i)
        if kind in NEED_LEVEL and gkind == "NONE":
            fail("MODEL_GEOMETRY_MISSING", i)
        if gkind == "POINT" and not point(geometry.get("point")):
            fail("INVALID_POINT", i)
        if gkind == "LINE":
            a, b = geometry.get("start"), geometry.get("end")
            if not point(a) or not point(b) or sum((x - y) ** 2 for x, y in zip(a, b)) < 1e-12:
                fail("INVALID_LINE", i)
        if gkind in ["POLYLINE", "LOOPS", "ARC"]:
            fail(
                "GEOMETRY_ADAPTER_NOT_IMPLEMENTED",
                i,
                "Curves/loops need dedicated pilot validation before execution.",
            )
        if kind == "DOORS" and not any(r.get("role") == "HOST" for r in obj.get("relations", [])):
            fail("DOOR_HOST_MISSING", i)
    adjacency = {i: [] for i in ids}
    for kind, obj in objects:
        for relation in obj.get("relations", []):
            target = relation.get("target_id")
            if target not in ids:
                fail("DANGLING_RELATION", obj.get("id"), str(target))
                continue
            if relation.get("role") in ["HOST", "DEPENDENCY"]:
                adjacency[obj["id"]].append(target)
            if kind == "DOORS" and relation.get("role") == "HOST" and ids[target][0] != "WALLS":
                fail("DOOR_HOST_NOT_WALL", obj["id"])
    visited = set()
    active = set()

    def visit(i):
        if i in active:
            fail("DEPENDENCY_CYCLE", i)
            return
        if i in visited:
            return
        active.add(i)
        for j in adjacency[i]:
            visit(j)
        active.remove(i)
        visited.add(i)

    for i in adjacency:
        visit(i)
    return {
        "schema_version": "1.0",
        "passes_preflight": not errors,
        "can_execute": False,
        "errors": errors,
        "object_count": len(objects),
        "executor_implemented": False,
        "notes": [
            "This gate never invokes Revit. Native geometric QA/QC and module-specific validation remain additional gates. Execution is not implemented in this phase."
        ],
    }


def point(v):
    return (
        isinstance(v, list)
        and len(v) == 3
        and all(
            isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x) for x in v
        )
    )


MAX_JSON_BYTES = 2 * 1024 * 1024
MAX_JSON_DEPTH = 40


def read(path):
    # Bound the actual read, even if the file grows after it is opened.
    with Path(path).open("rb") as stream:
        raw = stream.read(MAX_JSON_BYTES + 1)
    if len(raw) > MAX_JSON_BYTES:
        raise ValueError("JSON file exceeds the size limit.")
    text = raw.decode("utf-8-sig")
    depth = 0
    in_string = False
    escaped = False
    for char in text:
        if in_string:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == '"':
                in_string = False
        elif char == '"':
            in_string = True
        elif char in "[{":
            depth += 1
            if depth > MAX_JSON_DEPTH:
                raise ValueError("JSON nesting exceeds the depth limit.")
        elif char in "]}":
            depth -= 1

    def unique_pairs(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError("Duplicate JSON key.")
            result[key] = value
        return result

    def reject_constant(_):
        raise ValueError("Non-finite JSON number.")

    return json.loads(text, object_pairs_hook=unique_pairs, parse_constant=reject_constant)


def main():
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("propose")
    p.add_argument("--analysis", required=True)
    p.add_argument("--mapping", required=True)
    p.add_argument("--catalog", required=True)
    p.add_argument("--out", required=True)
    p = sub.add_parser("validate")
    p.add_argument("--plan", required=True)
    p.add_argument("--catalog", required=True)
    p.add_argument("--out", required=True)
    args = parser.parse_args()
    destination = Path(args.out)
    if destination.suffix.lower() != ".json":
        parser.error("Output must be JSON.")
    try:
        result = (
            propose(read(args.analysis), read(args.mapping), read(args.catalog))
            if args.command == "propose"
            else validate_plan(read(args.plan), read(args.catalog))
        )
        serialized = json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False)
        with destination.open("x", encoding="utf-8") as stream:
            stream.write(serialized)
    except (OSError, UnicodeError, ValueError, TypeError, KeyError, OverflowError, RecursionError):
        parser.exit(
            1,
            "Error: invalid input, limit exceeded, or file operation failed. Check any output file before use.\n",
        )
    print("Saved", destination)
    return 2 if args.command == "validate" and not result["passes_preflight"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
