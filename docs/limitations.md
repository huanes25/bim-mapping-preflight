# Limitations and safety

- Experimental contract and implementation; no industry-standard IFC/IDS compatibility or Autodesk product integration.
- Synthetic fixtures only; no independent external users or production validation.
- A SHA-256 field and approval strings are assertions, not cryptographic proof of source or identity. No file is hashed or identity authenticated.
- `AUTO` is a mapping label only. No output authorizes construction, automation or design. `can_execute` and `can_build` stay false.
- The CLI enforces file size, nesting and item limits; do not treat these checks as a security sandbox or process untrusted data in a privileged process. JSON reports can reproduce identifiers from inputs, so review reports before sharing.
- Schema and semantic checks are partial. Geometry, classification, unit conversion, model quality, code compliance and parameter meaning need domain review.
- CLI validation returns code 2 after writing a failed preflight report. Inspect report flags; a successful `propose` run does not mean every mapping is approved. Existing output files are never overwritten.
- The owner confirmed publication rights for the inherited files and authorized MIT subject to provenance review. No release has been approved.
