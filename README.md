# Codex explicit pairwise coverage audit

Original offline skill for pair coverage of supplied finite test rows against explicitly declared required/forbidden pairs. It does not generate a test matrix or execute tests.

## Run (POSIX, Python 3)

```sh
git clone https://github.com/3more102/codex-skill-explicit-pairwise-coverage-audit.git
cd codex-skill-explicit-pairwise-coverage-audit
python3 .agents/skills/explicit-pairwise-coverage-audit/scripts/audit.py examples/pass.json
PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s tests -v
```

See [schema and limits](.agents/skills/explicit-pairwise-coverage-audit/references/schema.md). Synthetic examples; 0 PASS, 1 FAIL, 2 REVIEW, 3 INVALID.

## Install for a local Codex repository

From the clone directory, choose the target skill location. Do not replace an existing skill.

```sh
DEST=/absolute/path/to/your/repository/.agents/skills
mkdir -p "$DEST"
test ! -e "$DEST/explicit-pairwise-coverage-audit" && test ! -L "$DEST/explicit-pairwise-coverage-audit" && cp -R .agents/skills/explicit-pairwise-coverage-audit "$DEST/"
```

Ask Codex to use `$explicit-pairwise-coverage-audit` on admitted local evidence. No live agent invocation, test execution, or higher-order correctness claim.
