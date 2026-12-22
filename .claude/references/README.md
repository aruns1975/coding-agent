# Engineering Standards — References

Small, single-concept standards documents that skills and agents load **on demand**.
Never load a whole language folder. Load the language `INDEX.md`, pick the docs the task
needs, and load only those.

## Layout

```
.claude/references/
├── README.md                     ← you are here (loading protocol)
├── _templates/
│   └── standard-doc-template.md  ← shape every standards doc must follow
├── java25/                       ← Java 25 + Spring Boot 4 + Maven
│   ├── INDEX.md                  ← router: task → docs
│   └── *.md                      ← one concept per file
├── python/                       ← Python 3.13 + FastAPI + uv
│   ├── INDEX.md
│   └── *.md
└── common/                       ← language-independent; linked from both INDEX files
    ├── helm-deployment.md        ← packaging/deployment (Helm values, Argo CD)
    ├── database-schema.md        ← packaging/sql (Liquibase, roles, grants)
    ├── local-development.md      ← local/ Compose infra, .env/.env_secret, scripts/
    ├── integration-testing.md    ← integration-tests/ standalone Cucumber + Gherkin project
    └── templates/
        ├── deployment/           ← copy-ready Helm value files, Argo CD Application, validate.sh
        ├── sql/                  ← copy-ready Liquibase changelogs and per-object SQL files
        ├── local/                ← docker-compose, .env templates, app/infra scripts
        └── integration-tests/    ← standalone Cucumber JVM project (pom, suite, support, steps, example feature)
```

## Loading protocol (for skills and agents)

1. Detect the language of the target repo (`pom.xml` → `java25`, `pyproject.toml` → `python`).
2. Read `.claude/references/<lang>/INDEX.md` only. It is under ~60 lines.
3. Match the task against the **Task → Docs** table in the index. Load at most what the row lists.
4. Always-load docs are marked `always` in the index. Keep that set small.
5. When reviewing, cite rule IDs (e.g. `J-ERR-03`, `PY-CFG-02`) rather than paraphrasing.
6. If a topic has no doc, say so explicitly and label anything you apply as
   "community convention — not a recorded standard".

## Document contract

Every standards doc:

- Covers **one** concept. If it needs a second `##` level topic, split it.
- Stays short: target ≤ 200 lines, so loading it is cheap.
- Starts with YAML front matter (`id`, `title`, `load_when`, `related`).
- Has numbered rules with stable IDs, using **MUST / SHOULD / MUST NOT** wording.
- Shows ✅ / ❌ examples for the rules most often broken.
- Ends with a copy-paste **Template** and a **Review checklist**.

See [_templates/standard-doc-template.md](_templates/standard-doc-template.md).

## Rule ID prefixes

| Prefix | Language | Prefix | Language |
|---|---|---|---|
| `J-` | Java 25 | `PY-` | Python |
| `C-` | Common (any language) | | |

The second segment is the doc's short code (e.g. `J-CONC-04` = Java concurrency, rule 4).
Rule IDs are never renumbered; retire a rule by marking it `(retired)`.

## Adding or changing a standard

1. Copy the template into the right language folder.
2. Pick a new short code and add the doc to the language `INDEX.md` (both tables).
3. Keep examples compilable/runnable against the versions pinned in the index.
4. Commit with the ticket ID, e.g. `ABC-1111: Add java25 caching standard`.
