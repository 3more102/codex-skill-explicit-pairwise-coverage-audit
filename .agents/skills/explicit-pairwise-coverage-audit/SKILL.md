---
name: explicit-pairwise-coverage-audit
description: Audit supplied finite test rows against explicitly declared required and forbidden factor-level pairs, with exact coverage witnesses and optional claims. Use for pairwise combinatorial testing evidence; not full Cartesian matrix generation, inference of constraints, test execution, or proof of higher-order coverage.
---

# Explicit pairwise coverage audit

Read [schema and coverage semantics](references/schema.md). Obtain explicit factors and levels, required pairs, forbidden pairs and actual observed rows. Do not infer required or prohibited pairs from absent tests, generate missing rows, or treat all possible combinations as required.

Run `python3 scripts/audit.py /absolute/path/to/evidence.json` from the skill folder. Report covered and missing required pairs, observed forbidden combinations with row IDs, unclassified observed pairs and claim discrepancies. Distinguish a malformed evidence record (INVALID), demonstrated coverage/constraint failure (FAIL), incomplete claims or observations (REVIEW), and PASS.

Coverage here means pair occurrence in admitted rows, not test outcomes, higher-order interactions, implementation correctness, actual test execution, or validation of inferred exclusions. Repeated rows are allowed as observations but do not increase distinct pair coverage.
