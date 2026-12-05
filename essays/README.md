# Essays: human-written context for Explore Code (Tier 1)

Explore Code (`tools/explore/build.py`) puts context at the top of each page, in this order:

1. **Essays written by people** (this folder). Shown first, as written, labelled "Written by people"
   (`essay_status: human`). The generator never writes or changes these files.
2. **README context**: the opening summary of the nearest README above the code (`readme_derived`).
3. **Evidence from the code**: "What it achieves" and "Why it matters", built from the file's own
   comment, the names it defines and the files that use it (`auto`).

When a page has no essay, it falls back to 2 and 3. There are no essays yet; add them as they are written.

## Where a file goes

Paths follow the repository and folder the essay is about, not line numbers, so essays survive rebuilds:

| File | Shown on |
|---|---|
| `essays/<repo>/index.md` | the repository page `repos/<repo>.html` |
| `essays/<repo>/<folder path>.md` | section pages holding files in that folder or below it (the nearest folder essay wins) |
| `essays/<repo>/<file path>.essay.md` | section pages holding that one file |

Examples: `essays/132kV/ohl.md` covers `132kV/ohl/...`; `essays/gridatlas/atlas/modules/geo.js.essay.md`
covers one file. A folder essay is shown in full on the first section that holds its files; later
sections link to it. This README and any other file at the top level of `essays/` is never shown.

## Format

Markdown, with optional front matter for the title (otherwise the first `# heading`):

```markdown
---
title: Why the 132kV overhead line coordinates matter
---
# Why the 132kV overhead line coordinates matter

A paragraph in plain English: what the application achieves, for whom, and why.

- Lists, **bold**, *italic*, `code`, fenced code blocks and https:// links are rendered.
```

Only headings, paragraphs, lists, links (http, https, mailto), inline code and fenced code are rendered;
anything else is shown as text. Write about what the code does and why it matters; facts and figures
should be ones the author stands behind, because the page shows them as written by people.
