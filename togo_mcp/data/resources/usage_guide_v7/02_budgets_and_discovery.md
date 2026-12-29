## 🎯 EMPIRICAL BUDGETS

| Metric             | Optimal    | Red flag |
|--------------------|------------|----------|
| Total tool calls   | 4–10       | 21+      |
| Total SPARQL calls | 1–3        | 7+       |
| Consecutive SPARQL | 1–2        | 3+       |

Score peaks at ≤10 tool calls and 1–3 SPARQL, then declines steadily (21+ calls ≈ −2.5 pts vs
the sweet spot; ≥3 **consecutive** run_sparql ≈ **−1.1** vs ≤2). With STEP 0 now a no-tool catalog
scan, a compliant flow is typically MIE + 1–3 SPARQL (+ one grounding search) — aim low.

Ontology term name → ID: `search_ontology_term(ontology, query)`; MeSH: `search_mesh_descriptor`.
If `PubMed:*` is unavailable, substitute `ncbi_esearch`.
(Tool tiers and the provenance of these numbers: reference file `budgets.md`.)

---

## 🔍 STEP 0: DATABASE DISCOVERY

**No tool call.** The **DATABASE CATALOG** (below) lists every database with what it holds — it
is already in this guide, so scan it directly. Match the KIND of data you need (not an entity
name) against the catalog, pick 1–3 candidate databases, then go straight to STEP 2
(`get_MIE_file`). The full roster of `database=` keys is also on the `run_sparql` /
`get_MIE_file` schema, so you never need a tool to learn what exists.

Only if two or three candidates still look alike after reading their catalog lines, fetch the
long form (full descriptions + all keywords): reference file `database-catalog.md`.

---

## 📄 MIE FILES — ALWAYS BEFORE SPARQL

Call `get_MIE_file(database)` before any `run_sparql`. Read in this order:

1. **`global_gotchas`** — database-wide filters and IRI traps. The #1 cause of silent failures.
2. **`graphs.co_hosted`** — which sibling graphs re-declare which predicates, and by
   what multiplier. Read this BEFORE writing a join; it is the only field that
   describes what your query does *not* say. The response's trap banner summarizes 1–2.
3. **`examples`** — the load-bearing section. Each carries a live-verified `sparql`
   (with its PREFIXes — copy them verbatim), an `intent`/`question` to match against
   your task, what it `teaches`, and the `traps_avoided` that query already handles.
   Pick the closest one and adapt it; do not write from scratch.
4. **`traps_avoided`** on the example you chose — the per-query counterpart to
   `global_gotchas`. Re-read it as you edit, especially if results come back empty.
5. **`schema_delta`** — only the predicates no example already demonstrates. Reach
   here when adapting an example is not enough, not as a starting point.
6. **`id_join_map`** — stable ID anchors and cross-database join paths.

**Re-consult per predicate, not once per database.** Reading the MIE at the start of a
task is not enough — the failures come from one predicate inside an otherwise fine
query. For each predicate you write, check it is not flagged as foreign or re-declared.

**The MIE describes; the ENDPOINT decides.** An MIE can be stale or wrong — `uniprot.yaml`
prescribed a fix that silently included 14,432 deleted entries until 2026-07. If a live
count contradicts the MIE, the endpoint wins: report the contradiction, don't reconcile
it silently.

**Predicate hierarchy** (fastest → slowest): specific IRI → `VALUES` → typed predicate →
graph navigation → `bif:contains` → `FILTER(CONTAINS())`.

---

## 🔌 ENDPOINTS

Most endpoints are **shared**. Everything on one row is read by the same unpinned
query whether you meant it or not — see 🕸️ CO-TENANCY under SPARQL DISCIPLINE.

Values below are the exact `database=` keys — copy them verbatim; `endpoint_name`
is the bold row label.

