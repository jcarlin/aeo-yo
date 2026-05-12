# Diagram sources

Standalone Mermaid (`.mmd`) source for every diagram embedded in `docs/*.md`. Edit here; copy back into the parent doc.

| File | Embedded in |
|---|---|
| `01-pipeline.mmd` | `ARCHITECTURE.md` §1 · also embedded in `README.md` as the hero |
| `02-module-map.mmd` | `ARCHITECTURE.md` §2 |
| `03-data-flow.mmd` | `ARCHITECTURE.md` §3 |
| `04-audit-rubric.mmd` | `ARCHITECTURE.md` §4 |
| `05-llm-normalization.mmd` | `ARCHITECTURE.md` §5 |
| `06-invariants.mmd` | `ARCHITECTURE.md` §6 |
| `07-agency-motion.mmd` | `AGENCY-NARRATIVE.md` |
| `08-phase-state.mmd` | `ROADMAP.md` |
| `09-gantt.mmd` | `ROADMAP.md` |

## Render locally

```bash
# requires: npm i -g @mermaid-js/mermaid-cli
mmdc -i docs/diagrams/01-pipeline.mmd -o /tmp/pipeline.svg
```

GitHub and most IDEs (VS Code with the Mermaid extension, IntelliJ, Cursor) render Mermaid in Markdown automatically. No build step needed for normal viewing.
