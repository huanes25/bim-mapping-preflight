# Input contract (alpha)

All inputs are UTF-8 JSON, optionally with a UTF-8 BOM. Each file is limited to 2 MiB and 40 nested arrays/objects. Duplicate JSON keys and NaN/Infinity are rejected. Each inventory, rules list, catalog and plan are limited to 500 entities/rules/catalog objects/plan objects respectively. No wildcard inference occurs. Size, depth and item checks reduce resource risks but do not provide a sandbox.

## `propose`

- `--analysis`: an object with `status`, boolean `complete`, `source.sha256`, `units.name`, and an `entities` array. Each entity can include `handle`, `layer`, `kind`, and a `geometry` object (e.g. `block_name` for INSERT).
- `--catalog`: an object with an `objects` array. Every entry needs a unique nonempty string `catalog_id`; `reusable: false` disqualifies a target.
- `--mapping`: an object with `context` and `rules`. Each rule needs a unique string `id`, boolean `enabled`, `match` with exact `layer` and `kind`, a `target` with catalog ID, `geometry_rule`, `knowledge_kind`, numeric `confidence`, and declared `approval`. The context carries `source_sha256` and actual booleans `units_validated` and `transform_validated`. Approval includes `approved_by`, `decision_id`, and `source_sha256`. These are declarations, not authenticated facts.
- See `examples/analysis.json`, `mapping.json` and `catalog.json` for a complete, syntactically valid synthetic case. Missing or unverified facts generally lead to `REVIEW` or `UNKNOWN`; invalid structures are rejected.

## `validate`

- `--plan` uses the bundled `src/openbim_preflight/plan.schema.json`; `examples/draft-plan.json` supplies the complete empty draft structure. A passing plan needs declared approval, project setup, levels, valid source and coordinate context, and consistent object IDs and references. Schema validation and semantic checks cover only a subset of model requirements.
- `--catalog` has the same unique-ID format above. Duplicate plan IDs are reported in the preflight report; duplicate catalog or rule IDs are rejected.

## Outputs and trust

Both commands require a new `.json` output path; they do not overwrite. Invalid input returns code 1; failed preflight writes its report and returns 2. A failed output write may leave a partial file: delete it before retrying. Output may repeat identifiers supplied by the caller: review reports before sharing. Reports always set `can_build` or `can_execute` to false.
