#!/usr/bin/env python3
"""Independent Explore Code agent audit — read-only, commit-pinned.

Input: extracted GitHub Pages artifact root (directory containing explore-code/).
Example:
  gh run download 47572797603 -R Ventusltd/cosmic -n github-pages -D /tmp/ec-zip
  mkdir -p /tmp/ec-site
  tar -xf /tmp/ec-zip/artifact.tar -C /tmp/ec-site
  python independent_agent_source_audit.py /tmp/ec-site

Requires: pip install beautifulsoup4 lxml
Does not modify deployment, generated pages, GitHub refs, or production.
"""
import hashlib
import json
import re
import sys
from collections import defaultdict
from functools import lru_cache
from pathlib import Path
from urllib.parse import unquote, urljoin, urlparse

from bs4 import BeautifulSoup

root = Path(sys.argv[1]).resolve()
site = root / "explore-code"
graph = json.loads((site / "build_graph.json").read_text())
base = "https://agent-artifact.local/explore-code/"
repo_shas = {r["repo"]: r["commit"] for r in graph["repos"]}
by_section = defaultdict(list)
for f in graph["files"]:
    by_section[f["section"]].append(f)

paths = {str(p.relative_to(root)) for p in root.rglob("*") if p.is_file()}
seen_links, fragment_checks, errors = set(), [], []
count = {"sections": 0, "file_anchors": 0, "pinned_source_links": 0,
         "internal_links": 0, "fragment_links": 0}

for section in graph["sections"]:
    rel = section["url"]
    page = site / rel
    if not page.is_file():
        errors.append(["missing-section", rel])
        continue
    count["sections"] += 1
    soup = BeautifulSoup(page.read_text(errors="replace"), "lxml")
    for f in by_section.get(section["section"], []):
        anchor = soup.find(id="f" + str(f["block"]))
        if anchor is None:
            errors.append(["missing-file-anchor", rel, f["path"]])
            continue
        count["file_anchors"] += 1
        heading = anchor.find("h2")
        if not heading or heading.get_text(" ", strip=True) != f["title"]:
            errors.append(["title-mismatch", rel, f["path"]])
        prefix = ("https://github.com/Ventusltd/" + f["repo"]
                  + "/blob/" + repo_shas[f["repo"]] + "/")
        if any(a.get("href", "").startswith(prefix) and "#L" in a["href"]
               for a in anchor.select("a[href]")):
            count["pinned_source_links"] += 1
        else:
            errors.append(["unpinned-source-link", rel, f["path"]])

    for a in soup.select("a[href]"):
        href = a["href"]
        if href.startswith(("http:", "https:", "mailto:", "tel:", "javascript:", "data:", "//")):
            continue
        if (rel, href) in seen_links:
            continue
        seen_links.add((rel, href))
        dest = urlparse(urljoin(base + rel, href))
        if dest.hostname != "agent-artifact.local":
            continue
        target = unquote(dest.path).lstrip("/")
        if target.endswith("/"):
            target += "index.html"
        count["internal_links"] += 1
        if target not in paths:
            errors.append(["missing-target", rel, href])
        elif dest.fragment and re.fullmatch(r"f\d+", dest.fragment):
            fragment_checks.append((rel, href, target, dest.fragment))

@lru_cache(maxsize=3500)
def file_ids(path):
    return set(re.findall(r"""id=["'](f\d+)["']""", (root / path).read_text(errors="replace")))

for rel, href, target, fragment in fragment_checks:
    count["fragment_links"] += 1
    if fragment not in file_ids(target):
        errors.append(["missing-fragment", rel, href])

# Independent byte-level proof of exposed source. These three short source
# files fit in a single <pre>, so reconstruct their actual Git blob SHA.
# The source files are pinned to their upstream commits, not current main.
known = [
    ("s/0056.html", "f2", "16f6bd9326da4b37595e2387875688de764ea254"),
    ("s/0076.html", "f3", "b259ebb910fe62011ed44bfa5520011c127330ec"),
    ("s/0080.html", "f3", "756f021a0b4740dcf69d6d7a7ab23a099959ca23"),
]
hash_results = []
for rel, anchor_id, expected in known:
    soup = BeautifulSoup((site / rel).read_text(), "lxml")
    code = soup.select_one("#" + anchor_id + " pre code")
    if code is None:
        errors.append(["missing-source-preview", rel, anchor_id])
        continue
    # HTML pre/code removes the source's final newline in this site cut.
    content = (code.get_text() + "\n").encode()
    sha = hashlib.sha1(b"blob " + str(len(content)).encode()
                       + b"\0" + content).hexdigest()
    hash_results.append({"path": rel + "#" + anchor_id, "actual": sha,
                         "expected": expected, "match": sha == expected})
    if sha != expected:
        errors.append(["source-byte-mismatch", rel, sha, expected])

report = {
    "method": "Read-only independent static audit of exact GitHub Pages artifact",
    "graph_cut": graph["cut"],
    "graph": {"repos": len(graph["repos"]), "files": len(graph["files"]),
              "sections": len(graph["sections"]), "edges": len(graph["edges"])},
    "html_pages": sum(p.suffix == ".html" for p in site.rglob("*.html")),
    "checked": count,
    "source_blob_hash_checks": hash_results,
    "error_count": len(errors),
    "errors_first_30": errors[:30],
    "limits": ["External GitHub links were checked structurally, not opened",
               "Not a live-network or browser-runtime test",
               "No claim of correctness of AI-generated explanations"]
}
print(json.dumps(report, indent=2))
sys.exit(1 if errors else 0)
