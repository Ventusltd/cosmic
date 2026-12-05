# Essays: human-written context for Explore Code (Tier 1)

Explore Code (`tools/explore/build.py`) puts context at the top of each page, in this order:

1. **Essays written by people** (this folder). Shown first, as written, labelled "Written by people"
   (`essay_status: human`). The generator never writes or changes these files.
2. **README context**: the opening summary of the nearest README above the code (`readme_derived`).
3. **Evidence from the code**: "What it achieves" and "Why it matters", built from the file's own
   comment, the names it defines and the files that use it (`auto`).

When a page has no essay, it falls back to 2 and 3. No essay has been approved yet; add them as they are written.

## Drafts awaiting approval (`essays/drafts/`)

`essays/drafts/<repo>.md` holds one AI-assisted draft paragraph per core production engine (`CORE_REPOS` in
`tools/explore/build.py`), built only from evidence the build already has (README paragraphs, homepage launch links,
synopses, journeys) and listing that evidence under `sources:` in its front matter. Drafts are **never published**:
`build.py` skips the `drafts/` folder, and any essay whose front matter `status:` begins with `draft`, wherever it is.
Only approved essays count as "Written by people".

To approve a draft:

1. Read it against its `sources:` and edit it until you stand behind every sentence (it will be shown as written by
   people).
2. Move it to `essays/<repo>/index.md` (the repository page; see the table below), or split it into folder or file
   essays at the paths below.
3. Delete the `status: draft …` line, or change it to e.g. `status: approved`. Keep `title:`; `sources:` may stay.
4. Push; the next build shows it at the top of the repository page as "Written by people".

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
