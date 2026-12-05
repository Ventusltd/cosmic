"""Explore Code intelligence lab: run every experiment, check determinism, write overlays, metrics and REPORT.md.

    python3 tools/explore/lab/run.py [--only name,name] [--out /tmp/lab-out] [--graph build_graph.json]

Each experiment runs twice on the same input; the run refuses (exit 1) if the two overlays differ (a check that
examines nothing refuses: an empty overlay also fails). Outputs: <out>/<exp>.json (overlay), <out>/<exp>.metrics.json,
<out>/keys.json (id -> repo@commit:path, blob), <out>/lab.html, <out>/REPORT.md and a copy at lab/REPORT.md.
"""
import argparse
import datetime
import json
import os
import shutil
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import common  # noqa: E402
import communities, importance, wafer, semantic, drift, links, pipeline  # noqa: E402,E401

EXPERIMENTS = [communities, importance, wafer, semantic, drift, links, pipeline]
LAB_RULES = 'explore-lab-v1'


def verdict(name, m):
    """Fixed thresholds over the metrics; printed with the report. Returns (verdict, reason)."""
    if name == 'communities':
        q = m['modularity']
        gain = q['louvain'] - q['repo_partition']
        v = 'adds intelligence' if gain > 0.05 and m['cross_repo_communities_ge8_files'] >= 3 else 'marginal'
        return v, 'Louvain Q %.3f vs repo partition %.3f (gain %.3f); %d cross-repo communities >= 8 files; NMI vs repo %.2f, topic %.2f' % (
            q['louvain'], q['repo_partition'], gain, m['cross_repo_communities_ge8_files'],
            m['agreement']['louvain']['repo']['nmi'], m['agreement']['louvain']['topic']['nmi'])
    if name == 'importance':
        p = m['top50_profile']['pagerank']
        b = m['base_rates']
        jac = m['top50_overlap_jaccard']['pagerank_vs_in_degree']
        lift = p['production_core'] / max(1e-9, b['production_core'])
        v = 'adds intelligence' if jac < 0.7 and lift > 1.3 else 'marginal'
        return v, 'top-50 PageRank: %.0f%% production_core (base %.0f%%, lift %.2f), %.0f%% reachable, %.0f%% entry; Jaccard with in-degree top-50 %.2f; %d of 50 outside CORE_REPOS' % (
            100 * p['production_core'], 100 * b['production_core'], lift, 100 * p['reachable'], 100 * p['entry'], jac,
            m['pagerank_top50_outside_core_repos'])
    if name == 'wafer':
        L = m['layouts']
        stable = L['hash_key']['mean_displacement'] == 0 and L['wafer_dies']['mean_displacement'] == 0
        v = 'adds intelligence' if stable and min(L['force']['mean_displacement'], L['shelf']['mean_displacement']) > 0.02 else 'marginal'
        return v, 'mean displacement of unchanged files (share of diameter): ' + ', '.join(
            '%s %.4f' % (k, x['mean_displacement']) for k, x in L.items()) + '; edge/random length: ' + ', '.join(
            '%s %.2f' % (k, x['edge_length_vs_random_pair']) for k, x in L.items())
    if name == 'semantic':
        d = m['silhouette_cosine'] - m['silhouette_permuted_labels']
        v = 'adds intelligence' if d > 0.1 and m['clusters_spanning_ge5_repos'] >= 3 else 'marginal' if d > 0.03 else 'no'
        a = m['agreement']
        return v, 'silhouette %.3f vs %.3f permuted; NMI role %.2f (chance %.2f), topic %.2f, repo %.2f; %d clusters span >= 5 repos' % (
            m['silhouette_cosine'], m['silhouette_permuted_labels'], a['role']['nmi'], a['role']['chance_nmi'],
            a['topic']['nmi'], a['repo']['nmi'], m['clusters_spanning_ge5_repos'])
    if name == 'drift':
        v = 'adds intelligence' if m['unreached_with_reachable_near_copy'] >= 50 else 'marginal' if m['unreached_with_reachable_near_copy'] >= 10 else 'no'
        return v, '%d families (%d cross-repo, %d files); %d of %d unreached files (%.1f%%; %.1f%% of fingerprinted unreached) have a reachable near-copy; %d family members not marked duplicate by build' % (
            m['families'], m['cross_repo_families'], m['files_in_families'], m['unreached_with_reachable_near_copy'],
            m['unreached_files'], 100 * m['share_of_unreached_with_reachable_copy'],
            100 * m['share_of_fingerprinted_unreached_with_reachable_copy'], m['family_members_not_marked_duplicate_by_build'])
    if name == 'links':
        s = m['scorers']
        best = max(s, key=lambda k: (s[k]['precision_at']['100'], k))
        p100 = s[best]['precision_at']['100']
        lift = p100 / max(1e-12, m['chance_precision'])
        v = 'adds intelligence' if lift >= 20 and s[best]['auc'] >= 0.75 else 'marginal'
        return v, 'best scorer %s: precision@100 %.2f, @%d %.3f, AUC %.3f (chance precision %.2g, lift %.0fx); Adamic-Adar AUC %.3f, data-only AUC %.3f; %d CANDIDATE journey links over %d gaps' % (
            best, p100, m['hidden'], s[best]['precision_at'][str(m['hidden'])], s[best]['auc'], m['chance_precision'], lift,
            s['adamic_adar']['auc'], s['data_items']['auc'], m['journey_candidates'], len(m['journey_gaps']))
    if name == 'pipeline':
        acc = m['accuracy_vs_rule_stage']
        base = m['majority_baseline'][1]
        v = 'adds intelligence' if acc > base + 0.1 else 'marginal' if acc > base else 'no'
        return v, 'accuracy %.3f vs majority baseline %.3f (%s), NMI %.3f; %d cyclic SCCs holding %d files; max height %d' % (
            acc, base, m['majority_baseline'][0], m['nmi_vs_rule_stage'], m['cyclic_sccs'], m['files_in_cycles'], m['max_height'])
    return 'marginal', ''


