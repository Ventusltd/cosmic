# Explore Code

The open code behind GlobalGrid2050, explained in plain English and readable by people and AI agents.
Published at `/explore-code/` of this repository's Pages site (intended address
`https://code.globalgrid2050.com/explore-code/`).

`build.py` is the method; its docstring is the law. In short: every public Ventusltd repository is
read at HEAD; each code blob is kept once, and only the newest of each timestamped family; files
are grouped into topics and cut into sections of 350 to 700 lines (about 2,000 pages). Every page
carries its code as plain text, so Gemini and other agents can read it with no script. Every file
gets a VEDIC statement (Application, Capability, Uses, Used by, Produces, Cannot conclude, Evidence,
State) and is keyed `repo@commit path:from-to` with its blob SHA. Links are computed: breadcrumbs,
previous/next, imports and imported-by, words, topics and repositories. `search.html` runs DuckDB
in the browser over `data/code.parquet`.

Nothing generated is committed. `.github/workflows/explore-code.yml` clones the public
repositories on GitHub's machine, runs `build.py`, and publishes this repository's own files plus
`explore-code/` to Pages as one artifact, on every push, daily at 03:41 UTC, and on demand.

Run locally:

    pip install duckdb pyarrow
    python tools/explore/build.py --src CLONES --out _site/explore-code --kuiper-tools ../kuiper-belt/tools

One-time settings (repository admin):

    gh api -X PUT repos/Ventusltd/cosmic/pages -f build_type=workflow
    gh api -X PUT repos/Ventusltd/cosmic/pages -f cname=code.globalgrid2050.com   # after the DNS record exists

DNS: a CNAME record `code` → `ventusltd.github.io`.
