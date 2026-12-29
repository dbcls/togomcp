# Join recipe specification

A join recipe says how to join two databases, and what the join loses without an error.
`get_MIE_file(database=A, join_with=B)` returns it instead of an MIE file. It is a separate format
from the MIE: the `mie_spec` version does not apply, and nothing here changes an MIE file.
Worked reference: `togo_mcp/data/joins/chembl--uniprot.yaml`.

## 1. File

- Path: `togo_mcp/data/joins/<a>--<b>.yaml`, one file per pair, with the two `databases.yaml` keys in
  alphabetical order. The file name registers the pair; the caller may give them in either order.
- The served text is the whole file, YAML comments included, under a three-line header that the server
  adds. It must be at most 3,000 characters: a recipe is useful because it is far shorter than two MIE files.

## 2. Keys

| key | required | content |
|---|---|---|
| `join` | yes | `[a, b]`, as in the file name |
| `date` | yes | the day the whole recipe was last verified, quoted: `"YYYY-MM-DD"` |
| `meaning` | yes | What a joined pair means, and how many can match on each side unless that is obvious. Say what it does **not** mean if that is easy to assume (ChEMBL–MeSH gives a molecule's indications, not its own heading). |
| `route` | yes | The recommended route: where to start, in each direction, and what to carry across |
| `transform` | no | How to rewrite an IRI or ID. Give it when the two sides write the same ID differently; if it is absent, IRIs are used unchanged. |
| `examples` | yes | The runnable queries (§3) |
| `drops` | yes | What the recommended route loses without an error (§4) |
| `other_routes` | no | Routes a reader is likely to try instead, such as TogoID, each with how its result differs. Do not list a route only because it exists. |

Use no other keys. `drops` and `other_routes` are lists of strings; quote an item that contains `: `,
or YAML reads it as a mapping.

## 3. `examples`

- One query if one endpoint hosts both graphs. Otherwise one query per step, in the order to run them. `route`
  says how the steps connect: the next step takes the IRIs the previous one returned (`chembl--uniprot`), or it
  is a fallback for IDs that returned nothing (`pdb--uniprot`).
- Each entry has `id`, `database` (the member of the pair whose endpoint runs it), `sparql` and `verified`.
- `verified` follows [MIE_v3_spec.md](MIE_v3_spec.md) §4.1: at least one of `n`, `row_count`, `min_rows`
  or `has_values`, and a `date`.
- Pin every graph with `FROM` or `GRAPH`.
- If the same query works in reverse, say so in a comment rather than adding a second one.
- Choose a subject that shows the trap (a protein complex, a replaced accession), and one that no benchmark
  question uses (MIE_v3_spec.md §4.6).

## 4. `drops`

This is the reason to write a recipe. Each item says what is lost and, where it can be counted, how much out of how many:
"234 of ChEMBL's 12,371 accessions are no longer in UniProt". Write `not measured` if it is not known; do
not leave it out or guess.

To measure it:

1. **Count IDs, not only rows.** Take the IDs on one side, send them through the route, and count those that
   come back. Do this in both directions; they can differ.
2. **Use all IDs if that is practical.** Otherwise state the sample in the file.
3. **Compare with an independent source.** Two routes that agree prove nothing if they share a source: PDB
   `struct_ref` and TogoID `pdb,uniprot` match completely, and both keep outdated accessions.
4. **Look at what was lost.** A loss confined to one kind (protein families, replaced accessions) matters more
   to the reader than its percentage.

Include filters that readers commonly add if they cut the result (for example `up:reviewed 1`). If the best
route changes after measuring, change `route`. It did for all three of the first recipes.

## 5. Which pairs get a recipe

A pair needs both: people join it (production log), and the obvious route goes wrong without an error. If the
obvious route works, a line in `id_join_map` of the MIE files is enough. A pair without a recipe gets a note
saying so, which is better than a recipe that was not measured.

## 6. Checks

| check | what it covers |
|---|---|
| `uv run pytest tests/test_join_recipes.py` | file name, keys, length, graph pins, and that the guide names the pair |
| `uv run python scripts/check_mie_examples.py --joins [db ...]` | runs each query and compares it with `verified` |
| `uv run python scripts/check_mie_leakage.py` | no subject taken from the benchmark |

CI runs all three on a pull request that touches a recipe, and the queries again every week. **Nothing re-checks the
figures in `drops`, `meaning` and `other_routes`.** Measure them again whenever you change `date`.

When adding a pair, also name it in the Usage Guide (`02_budgets_and_discovery.md`) and in `CHANGELOG.md`.
The `join_with` parameter description lists the pairs by itself.