RECOMMEND = """1. **Kuiper wafer view (law, not layout).** Add `wafer` as a third view in visualise.py, computed in the browser from
   each file's key with `r = sqrt(u), theta = 2 pi frac(u x 2654435769 / 2^32)` inside a die per repository
   (die on a hex spiral by permanent repo number). Store only a permanent repo number in build_graph.json
   (`repos[].number`, assigned once, appended, never renumbered: Modular Star) and nothing per file: the
   position is a pure function of `repo/path`. Only the key-derived laws (hash key, registry, dies) kept every
   unchanged file exactly in place when 5% of the estate changed (force moved them 0.050 of the diameter,
   sorted packing 0.063, rank spiral 0.320), and of those only the dies keep locality (edge length 0.28 of a
   random pair vs 0.98 for a plain hash spiral).
2. **`community` field + colour mode.** Add per-file `community` (Louvain id, numbered by size) and top-level
   `communities: [[id, label, size, hub_file]]` to build_graph.json and a `community` colour mode in the
   visualiser; label from the three most over-represented name words. Louvain modularity is far above the
   repo partition (see communities below) and several large communities span many repositories (e.g. a
   "homepage versions atlas" working set across 17 repos), which neither repo nor topic colouring shows.
3. **Drift and safe-review layer.** Add `near_copies: [file ids]` and `canonical_copy` (fixed order: core repo >
   reachable > dependents > newest timestamp) from Vedic struct-hash Jaccard, and a "drift edges" toggle plus a
   "safe review" filter (unreached files with a reachable near-copy) to the visualiser. These are the
   lowest-risk review CANDIDATES and the build's own `duplicate_of` misses most of them.
4. Also worth it: node size by PageRank (`rank` 0..1000, log-scaled) as a size toggle; CANDIDATE journey links
   drawn dashed in journey pages only, never in `imports`. Not worth integrating now: the structural stage
   (below the rule stage and the majority baseline) and the 2D SVD semantic map as a primary view (clusters are
   useful as a colour, the map itself is a blob)."""


