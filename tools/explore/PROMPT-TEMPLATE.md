# Optional: offline prompt for drafting Tier-1 essays

**Optional and manual. Not used by CI or by `build.py`.** The build never calls a language model. This template
is for a person who wants to draft a Tier-1 essay (see `essays/README.md`) with an LLM of their choice, offline,
from the evidence the build already publishes. The draft goes to `essays/<repo>/...` only after a person has
reviewed and corrected it; on the next build it is shown as "Written by people" (`essay_status: human`). Until a
person has checked it, it is not an essay.

## Evidence to paste

For one file, folder or repository, collect from the live site (or a local build):

1. Its block from the matching text shard (`llms-<topic>.txt` or `llms-repo-<repo>.txt`): title, synopsis,
   What it achieves (with provenance), the four-part block, signatures, VEDIC, domain_stage, commercial_user,
   canonical_status, data_contracts, edges, and the GitHub commit URL.
2. The nearest README paragraph ("Environment and domain context" on the section page).
3. The code itself (the section page or the GitHub URL at the stated lines).
4. The titles and published addresses of the files that use it ("Used by" on the section page).

## Prompt

```text
You are drafting a short essay about one part of the GlobalGrid2050 code estate for a human editor to review.
Use ONLY the evidence below. Do not add facts, figures, users, customers, data sources, standards or
performance claims that are not in the evidence. Where the evidence does not say something, write
"The evidence does not say" rather than guessing.

Ventus Ltd's stated purpose (quote, do not extend): <paste the "Domain and commercial mission" block from llms.txt>

Write, in plain British English, under 300 words:
1. What it does (technical operation, from the code and signatures).
2. Why it exists in the grid workflow (only from domain_stage, the README sentence and the mission block).
3. Inputs and outputs (only from data_contracts and the code: files, APIs, coordinate systems, voltage levels).
4. Downstream impact (only the pages, tools and workflows named under "Used by" / "Downstream impact").
End with a list of the exact evidence lines you relied on (GitHub URLs with line numbers).

Evidence:
<paste items 1-4>
```

## Review checklist (for the person, before saving to `essays/`)

- Every sentence traces to a pasted line or a GitHub URL; delete anything that does not.
- No new numbers, users, customers, standards or claims of correctness or live use.
- Mission wording is Ventus Ltd's own, attributed, not extended.
- Save as `essays/<repo>/<file path>.essay.md` (one file), `essays/<repo>/<folder>.md` (a folder) or
  `essays/<repo>/index.md` (a repository), with optional front matter `title:`.
