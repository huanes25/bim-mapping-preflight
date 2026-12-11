"""Strict local validator for the exact keyword subset in BIM_BUILD_PLAN_SCHEMA.
Not a general implementation of JSON Schema. Unknown validation keywords fail closed.
Can be replaced by a full Draft 2020-12 validator without changing the contract.
"""

import math
import re

KEYWORDS = {
    "$schema",
    "$id",
    "$defs",
    "$ref",
    "title",
    "description",
    "type",
    "required",
    "properties",
    "additionalProperties",
    "items",
    "minItems",
    "maxItems",
    "minLength",
    "pattern",
    "enum",
    "const",
    "minimum",
    "maximum",
    "exclusiveMinimum",
    "allOf",
    "oneOf",
    "if",
    "then",
}


def check(value, schema, root=None, path="$"):
    root = root or schema
    errors = []
    unknown = set(schema) - KEYWORDS
    if unknown:
        return [f"{path}: unsupported schema keywords {sorted(unknown)}"]
    if "$ref" in schema:
        ref = schema["$ref"]
        if not ref.startswith("#/"):
            return [f"{path}: external refs prohibited"]
        target = root
        for k in ref[2:].split("/"):
            target = target[k.replace("~1", "/").replace("~0", "~")]
        errors += check(value, target, root, path)

    def matches(t):
        return {
            "null": value is None,
            "object": isinstance(value, dict),
            "array": isinstance(value, list),
            "string": isinstance(value, str),
            "boolean": isinstance(value, bool),
            "number": isinstance(value, (int, float))
            and not isinstance(value, bool)
            and math.isfinite(value),
            "integer": isinstance(value, int) and not isinstance(value, bool),
        }.get(t, False)

    if "type" in schema:
        ts = schema["type"] if isinstance(schema["type"], list) else [schema["type"]]
        if not any(matches(t) for t in ts):
            return errors + [f"{path}: expected type {ts}"]
    if "enum" in schema and value not in schema["enum"]:
        errors.append(f"{path}: value outside enum")
    if "const" in schema and value != schema["const"]:
        errors.append(f"{path}: expected const {schema['const']}")
    if isinstance(value, dict):
        for k in schema.get("required", []):
            if k not in value:
                errors.append(f"{path}: missing {k}")
        props = schema.get("properties", {})
        for k, v in value.items():
            if k in props:
                errors += check(v, props[k], root, path + "." + k)
            elif schema.get("additionalProperties") is False:
                errors.append(f"{path}: unexpected property {k}")
    if isinstance(value, list):
        for key, compare in [
            ("minItems", lambda n: len(value) < n),
            ("maxItems", lambda n: len(value) > n),
        ]:
            if key in schema and compare(schema[key]):
                errors.append(f"{path}: {key} violated")
        if "items" in schema:
            for i, v in enumerate(value):
                errors += check(v, schema["items"], root, f"{path}[{i}]")
    if isinstance(value, str):
        if len(value) < schema.get("minLength", 0):
            errors.append(f"{path}: string too short")
        if "pattern" in schema and not re.search(schema["pattern"], value):
            errors.append(f"{path}: pattern mismatch")
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        if not math.isfinite(value):
            errors.append(f"{path}: nonfinite number")
        for key, compare in [
            ("minimum", lambda n: value < n),
            ("maximum", lambda n: value > n),
            ("exclusiveMinimum", lambda n: value <= n),
        ]:
            if key in schema and compare(schema[key]):
                errors.append(f"{path}: {key} violated")
    for sub in schema.get("allOf", []):
        errors += check(value, sub, root, path)
    if "oneOf" in schema and sum(not check(value, s, root, path) for s in schema["oneOf"]) != 1:
        errors.append(f"{path}: expected exactly one schema match")
    if "if" in schema and not check(value, schema["if"], root, path):
        errors += check(value, schema.get("then", {}), root, path)
    return errors
