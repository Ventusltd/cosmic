# Code chess contract (v1)

Shared by board.py (writes board.json), players.py (writes games.json) and the page builder (reads both).
Change only by bumping `schema` and updating all three and their tests together.

Inputs: `explore-code/build_graph.json` (files, edges, roles, repos, topics) and, if present,
`/tmp/lab-out/communities.json` (lab communities). Without the lab file, board.py computes its own
communities (label propagation over resolved edges, comment-url mentions excluded), deterministically.

## board.json

```json
{
  "schema": "explore-chess-board-v1",
  "cut": "<build_graph cut>",
  "rules_version": "chess-rules-v1",
  "sides": {"white": "<rule>", "black": "<rule>"},
  "pieces": [{
    "id": "w-k",                       // stable: side + piece letter (+ file letter for pawns etc.)
    "side": "white" | "black",
    "type": "king" | "queen" | "rook" | "bishop" | "knight" | "pawn",
    "square": "e1",                    // starting square, standard chess layout
    "community": 12,                   // community id
    "label": "<plain-English community name from shared name words>",
    "size": 214,                       // files
    "lines": 50310,
    "repos": ["gridatlas"],
    "role": "geodesy",                 // dominant role
    "centrality": 0.83,                // 0..1, from the importance rule
    "reach": 0.91,                     // share of files reachable
    "unique": 0.77,                    // share of files that are not duplicate_candidate
    "files": [123, 456],               // file ids (max 200, most central first)
    "why": "<one line: why this community got this piece, from the rule>"
  }]
}
```

Piece assignment rule (documented in board.py): the 32 largest-and-most-connected communities are split
between the sides by a stated rule (default: white = communities whose files are mostly in CORE_REPOS or
production_core; black = the rest), then within a side ranked by centrality: king = most central, queen =
largest, rooks, bishops, knights, then pawns. Any community not on the board is listed as `reserve`.

## games.json

```json
{
  "schema": "explore-chess-games-v1",
  "players": [{"id": "w1", "side": "white", "name": "...", "strategy": "<one line>"}],   // 5 white, 5 black
  "games": [{
    "white": "w1", "black": "b3", "seed": 7, "result": "1-0" | "0-1" | "1/2-1/2",
    "moves": [{"ply": 1, "piece": "w-p-e", "from": "e2", "to": "e4", "capture": null, "check": false,
               "note": "<what this move means for the code communities, from evidence>"}]
  }],
  "table": [{"player": "w1", "played": 10, "won": 6, "drawn": 2, "lost": 2}]
}
```

Moves must be legal chess (implement the rules: castling, en passant, promotion, check, mate, stalemate,
50-move/threefold or a ply cap with adjudication). Players are deterministic given a seed. A move's `note`
may only use facts from board.json (e.g. "the geodesy community takes a duplicate-heavy data pipeline
community").

## Clarifications (GAMBIT-44, formerly Assistant 4; existing fields unchanged)

- Piece ids come from `rules.start_piece_ids()`: `<w|b>-k`, `<w|b>-q`, and `<w|b>-<r|b|n|p>-<starting file>`
  (e.g. `w-r-a`, `b-n-g`, `w-p-e`). A promoted pawn keeps its id. `rules.Board(track_ids=True)` follows ids;
  `Board.move_record(m)` returns `piece`, `from`, `to`, `capture` (captured id or null), `check`, plus `san`,
  `promotion`, `castle`, `en_passant` for the games.json move.
- board.json also carries `communities_source` (`"lab"` or `"computed"`) and `reserve`:
  `[{"community", "label", "size", "centrality"}]` for every community not on the board.
- Lab communities are used only if the overlay's `cut` and file count match build_graph.json (column `c`, Louvain).
- Importance rule: `centrality` = PageRank (d 0.85) on the community graph (arcs = file edges between communities,
  importer -> imported, comment-url excluded), scaled 0..1 by the max. Board selection: top 32 by size/max size + centrality.
- Sides: the 16 board communities with the highest core share (files in a `repos[].core` repo or `production_core`)
  are white, the other 16 black, so each side has exactly 16.
- After king and queen, the 14 remaining are ranked by centrality: rooks a,h; bishops c,f; knights b,g; pawns on files d,e,c,f,b,g,a,h.
- `rules.Board.outcome()` returns `(result, reason)` with claim_draw on by default: threefold and fifty-move end the game; mate takes precedence.
