# Architecture

`propose` consumes JSON analysis, explicit mapping rules and a catalog. Rules match exact layer and entity kind; ambiguous or unsupported mappings are flagged for review. It checks presence and consistency of declared source hash, human approval, unit and transform assertions and a limited geometry rule. These assertions are supplied by the caller; the tool does not independently verify the DWG, the person, the transformation or the geometry.

`validate` checks a custom JSON schema subset and selected plan consistency rules including IDs, references, dependencies, units, source traceability and a 3×3 determinant. It returns structured JSON. Only point and straight line checks are supported; other geometries are not implemented. Parameters are structurally represented but their semantics and compliance are not verified. The built-in schema evaluator supports only the keywords used by the bundled contract and is not a general JSON Schema implementation.

Both commands are local, require no service and use only the Python standard library. Inputs are untrusted: execute in a restricted environment and review limitations. No model writes or execution are implemented.
