# BIM Mapping Preflight

**Experimental alpha — not production software.** This offline Python utility checks declared mapping rules against a JSON inventory and performs limited preflight checks on a proposed BIM plan. It provides a repeatable review report before a separate, human-controlled modeling workflow.

It does **not** read CAD, Revit, IFC or IDS files; create or change models; authenticate reviewers; verify declared source hashes; or validate building design. It uses a project-specific JSON contract, not a BIM standard.

```mermaid
flowchart LR
  A[Synthetic or supplied JSON inventory] --> C[Offline preflight]
  B[Declared mapping and catalog] --> C
  C --> D[JSON report for human review]
  E[Proposed plan JSON] --> C
```

## Install

Python 3.10 or later. Create and activate a virtual environment, then from this directory:

```sh
python -m pip install .
```

Runtime uses only Python's standard library. Installation builds a wheel using setuptools, which may need network access. The alpha has been tested locally with Python 3.13 on Windows; other versions await CI.

## Quick start

The inputs in `examples/` are entirely synthetic. From the repository root:

```sh
bim-preflight propose --analysis examples/analysis.json --mapping examples/mapping.json --catalog examples/catalog.json --out proposal.json
bim-preflight validate --plan examples/draft-plan.json --catalog examples/catalog.json --out plan-report.json
```

The first report includes a proposal with `classification: "AUTO"` and `can_build: false`. AUTO means only that the supplied declarations satisfy a narrow rule; it is not authority to create a model. The second example is intentionally a draft: its report has `passes_preflight: false`, `can_execute: false`, and the command returns exit code 2. See the complete expected reports in `examples/`. Existing output files are never overwritten.

CLI exit codes: 0 for a written proposal or passing preflight; 2 for a written report with a failed plan preflight; 1 for input/IO failures. Argument parsing also uses 2. Inspect report contents; an exit code alone is not an approval.

See the [input contract](docs/input-contract.md), [architecture](docs/architecture.md), [limitations](docs/limitations.md), [contributing guide](CONTRIBUTING.md), and [security policy](SECURITY.md).

## Tests

```sh
python -m unittest discover -s tests -v
```

MIT licensed. Feedback and reproducible examples should contain no client data, credentials or personal information.