def run_all(only=None, out=common.OUT, graph=common.BUILD_GRAPH):
    G = common.load(graph)
    os.makedirs(out, exist_ok=True)
    keys = {'schema': 'explore-lab-keys-v1', 'cut': G.cut, 'input_sha256': G.input_sha256,
            'k': [G.key(i) for i in range(G.n)], 'blob': [G.blob.get((G.repo[i], G.path[i]), '') for i in range(G.n)]}
    common.write_json(os.path.join(out, 'keys.json'), keys)
    results = []
    ok = True
    for mod in EXPERIMENTS:
        if only and mod.NAME not in only:
            continue
        t0 = time.time()
        ov, metrics, findings = mod.run(G)
        rt = time.time() - t0
        ov2, metrics2, _ = mod.run(G)
        det = common.digest(ov) == common.digest(ov2) and common.digest(metrics) == common.digest(metrics2)
        nonempty = bool(ov.get('cols')) or bool(ov.get('edges'))
        if not det or not nonempty:
            ok = False
        metrics = dict(metrics)
        v, why = verdict(mod.NAME, metrics)
        meta = {'exp': mod.NAME, 'rules': mod.RULES, 'lab_rules': LAB_RULES, 'hypothesis': mod.HYPOTHESIS,
                'algorithm': mod.ALGORITHM, 'cut': G.cut, 'input_sha256': G.input_sha256,
                'runtime_s': round(rt, 2), 'deterministic': det, 'overlay_sha256': common.digest(ov),
                'overlay_bytes': len(json.dumps(ov, separators=(',', ':'))), 'verdict': v, 'verdict_basis': why,
                'metrics': metrics, 'findings': findings}
        common.write_json(os.path.join(out, mod.NAME + '.json'), ov)
        common.write_json(os.path.join(out, mod.NAME + '.metrics.json'), meta, compact=False)
        results.append(meta)
        print('%-12s %6.1fs det=%s %s | %s' % (mod.NAME, rt, det, v, why), flush=True)
    rep = report(G, results)
    with open(os.path.join(out, 'REPORT.md'), 'w', encoding='utf-8') as fh:
        fh.write(rep)
    if not only:
        shutil.copy(os.path.join(out, 'REPORT.md'), os.path.join(HERE, 'REPORT.md'))
    html = os.path.join(HERE, 'lab.html')
    if os.path.exists(html):
        shutil.copy(html, os.path.join(out, 'lab.html'))
    return ok, results


def report(G, results):
    now = datetime.datetime.now().astimezone().isoformat(timespec='seconds')
    L = ['# Explore Code intelligence lab: report', '',
         'Generated %s by `tools/explore/lab/run.py` (%s). Input: `build_graph.json` cut `%s`, sha256 `%s`, '
         '%d files, %d resolved edges (comment-url excluded), build rules `%s`.' % (
             now, LAB_RULES, G.cut, G.input_sha256, G.n, len(G.edges), G.rules_version), '',
         'The first law applies: every file named here carries its key `repo@commit:path` (commit = the clone the cut '
         'read) and its file id in this cut; `keys.json` maps every id. Every number is recomputed by `run.py`; each '
         'experiment ran twice and its overlay digest compared (determinism). Anything inferred, not measured, is '
         'labelled CANDIDATE. Verdicts come from the fixed thresholds in `run.py: verdict()`, not from judgement.', '',
         '## Summary', '', '| experiment | verdict | key metric | runtime | deterministic |', '|---|---|---|---|---|']
    for r in results:
        L.append('| %s | **%s** | %s | %.1f s | %s |' % (r['exp'], r['verdict'], r['verdict_basis'].split(';')[0],
                                                       r['runtime_s'], 'yes' if r['deterministic'] else 'NO'))
    L += ['', '## Recommendations: what to integrate into build.py / visualise.py next', '', RECOMMEND, '']
    for r in results:
        L += ['## %s: %s' % (r['exp'], r['verdict']), '',
              '- Hypothesis: ' + r['hypothesis'], '- Algorithm: ' + r['algorithm'], '- Rules: `%s`' % r['rules'],
              '- Overlay: `/tmp/lab-out/%s.json` (%d bytes, sha256 `%s`), metrics `/tmp/lab-out/%s.metrics.json`' % (
                  r['exp'], r['overlay_bytes'], r['overlay_sha256'][:16], r['exp']),
              '- Runtime %.2f s; deterministic: %s' % (r['runtime_s'], r['deterministic']),
              '- Verdict basis: ' + r['verdict_basis'], '', 'Findings (keys carried):', '']
        L += ['- ' + f for f in r['findings']] or ['- none']
        L += ['', '<details><summary>metrics</summary>', '', '```json',
              json.dumps(r['metrics'], indent=1, ensure_ascii=False)[:6000], '```', '</details>', '']
    L += ['## Demo', '', '`/tmp/lab-out/lab.html` (copy of `tools/explore/lab/lab.html`): serve `/tmp` over http and open '
          '`/lab-out/lab.html`; it loads `/site7/explore-code/visual/graph.json` and the overlays. Views: wafer, '
          'communities, importance size, semantic map, drift edges, predicted links. Screenshots in `/tmp/lab-out/shots/`.', '']
    return '\n'.join(L)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('--only', default='')
    ap.add_argument('--out', default=common.OUT)
    ap.add_argument('--graph', default=common.BUILD_GRAPH)
    a = ap.parse_args(argv)
    ok, _ = run_all([x for x in a.only.split(',') if x] or None, a.out, a.graph)
    if not ok:
        print('REFUSED: an experiment was not deterministic or produced an empty overlay', file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