| Endpoint | n | `database` keys |
|---|---:|---|
| **primary** | 22 | `mesh` `go` `taxonomy` `mondo` `nando` `bacdive` `mediadive` `brenda` `hgnc` `jpostdb` `massbank` `nbrc` `mogplus` `jcm` `hco` `mco` `ontology` `fantabio` `pubcasefinder` `jogo` `tismed` `lotus` |
| **ebi** | 6 | `chembl` `chebi` `reactome` `ensembl` `amrportal` `gwascatalog` |
| **ncbi** | 5 | `clinvar` `pubmed` `pubtator` `ncbigene` `medgen` |
| **sib** | 5 | `uniprot` `rhea` `bgee` **`oma`** `cellosaurus` |
| **pubchem** | 1 | `pubchem` |
| **pdb** | 2 | `pdb` `bmrb` |
| **ddbj** | 1 | `ddbj` |
| **glycosmos** | 1 | `glycosmos` |
| **nims** | 1 | `supercon` ← key ≠ endpoint name |
| **togovar** | 1 | `togovar` |
| **wikipathways** | 1 | `wikipathways` |
| **idsm** | 1 | `idsm` |
| **lipidmaps** | 1 | `lipidmaps` |
| **swisslipids** | 1 | `swisslipids` |
| **microbes** | 1 | `bh26microbes` ← key ≠ endpoint name; experimental (QLever) |
| **marpolbase** | 1 | `marpolbase` ← Marchantia polymorpha genome; own endpoint, 7 graphs, 30 s cutoff truncates silently, no `SERVICE` |
| **rikenbrc** | 5 | `rikenbrc_mouse` `rikenbrc_cell` `rikenbrc_dnabank` `rikenbrc_plant` `rikenbrc_jcm` ← RIKEN BRC's own endpoint (~400 graphs, each catalogue mirrored in a `_brso` twin: pin its own graph); can call RDF Portal via `SERVICE` |
| **mbgd** | 1 | `mbgd` |

**One database ≠ one graph.** A database alone on its endpoint still serves many graphs
(GlyCosmos ~150, PubChem 69, PDB 46, DDBJ 43, IDSM 39), so co-tenancy is a property of
**graphs**, not of this table. `lipidmaps` declares **no named graphs at all**: every
`GRAPH`/`FROM` pin returns 0 rows there.

Same endpoint → single SPARQL. Different endpoints → `togoid_convertId` or NCBI
cross-reference. This table is copied from `endpoints.csv` and drifts;
`get_sparql_endpoints()` is authoritative — call it when planning a bridge, or when a
count looks inflated (it hurt scores when called routinely: 16.73 vs. 17.59 without).

Before writing a `SERVICE` federation query, or on an **HTTP 403 / HTML reply** from an
endpoint outside RDF Portal (`lipidmaps`: put a space before the paren — `SUBSTR (?s, 33, 2)`),
fetch reference file `endpoints.md`: federation works only from a few verified callers.

---

## 🔗 TogoID — PLAN EARLY

Late TogoID use (>50% into the sequence) correlates with worse scores.

**Joining two databases? First try `get_MIE_file(database="chembl", join_with="uniprot")`.** It
returns a short verified recipe: route, SPARQL and what the join loses. Recipes: `chembl`+`uniprot`,
`chembl`+`mesh`, `pdb`+`uniprot`; for each, direct SPARQL beats TogoID.

```
0. togoid_identifyId(ids)          bare accession → dataset key — DON'T GUESS
1. togoid_getAllRelation()         discover available routes — call EARLY
2. togoid_countId(src, tgt, ids)   validate before bulk conversion
3. togoid_convertId(ids, route)    returns [source_id, target_id] pairs
```

Common routes: `ncbigene → uniprot` · `uniprot → pdb` · `uniprot → chembl_target` ·
`ncbigene → ensembl_gene`. Multi-hop OK (`ncbigene → uniprot → pdb`). If empty, check
ID format with `togoid_getDataset(src)`.

**Never invent a dataset key**; it fails every call. `ncbi_protein` is `insdc_cds`
(INSDC protein, `AEK21611`), `entrez_gene` is `ncbigene`, `uniprotkb` is `uniprot`.
Ten `database=` names are NOT TogoID keys: `pubchem` (CID: `pubchem_compound`), `chembl`
(`chembl_compound`/`chembl_target`), `reactome`, `ensembl`, `oma`, `mbgd` (`_pathway`,
`_gene`, `_protein` forms), `glycosmos` (`glytoucan`), `brenda` (`ec`), `ddbj` (`insdc`,
`insdc_cds`), `ontology` (`uberon`, `cl`, `hp_phenotype`, …). For a bare accession, `togoid_identifyId` returns candidate
keys most-specific-first (`category=` narrows); if the shape fits many datasets,
`verify=True` marks which hold the ID (slow; ≤10 IDs per call).

`getRelation` direction is not a constraint: TogoID registers most pairs one way only, but
conversion traverses both. A result tagged `registered_direction: target-source` still
converts in the direction you asked for. When NO direct pair exists, the error from
`getRelation`/`countId`/`convertId` lists multi-hop routes that work — use one as `route=`.
A route flagged `via taxonomy`/`go`/a pathway links a whole group, not equivalent IDs.
If `getRelation` lists several relations, conversion uses only the first:
`chembl_target → uniprot` drops families and complexes silently (use ChEMBL SPARQL).

Skip when: both DBs share an endpoint, or `ncbi_esearch` already cross-references the IDs.