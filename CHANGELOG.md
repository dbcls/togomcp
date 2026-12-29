# Changelog

All notable changes to TogoMCP are recorded here. The format is loosely based on
[Keep a Changelog](https://keepachangelog.com/); releases are tagged in git
(`v1.0.0`, `v1.0.1`, …). Entries under released versions are high-level
summaries reconstructed from git history, not exhaustive.

Versions follow the **agent-pragmatic** semver policy documented in
[CLAUDE.md](CLAUDE.md): the public contract is the *tool surface* a client sees
(tool names, parameters, return shapes), not any importable Python API. Adding a
database or a tool is MINOR; a return-shape change rides there too, because our
dominant client re-reads the schema each session. Only a removal/rename is MAJOR.

## [Unreleased]

## [2.41.1] - 2026-12-30

PATCH: corrected MIE files, and a weekly check that finishes. No tool changes.

### Fixed
- **The weekly MIE drift sweep finishes again, and says so when it does not.** With RIKEN BRC's host down, each query to it
  waited out its full timeout, and the sweeps of 2026-12-21 and -28 were cancelled at GitHub's six-hour limit without a
  report. A host that refuses two connections is now skipped, each checker runs once instead of twice, and a checker that
  is stopped or crashes is reported in the issue. `check_mie_gotchas.py` also no longer counts a failed connection as proof
  that a query times out.
- **Twelve MIE files match the endpoints again** (#342 and what turned up while fixing it): `ensembl`, `mco`, `taxonomy`,
  `jpostdb`, `lipidmaps`, `lotus`, `fantabio`, `hco`, `idsm`, `jcm`, `nbrc`, `jogo`. Two causes account for most of it:
  - The MBGD graphs on the `primary` endpoint have grown. They now repeat 3.0M taxonomy IRIs (since after 2026-11-10,
    and no MIE said so) and hold about 199M FALDO regions, so queries without a `GRAPH` clause inflate more than the files said:
    a JCM taxonomy join ×8.8 (was ×3.9), an unpinned FALDO region count ×121,000 (was ×45,000).
  - jPOST was reloaded with 8.3M modifications instead of 12.5M, and TMT and other modifications no longer carry a name.
    The example that ranks modifications grouped by name, so it would now see 2.7% of them; it groups by Unimod type.
- Two statements in those files were wrong rather than old: an unpinned jPOST query returns the union of all graphs, not
  zero rows, and 0.34% of NCBI taxa have a common name, not about 11%.
- The Ensembl example for MANE transcripts on a chromosome no longer breaks at each release: it had the release number
  in the chromosome's IRI.

### Added
- A specification for join recipes, `togo_mcp/data/docs/join_recipe_spec.md`: the keys, how to measure what a join loses,
  and which pairs deserve a recipe. No recipe or tool changes.

## [2.41.0] - 2026-12-29
<!-- whatsnew: 2026-12-29 | <code>get_MIE_file</code> can now explain how to join two databases: add <code>join_with</code> to get a tested route, the queries, and what the join loses. Three pairs to start: ChEMBL–UniProt, ChEMBL–MeSH and PDB–UniProt. -->

MINOR: `get_MIE_file` gains an optional parameter, `join_with`, and `run_sparql` cuts results over 10 MB. Existing calls
still work.

### Fixed
- **`run_sparql` no longer returns results of any size.** A query for two PDB entries came back as 1,000,000 rows
  (162 MB) and ended the client's session. Over 10 MB, only the first rows (at most 100) are now returned, with the
  total. Between 1 and 10 MB the result is still complete. Both start with `#` lines naming the two causes seen, which
  the endpoint does not report: an accidental Cartesian product (18 of the 39 logged results over 1 MB joined UniProt
  annotations to all 6,959 diseases), and a `VALUES` block that Virtuoso ignored. No legitimate export in the log was
  over 10 MB.
- **`togoid_convertId` and `togoid_getRelation` now say that only the first relation of a pair is used.** Five TogoID
  pairs carry more than one. `chembl_target,uniprot` returns single-protein targets only; the other 2,156 targets with
  UniProt proteins (families, complexes, protein-protein interactions and five more types) gave an empty result that
  read as "no such protein". Behaviour is unchanged; the descriptions, the guide and the `chembl` MIE now name the gap
  and the SPARQL route that covers every type.
- **`uniprot` MIE: PDB, ChEMBL and Ensembl do not need TogoID.** The file said they did. UniProt carries the IRIs of
  all three, and the ChEMBL and PDB ones work unchanged on those endpoints. A new example, `xref_other_endpoints`,
  shows it, with its limit: a family or complex target is listed only for a protein that has no single-protein target.
  Six coverage figures were wrong too (PDB is 6.8% of reviewed entries, not 13-15%).
- **`chembl` MIE: Ensembl can be joined directly** through the UniProt IRI, without TogoID. The header counts are
  re-measured after a ChEMBL reload.
- **`pdb` MIE: the UniProt example missed structures.** It searched only `struct_ref`, which keeps the accession as
  deposited, so entries filed under a since-replaced accession were lost without an error (13 of 215 for human
  lysozyme). `uniprot_structures` now also searches the SIFTS links and returns exactly the entries UniProt lists. The
  file says which link can be out of date, and no longer suggests TogoID for PDB to UniProt. The note on engineered
  mutations now warns that 13% of them are stored in another letter case, which an exact match drops.
- **Four more database names that are not TogoID keys** (`glycosmos`, `brenda`, `ddbj`, `ontology`) are listed in the
  tool descriptions and the guide, and three of them now get a suggestion in the error (`ddbj` already did).

### Added
- **`get_MIE_file` takes `join_with`, a second database, and returns a short verified recipe for joining the two**: the
  route, runnable SPARQL and what the join loses without an error. Three pairs to start: `chembl`+`uniprot`,
  `chembl`+`mesh` and `pdb`+`uniprot`; any other pair gets a note saying there is no recipe. Calls without `join_with`
  are unchanged. Measuring the three pairs changed the advice for each: ChEMBL and MeSH join in one query, because
  ChEMBL's endpoint also hosts MeSH; and PDB's own `struct_ref` links, which TogoID `pdb,uniprot` returns too, keep the
  accession as deposited, so 7.6% of the sampled pairs point to accessions UniProt no longer has.
- Recipes are checked like MIE examples: `scripts/check_mie_examples.py --joins`, the benchmark leakage check, and the
  weekly drift workflow.
- `chembl` MIE example `target_proteins`: targets of every type mapped to their UniProt proteins.
- Guide, trap 14: do not join on a variable that only an `OPTIONAL` may bind. It gives a Cartesian product without an
  error on any database (2 rows became 12,987 in ChEMBL).
- Guide: why the 15-item `VALUES` advice exists (copying errors, not the endpoint, which took 1,000 IRIs and refused
  2,000), and measured limits of `SERVICE` calls from `ebi` to `sib`.

## [2.40.0] - 2026-12-28

MINOR: `run_sparql` gains a note on some results. No tool, parameter or return shape changed.

### Added
- **`run_sparql` says when a query named no graph.** Such a query reads every graph on the endpoint, so its rows can be
  inflated or belong to another database, with no error: counting GO terms by label gives 2.84 times the right number.
  If rows come back, the result now starts with a few `#` lines that say so and point to the graph or the MIE file.
  The query is not changed or refused, and the CSV below the note is the same. There is no note for `ASK`, `SERVICE`,
  an empty result (which has its own note), an unregistered endpoint, or where no pin applies (`lipidmaps`,
  `supercon`, and IDSM's structure and text search).

### Fixed
- **Nine MIE examples now name the graphs they read** (`pubmed` 5, `uniprot` 2, `pubchem` 2). They returned correct
  results without a pin, but an agent that copies an unpinned example and changes it can silently pick up rows from
  other databases on the endpoint. Results are unchanged. Three of them need two graphs, and say so: with the main
  graph alone, the UniProt variant query loses every disease name and the PubChem descriptor queries return nothing.
- **`pubchem` MIE: `separate_graphs` said that omitting the graph pin returns nothing.** It does not; pinning only
  some of the graphs a query needs does. The entry now says that and has a check.

## [2.39.0] - 2026-12-28

<!-- whatsnew: 2026-12-28 | Two ontology tools: <code>search_ontology_term</code> finds term IDs by name, in English or Japanese, and <code>expand_ontology_term</code> lists every term below one, for 21 ontologies (GO, MONDO, HP, ChEBI, UBERON, NANDO and more). If your client does not show them, refresh or reconnect the connector. -->

MINOR: two new tools for ontology terms. No existing tool, parameter or return shape changed.

### Added
- **`expand_ontology_term`: every term below an ontology term, in one call.** Covers 21 ontologies on RDF Portal
  (GO, MONDO, ChEBI, HP, UBERON, CL, EFO and others). `relation="is_a_part_of"` also follows `part_of`, which a
  single SPARQL query cannot do: the property path exceeds Virtuoso's memory limit. The difference is large and
  silent: "brain" has 4 descendants by `is_a`, none of them a brain part, and 2,018 with `part_of`. An `is_a` call
  says so in `note` when it leaves parts out. Results are paged and never cut without saying so; an obsolete term
  is an error that names its replacement. The Usage Guide's stale-tool-list check now looks for this tool.
- **`search_ontology_term`: a name in, current ontology term IDs out**, for the same 21 ontologies. It looks for an
  equal label or synonym in the ontology's own graph on RDF Portal, so new terms are found and obsolete ones left
  out, and asks [PubDictionaries](https://pubdictionaries.org) only when nothing is equal, which catches inflected
  names ("kidneys"). Japanese names are translated first; NANDO is searched in Japanese directly. Each result says
  which kind of name matched, and `note` says when several terms tie. Misspelled names are not matched. The server
  now needs outbound access to `pubdictionaries.org`; without it, exact English names still work.
- **`ontology` MIE: `FILTER(isIRI(...))` on a `subClassOf+` path.** It fails with HTTP 500 alone, and inside a
  `UNION` the error is swallowed and the answer is 0 (2,084 expected).

### Changed
- **Term lookup no longer points at OLS4, which needs a second MCP server.** The registry's search route for `go`,
  `mondo`, `chebi`, `ontology`, `gwascatalog` and `nando`, the Usage Guide, eight MIE files and the TogoVar and
  PubCaseFinder messages now name `search_ontology_term` or `expand_ontology_term`. For `nando` the MIE had said
  that no search tool exists.

### Fixed
- **`cellosaurus` MIE: wrong example of a sub-part.** It named bronchus as a part of lung, but UBERON does not place it
  there, so expanding lung never finds it. The entry now gives brain, where it matters: 908 cancer cell lines by the
  exact term, 1,575 with its parts.

## [2.38.1] - 2026-12-28

PATCH: no tool, parameter or return shape changed. Three MIE files are corrected, two of them from failed queries in
the production log.

### Added
- **`chebi` MIE: how to enumerate a class by curation tier.** ChEBI's `monoterpenoid` class holds synthetic drugs
  with no terpene origin (cariporide, reparixin, mabuprofen, avasimibe, pyrinoline), so counting or listing a
  terpenoid class returned them as if they were natural products. The new example `enum_curated_subclass` keeps
  only entries checked by the ChEBI team (`3_STAR`: 314 of 1,254 members), which excludes all five. Reported
  upstream in ebi-chebi/ChEBI#4651.
- **`pdb` MIE: residue ranges.** Author residue numbers (`*_auth_seq_id`) are strings, so comparing them with a
  number returns 0 rows without an error. In the production log this accounts for 89 of the 110 `pdb` queries that
  returned nothing. New gotcha `auth_seq_id_is_string` and example `secondary_structure_range` (helices and
  strands overlapping a residue range).

### Fixed
- **`medgen` MIE: the disease-to-gene example used a predicate that covers 287 diseases.** `disease_genes` now uses
  `obo:RO_0003302` (6,958 diseases), which returns NCBI Gene IRIs and symbols directly. In the production log, 18 of
  33 queries using the old `mo:disease_has_associated_gene` pattern returned nothing.
- **`pdb` MIE: two wrong warnings, and counts re-measured after an upstream reload** (255,508 to 259,308 entries).
  It said cryo-EM entries have no `refine` node; 16% of them carry `refine.ls_d_res_high`, so reading EM resolution
  there returns a plausible result that drops the other 84%. It also said `bif:contains` times out on the category
  paths; it is a compile error on a `/` path, and the split form answers in under a second. Every falsifiable
  gotcha and trap in the file now carries a `check:`.

## [2.38.0] - 2026-12-26

<!-- whatsnew: 2026-12-26 | The <code>research-article-analysis</code> workflow is rewritten (2.0): it tests the premises a paper's conclusion depends on, with procedures for biochemistry, gene/variant–disease and drug–target claims, and writes each criterion before the query. -->

MINOR: no tool, parameter or return shape changed. The paper-checking workflow now covers gene/variant-disease and
drug-target claims, which it had no procedure for. Hosts that install skills over MCP will ask users to re-approve
`research-article-analysis`, because its content changed.

### Fixed
- **`fastmcp` pinned at 4.2.11, with an explicit `uncalled-for>=0.7.0` floor.** `uv.lock` still held fastmcp
  4.2.0, whose `Client` has no `list_skills`/`get_skill`/`read_skill` — so the 16 skills-over-MCP tests failed
  locally and looked like a FastMCP gap rather than a stale lock (they fail on an unmodified tree too, which is
  what made the wrong diagnosis stick). Those client methods exist from 4.2.1. Upgrading fastmcp alone then
  broke collection in every module: fastmcp 4.2.11's `server/sessions.py` imports `uncalled_for.Provider` while
  declaring only `uncalled-for>=0.6.1`, and 0.6.1 has no `Provider`, so a fresh resolve dies at import. Hence the
  floor here rather than in the lock alone.
- **`mcp` raised from 2.3.0 to 2.4.1, with an explicit `mcp>=2.4.0` floor.** The same kind of mismatch: fastmcp
  4.2.11's HTTP client passes `max_sse_event_size`, which mcp has only from 2.4.0, while fastmcp declares
  `mcp>=2.3.0`. On 2.3.0 no `Client(<url>)` could connect, so `scripts/probe_skills.py` failed against every
  server, production included. The served side was not affected, and the suite stayed green because every client
  test connected in memory; `tests/test_http_client.py` now connects over real HTTP.
- **Two capabilities that the new versions would have advertised are held back**, so that clients see what 2.37.1
  sends. mcp 2.4 includes `capabilities.extensions` in the `initialize` result, which told handshake clients about
  `skills/*` methods that answer only on 2026-07-28. FastMCP now offers `subscriptions/listen` and `listChanged`
  by default, which invites clients to hold open a stream that would never carry an event here.
- **The descriptions of `togoid_getAllDataset` and `togoid_getAllRelation` arrive whole.** The older fastmcp cut
  them at the first indented list, so the common conversion routes and the when-to-use notes never reached a model.

### Changed
- **`research-article-analysis` workflow 2.0.** The workflow was built around five databases (ChEBI, Rhea,
  Reactome, UniProt, GO) and required at least two queries on each that applied, whatever the paper argued, so
  gene-disease and drug-target papers had no procedure. It now works by **claim type**: pick the 3-7 premises the
  conclusion depends on, write down what would support or contradict each one *before* querying, then judge.
  Biochemistry, gene/variant-disease and drug-target have worked-out types; anything else follows a general
  procedure. It also asks where a supporting record came from, because one curated from the paper under
  review confirms nothing. The 1-10 scores and the completeness score are gone. It also checks that the
  names a paper uses can exist (a trial paper's abstract gave a position past the end of the coding sequence).
- **The workflow no longer carries its own SPARQL.** It points at named examples in the MIE files, which are
  re-run weekly. The embedded copies had gone wrong: cholate was given the ID of the hydrogen ion
  (`CHEBI:15378`, should be `CHEBI:29747`), the reference file's ChEBI query returned 0 rows, and the advice for
  a slow UniProt query blamed the wrong triple. `references/research_article_analysis.md` is replaced by
  `references/claim-types.md` and `references/report.md`. `tests/test_skill_mie_refs.py` fails if a skill names
  an MIE example that does not exist.
- **Tutorial chapter 5 (EN + JA) describes the 2.0 workflow**: premises rather than claims, a procedure per claim
  type, the criterion written first, the five verdicts, and what the check does not cover. The slides and the
  instructor script no longer show the old five-database chain either.

## [2.37.1] - 2026-12-15

<!-- whatsnew: 2026-12-15 | <code>riken_pmm</code> (RIKEN Plant Metabolomics MetaDatabase) is withdrawn for now: its endpoint host has been unreachable since 2026-11-30. It will return when the host is back. -->

PATCH: no tool, parameter or return shape changed. One database whose endpoint has been unreachable for over two
weeks is withdrawn, so agents no longer spend calls on it; it can be restored unchanged when its host returns.

### Removed

- **`riken_pmm` (RIKEN Plant Metabolomics MetaDatabase) is withdrawn for now.** Its only endpoint host,
  `metabobank.riken.jp`, has not resolved in DNS since 2026-11-30, so every query to it failed, and the
  maintainer has not said when it will be back. While it stayed listed, agents chose it for plant metabolomics
  questions and spent a call on a guaranteed failure. A call with `database="riken_pmm"` now gets the
  ordinary unknown-database error at once. The MIE file, its registry entry and the `metabobank` endpoint
  group, the intro-page cards and the `pm:` usage-stats prefix were removed together. To restore it when the
  host comes back, take `togo_mcp/data/mie/riken_pmm.yaml` and the `riken_pmm`/`metabobank` entries of
  `databases.yaml` from `v2.37.0`, re-check the MIE against the live endpoint, and run
  `scripts/generate_registry_outputs.py`.

### Changed

- Docker base image `astral/uv:python3.12-trixie-slim` updated to digest `aaa014c` (#331).

## [2.37.0] - 2026-12-11

MINOR: no tool or parameter added or removed, and no return shape changed. The `database` parameter description
of `run_sparql`/`get_MIE_file` now ends with a one-line summary of every database, and the Usage Guide's compact
catalog uses the same lines. Database registration now has one hand-edited source.

### Changed

- The Usage Guide's compact database catalog is now one short line per database (`- **key** — what it holds`)
  under a category index, instead of truncated MIE titles plus keyword lists. The core guide's worst case drops
  from 39,996 characters (4 under the 40,000 limit, so the next database would have broken it) to about 30,000.
  The same one-line summaries are appended to the `database` parameter description of `run_sparql`/`get_MIE_file`,
  for agents that query without reading the guide (its catalog reached about a third of claude.ai SPARQL sessions
  in the 2026-07..12 log). The guide stays the route for new databases: tool schemas are cached by clients, the
  guide is not. A 10-question × 3 canary against the previous core (2026-12-11) found no score difference (Opus 4.8: −0.20 ± 0.90; Gemma4:
  −0.57 ± 0.57) and the same database selections, with an answering cost about 10% lower.
- Database registration has one hand-edited source, `resources/databases.yaml`. `endpoints.csv`, the guide's
  endpoint table, "`primary` hosts N" and the per-endpoint counts in the `TogoMCP_Usage_Guide` description are
  generated from it, so adding a database no longer means keeping five copies in step by hand. Never hand-edit
  `endpoints.csv` now; `tests/test_registry_in_sync.py` fails on drift.

## [2.36.4] - 2026-12-09

PATCH: no tool, parameter or return shape changed. Tool descriptions, three MIEs and one Usage Guide paragraph
now tell agents the TogoID dataset keys that differ from `database=` names.

### Fixed

- TogoID dataset keys vs `database=` names. Six RDF Portal databases go by a different name in TogoID:
  `pubchem` is `pubchem_compound` (or `_substance`/`_pathway`), `chembl` is `chembl_compound`/`chembl_target`,
  and `reactome`, `ensembl`, `oma` and `mbgd` take suffixed keys. Nothing told an agent this, so one that had
  just called `get_MIE_file(database="pubchem")` passed `pubchem` to `togoid_getRelation`. On the intro
  page's trial chat, gpt-oss-120b did exactly that (2026-11-29, 2026-12-08) and then ended the conversation
  without an answer. The mapping is now stated where the agent looks:
  - in the `togoid_getRelation`/`togoid_convertId`/`togoid_countId` descriptions, which every client sees
    whether or not it reads the Usage Guide;
  - in the chebi/chembl/pubchem MIEs' TogoID routes, which now name the exact keys (every named route was
    run on live IDs);
  - in the Usage Guide's TogoID section, rewritten so the core stays the same size.
  `oma` and `mbgd` were added to the "did you mean" hints.
- `togoid_convertId`'s description was cut at an `IMPORTANT WORKFLOW:` line, which FastMCP took for a
  section header. Everything after it never reached clients, including the warning about guessed dataset
  keys. The heading is gone and the text is rewritten as statements rather than instructions.
- MIE TogoID claims corrected. `pubchem` said MeSH is reached "via TogoID on the CID", and `chebi` listed
  MeSH among its TogoID routes. TogoID has no compound→MeSH-descriptor pair. The only path,
  `pubchem_compound,chembl_compound,mesh`, uses ChEMBL's "has related phenotype" relation, so it returns a
  drug's INDICATIONS (disease MeSH terms), not its descriptor. The MIEs now say so and point to
  `search_mesh_descriptor` for the descriptor. Likewise, a compound has no route to Ensembl except through
  its ChEMBL targets.

## [2.36.3] - 2026-12-08

PATCH: no tool, parameter or return shape changed; only tool-annotation metadata.

### Changed

- Every tool now declares `destructiveHint: false` alongside `readOnlyHint: true`. The MCP spec gives the
  hint meaning only for non-read-only tools, so it was deliberately left unset, but OpenAI's Apps directory
  review requires an explicit value on every tool. `idempotentHint` stays unset. Annotation metadata only:
  no tool, parameter or return shape changed.

## [2.36.2] - 2026-12-08

PATCH: no tool, parameter or return shape changed. The HTTP server answers one new non-MCP path.

### Added

- `GET /.well-known/openai-apps-challenge` returns the domain-verification token (`text/plain`) that the
  OpenAI Apps directory requires before it will list `togomcp.rdfportal.org`. Without it the submission
  cannot pass ownership verification. The token is public by design, so it is a constant in `server.py`
  rather than an env var, which would also have had to be added to `deploy.sh`'s forwarded list.

## [2.36.1] - 2026-12-08

PATCH: no tool, parameter or return shape changed. Three MIE files are re-measured after the weekly drift
sweep (#324), and the container base image moves to a new digest.

### Fixed

- `idsm`: a bare `COUNT(*)` or `COUNT(?c)` over a plain `sachem:substructureSearch` now fails on the IDSM
  side with `function idsm.substructure_scan_all(...) does not exist`, for any scaffold. That is a server
  bug, not drift, but an agent writing the obvious count hits it immediately. The `broad_scaffold_cost`
  gotcha now says to count with `COUNT(DISTINCT ?c)` (the same number, since the index returns each
  compound once) or the `scoredSubstructureSearch` form, and its check uses that form. Benzene was
  re-measured at 95,586,185 hits; counting it now takes about 94 s, past run_sparql's 90 s limit.
- `glycosmos`: a GlyCosmos reload moved four examples. The reload renumbered glycosylation-site IRIs and
  gave old numbers to other proteins, so the site example no longer asserts a `gly…` IRI, and the file now
  says to key a site by UniProt accession and position. Site totals went from 331,086 to 383,995, and
  position coverage fell from 99.9% to 96.9%, so the advice that OPTIONAL is rarely needed was dropped for
  counts. Data growth elsewhere: INSR GO terms 87 → 83, GO:0006493 with descendants 160 → 143 human
  glycogenes (the descendant set is unchanged and the local go.owl still agrees with `go`), and
  cerebral-cortex High in HPA 1,683 → 2,404.
- `rikenbrc_jcm`: the count of strains not yet in the BRSO copy drifted for the third release running
  (84 → 94) because RIKEN is still loading strains. The example now lists those strains and asserts at
  least 20, so the check fails only if the gap actually closes; the current count is kept as a dated note.

### Changed

- Docker base image `astral/uv:python3.12-trixie-slim` updated to digest `0a3b18a` (#323).

Endpoint outages in the same report are not drift and are unchanged: `riken_pmm`'s host
`metabobank.riken.jp` does not resolve (the maintainer has been contacted), `bh26microbes` still returns
502, and the togovar timeouts and a lipidmaps 500 were one-off.

## [2.36.0] - 2026-12-03

MINOR: one new database (`mbgd`); no tool, parameter or return shape changed. Also a correction to the
Reactome example added in 2.35.3.

<!-- whatsnew: 2026-12-02 | New database: <code>mbgd</code> — MBGD ortholog clusters over 36,188 microbial genomes, from a default table spanning all genomes down to 1,081 taxon-specific tables, on NIBB's own SPARQL endpoint. -->

### Added

- **`mbgd` database** (MBGD 2024-01, NIBB): a new MIE (`togo_mcp/data/mie/mbgd.yaml`) and an
  `endpoints.csv` row for its own endpoint, `https://mbgd.nibb.ac.jp/sparql` (endpoint name `mbgd`).
  The MIE's examples cover what an agent cannot guess from the schema. Ortholog clusters are a
  hierarchy: a cluster's `orth:hasHomologousMember` mixes genes, domains and taxon-tree nodes, so the
  gene set comes from walking `orth:hasHomologous*` (counting members undercounts recA's 35,738 genes
  as 4,468). Every per-taxon table reuses the default table's classes, so an unpinned cluster count is
  ×9.17. The four function-category codes are `^^xsd:string`-typed while labels are plain. Genus/taxon
  enumeration goes through the `mbgd:inTaxon` closure joined to the co-hosted DDBJ taxonomy graph, and
  gene neighbourhoods use `mbgd:geneOrder` kept within one replicon. Contributed by Hiroyo Nishide (#320).
- **Usage statistics attribute queries using the `mbgd:` prefix to `mbgd`.**

### Changed

- **Reactome `protein_pathway_list` now returns only the pathways that directly contain the protein's
  reactions: 11 rows for ROCK2, down from 31.** The 2.35.3 version used `bp:pathwayComponent+`, which
  also returns every ancestor pathway up to "Signaling Pathways" and "Disease". That is not what "which
  pathways is X in?" asks. The `+` form is now the documented trap, checked at 31 rows.
  `protein_to_pathways` keeps its `+` and its counts.

### Notes

- **The Usage Guide core is at 39,996 of its 40,000-character limit** after the MBGD row. The next
  database needs cuts elsewhere in the core, or a decision to raise the limit.

## [2.35.3] - 2026-12-03

PATCH: no tool, parameter or return shape changed. One new Reactome MIE example, re-measured Reactome
counts, and an intro-page figure.

### Added

- **Reactome example `protein_pathway_list`: which pathways is protein X in, as rows.** The existing
  `protein_to_pathways` answered with a count; agents asking "which pathways" had to rebuild its
  isoform-, complex- and EntitySet-aware matching to get the list. The new example returns
  `?targetAcc ?stId ?pathway ?pathwayName` (ROCK2: 31 rows) and leads with the pathway's stable
  `R-HSA-…` ID, because the BioPAX pathway IRI changes every release and is useless once saved. It
  records two traps: `bp:pathwayComponent+` also returns every ancestor pathway, up to "Signaling
  Pathways" and "Disease" (only 11 of ROCK2's 31 hold a ROCK2 reaction directly; drop the `+` for those),
  and the second pathway xref's `bp:db` string names the release ("Reactome Database ID Release 98"),
  so a filter on it breaks at the next one.

### Fixed

- **Reactome pathway counts re-measured after the upstream release:** human 2,848 → 2,889, total 23,277
  → 23,640, and the per-organism list. The drift was under the checker's 2% tolerance, so CI never
  flagged it.
- **Intro page:** the summary card said "20+ integrated databases"; TogoMCP now serves 57, so it says
  "50+".

## [2.35.2] - 2026-12-02

PATCH: no tool, parameter or return shape changed. MIE data only: figures that RIKEN BRC's growing
catalogues had moved past, from the 2026-11-30 weekly drift sweep (#318).

### Fixed

- **`rikenbrc_jcm`, `rikenbrc_dnabank`, `rikenbrc_mouse` counts re-measured** against the live endpoint.
  The weekly sweep flagged one example (`strains_newer_than_brso`, 81 → 84); the `entity_counts` blocks,
  which the sweep does not check, had also fallen behind three weeks of loading: JCM 21,660 → 21,698
  strains, DNA Bank 169,495 → 169,518 clones, mouse 6,864 → 6,918 strains, with their sub-counts. An agent
  quoting "how many strains does RIKEN BRC hold" now gets today's figure. Prose figures now carry the date
  they were measured, and `jcm`'s pointer to `rikenbrc_jcm` uses the new total. `rikenbrc_cell` and
  `rikenbrc_plant` were measured unchanged.

### Known issues

- **`riken_pmm` is unreachable**: its endpoint host `metabobank.riken.jp` stopped resolving in DNS
  (NXDOMAIN, first seen 2026-11-30), so every `riken_pmm` query fails. Not fixed in this release; awaiting
  RIKEN.
- **`bh26microbes`** (experimental) has returned HTTP 502 since 2026-11-09.

## [2.35.1] - 2026-11-30

<!-- whatsnew: 2026-11-30 | The intro pages' three Usage Examples now have a <em>Try this prompt</em> button that sends the example straight to the trial chat. -->

PATCH: no tool, parameter or return shape changed. All three changes are to the trial chat on the English
and Japanese intro pages.

### Added

- **"Try this prompt" buttons on the Usage Examples** (#315). Each of the three example prompts gets a
  button that opens the trial chat, waits for the TogoMCP hub tools to load, and submits the prompt
  through the chat's normal form, so it counts toward the four-question limit like a typed question.
  An unsent draft is replaced only after confirmation, and a draft edited while tools load is never
  overwritten. The buttons are disabled while a request runs; at the limit, or with tools unavailable or
  deselected, they explain why instead of sending. The code is a separate module
  (`/assets/trial-examples.js`) so the generated widget bundle stays byte-identical, and it is removed
  with the other chat regions when `TOGOMCP_TRIAL_CHAT` is off. Optional jsdom tests live in
  `tests/browser/` (not run in CI).
- **The trial chat names its model before the first question** (#313), so a visitor knows which model
  (`gpt-oss-120b`) is answering before spending one of the four questions.

### Changed

- **A trial question may use 20 internal model rounds, up from 10** (#312). Multi-step questions
  (guide → MIE → SPARQL → refinement) were running out of rounds before answering.

## [2.35.0] - 2026-11-27

MINOR: no tool, parameter or return shape removed or changed; `run_sparql` gains a warning block. Driven by
a forensic pass over three months of production failures (2026-08-29 → 11-27): five MIE files were giving
agents wrong guidance, 19 more lacked facts agents kept missing, and one Virtuoso behaviour made the usual
way of checking a query (`ASK` / `COUNT(*)`) report a match that is not there.

### Added

- `run_sparql` now prepends a `# WARNING — RESULT NOT TRUSTWORTHY` block when a `FROM`/`FROM NAMED`
  clause leaves out a graph that a `GRAPH <iri>` block names (Usage Guide trap #12). That block
  matches nothing. On Virtuoso, `ASK` still answers true and `COUNT(*)` answers 1 whatever the data,
  so the existing empty-result note could not catch it. The check is static and fires whatever the
  result. A graph listed in a plain `FROM` is not flagged, because Virtuoso returns its rows;
  `SERVICE` bodies, comments and string literals are ignored. In the production log it matches 6 of
  24,868 queries, and none of the 1,128 MIE query strings. The CSV body is unchanged; the warning
  adds only `#` lines, the same convention as the empty-result note.

### Fixed

- **24 MIE files revised from production failures.** The source was the 2026-08-29 → 11-27 tool-call log
  (interactive clients, 6,950 `run_sparql` calls). Each failing query was paired with the same user's
  next successful one, and every finding was re-verified live before it was written. Most zero-row
  results were genuine absences; these are the ones an MIE could have prevented. Five MIEs were giving
  wrong guidance:
  - `uniprot`: "always filter on `up:reviewed`" made single-accession lookups hang (29 of 41 uniprot
    timeouts). The rule now covers set queries only, and a new `function_text` example shows the
    `FILTER EXISTS` form.
  - `uniprot`: keyword names are `skos:prefLabel`, not `rdfs:label`. `keyword_enum` also used KW-0727
    (SH2) for SH3; it now uses KW-0728, and the count goes from 108 to 225.
  - `oma`: the Ensembl/NCBI Gene xrefs are on `orth:Gene`, not `orth:Protein`.
  - `clinvar`: dbSNP IDs hang off the allele node (new `rs_lookup` example).
  - `glycosmos`: the glycoepitope graph is under `rdf.glycoinfo.org`.
- New worked examples or traps for facts agents kept missing:
  - `chembl`: mechanisms recorded on the salt form.
  - `reactome`: isoform-only controllers, and the SQ156 compiler error.
  - `gwascatalog`: `LCASE` without `STR` returns HTTP 500; ~41% of study references are unresolvable.
  - `mesh`: concept/term lists only the non-preferred members; labels are `@en`.
  - `oma`: suffixed HOG ids and `xrefSwissProt` mnemonics.
  - `bacdive`: binomial `hasSpecies`; temperature predicates.
  - `ddbj`: entry IRIs carry a version suffix.
  - `rikenbrc_mouse`: transitive and `SERVICE` restrictions.
  - `ontology`/`go`: VALUES-bound roots with `subClassOf*`.
  - `pdb`: no per-atom coordinates.
  - Smaller notes: `amrportal`, `ensembl`, `medgen`, `mondo`, `pubmed`, `pubtator`, `rhea`, `chebi`,
    `mediadive`, `wikipathways`.
- Usage Guide `references/co-tenancy.md` gains two silent traps:
  - `FROM <A>` plus `GRAPH <B>` empties the GRAPH block; `FROM NAMED` restores it. In that state Virtuoso's
    `ASK` returns true and `COUNT(*)` returns 1 whatever the data, so neither can be used to check it.
  - An undeclared `obo:` prefix resolves to oboInOwl.

## [2.34.2] - 2026-11-24

PATCH: no tool, parameter or return shape changed. Three MIE files are re-measured after the weekly drift
sweep (#309) found that the live endpoints no longer agreed with them.

### Fixed

- `idsm`: the endpoint changed how `sachem:similaritySearch` returns its result node. The node now comes
  back as an opaque blank node instead of unbound, so the gotcha's "UNBOUND — empty cells" wording was
  false. The advice an agent acts on is unchanged: the subject is never a compound, so read
  `sachem:compound` and `sachem:score` off it. The check now asserts that the subject is always a blank
  node, which is the part of the claim that still matters.
- `rikenbrc_jcm`: strains in the live JCM catalogue that the BRSO copy lacks went from 75 to 81. RIKEN is
  still loading strains, so this figure will keep moving.
- `rikenbrc_mouse`: data growth in the mutant-strain breakdown (CRISPR 702 → 751, distinct strains
  6,273 → 6,327). The "don't sum the per-type rows" warning now quotes the current figures (rows add to
  6,408).

Endpoint outages in the same report (bh26microbes 502, togovar timeouts, a lipidmaps federated leg) are
not drift and are unchanged.

## [2.34.1] - 2026-11-17

<!-- whatsnew: 2026-11-17 | Claude Desktop: upload <code>togomcp-start.skill</code> (attached to every release) as a skill, and TogoMCP is used for life-science questions and starts from its Usage Guide from the first message. -->

PATCH: no tool, parameter or return shape changed. The skill archives and the tutorial change for Claude
Desktop users, who until now had no route to the model's first turn.

### Changed

- `togomcp-start` is now packaged by `package-skills.yml` (2.34.0 left it out). In Claude Desktop, uploading
  it is the only way to reach the model from the first message. Desktop does not start `skill://` skills on
  its own, and over the remote connector it shows server instructions only after a TogoMCP tool has been
  loaded. An uploaded skill's description is present from turn one. The tutorial (chapter 5, EN + JA) now
  says to upload it; the same commit range adds the chapter 5 notes on the skills-extension route.
- `package-skills.yml` now runs on every version tag (`v*`), not only `skills-v*`. Every release therefore
  gets a GitHub Release with the `.skill` archives, so `releases/latest` always has the current set (the
  tutorial links there). The archives are attached by one job after all packaging finishes. On a `v*` tag
  no release exists beforehand, and one upload per matrix job would race to create it. The release body
  is appended, so hand-written notes are kept.

## [2.34.0] - 2026-11-17

<!-- whatsnew: 2026-11-17 | TogoMCP's analysis workflows are now also served as MCP skills (<code>skills/list</code>, SEP-2640), so hosts that support skills can discover and verify them on their own; <code>get_workflow</code> works as before. -->

MINOR: TogoMCP now implements the MCP Skills extension (SEP-2640, `io.modelcontextprotocol/skills`). No
tool, parameter or return shape changed, so the stale-client canaries stay as they are. One new skill is
served, and a host that supports the extension sees it, but it is not a tool.

### Added

- **`skills/list` and `skills/get`** for clients on the 2026-07-28 protocol. That is 61% of production calls
  in the month to 2026-11-17, including claude.ai, Claude Code and ChatGPT. Hosts that implement the
  extension can now discover the four workflows (`disease-analysis`, `prism`, `query-provenance`,
  `research-article-analysis`) and check each file against a per-file sha256 digest, with no tool call. An
  approval is tied to that digest, so editing a skill makes such a host ask its users to re-approve it.
  Clients on older protocols are not told about the extension. They still read the same files as
  `skill://<name>/...` resources plus a `_manifest`. The URIs did not change.
- **Entry skill `togomcp-start`**. A skills host shows the model each skill's name and description, and some
  hosts (Claude Desktop) never pass server instructions to the model. This skill uses that listing to say
  "call `TogoMCP_Usage_Guide` first". It holds nothing that changes with a release, so adding a database does
  not change its digest or trigger a re-approval. It is served only through the extension and as a resource,
  not by `get_workflow` or in the guide's Workflows list (tool-route models already get this routing), and
  `package-skills.yml` does not package it.
- **The skill route is logged.** A skill read makes no tool call, so it was invisible in the usage log.
  `skill://` resource reads and `skills/list` / `skills/get` now write records with a `kind` field. `/stats`
  shows them in a separate "Skill route" section and keeps them out of every tool count, so the existing
  figures are unchanged. Tool records are unchanged.
- `scripts/probe_skills.py` checks a deployment's skills surface on the 2026-07-28 protocol (the CLAUDE.md
  curl probe uses 2025-06-18, where `skills/list` does not exist). `--verify` downloads every file and
  checks it against its digest.

### Changed

- FastMCP 4.0.10 → **4.2.0** (and mcp 2.2.0 → 2.3.0). The old skills provider
  (`fastmcp.server.providers.skills.SkillsDirectoryProvider`) is replaced. It is deprecated in 4.2 and
  removed in 4.3, so this migration lets the server take 4.3 without breaking. A test now fails if importing
  the server raises a `FastMCPDeprecationWarning`.
- The three skill routes (`get_workflow`, resources, `skills/*`) now serve one in-memory copy, built once
  from the skill registry. Before, two separate readers read the same directory, and the resource route
  advertised a folded `description: >` as the literal `">"` (it was patched over). The boot now fails if the
  registry and FastMCP parse a skill's frontmatter differently, or if a skill breaks the Agent Skills
  `name`/`description` limits.
- Each workflow's `SKILL.md` now says how to fetch its `references/` for each route: sibling `skill://`
  resources, `get_workflow(name, path)`, or local files. Before, it named only the last two. This is a
  wording change, but it changes every skill's digest once.

## [2.33.0] - 2026-11-17

<!-- whatsnew: 2026-11-17 | New database: <code>riken_pmm</code> — the RIKEN Plant Metabolomics MetaDatabase, experiment metadata for 152 plant metabolomics studies with sample species, organ, growth conditions, instrument settings and raw data file links. -->

MINOR: one new database (#304); no tool, parameter or return shape changed. Also carries the fixes from
the weekly MIE drift sweep (#303). The WikiPathways one matters most: every WikiPathways example had been
returning 0 rows since 2026-11-10.

### Added

- **RIKEN Plant Metabolomics MetaDatabase** (`riken_pmm`, `endpoint_name="metabobank"`, graph `plantMetabolomics`):
  experiment metadata for 152 plant metabolomics studies (64 RIKEN `RPMMnnnn` + 88 Kazusa MetaboNote `MN_SEnnn`).
  It covers 9,109 biological samples with species, Plant Ontology organ, genotype/mutant and growth conditions,
  instrument and MS settings, and 14,026 downloadable raw data files. It is served from RIKEN MetaboBank's own
  endpoint `https://metabobank.riken.jp/sparql`. The browser page `/pmm/sparql` is an HTML front end that rejects
  POST, so TogoMCP cannot use it. The MIE has 11 verified examples, including the set-level routes by species,
  organ, instrument and EFO experimental factor, and a same-endpoint join from a sample's gene to the co-hosted
  TAIR GO-slim annotations. It records traps that return wrong answers without any error: Dublin Core minted
  under `dc/dcmitype/`, BioPortal taxon IRIs, a ×2.00 `owl:Class` re-typing of every ontology hub, unlabeled PO
  terms, and gene codes packed into one string. New database, no tool change: MINOR.
- The intro pages (English and Japanese) get a `riken_pmm` card, and the usage stats credit the `pm:` prefix
  to `riken_pmm`, so queries to the new database show up there.

### Fixed

- `wikipathways`: WikiPathways' 2026-11-10 reload split its single data graph `<http://rdf.wikipathways.org/>`
  into per-layer graphs (`graph/wp`, `graph/ontologies`, `graph/gpml`, `graph/authors`, `graph/void`). The
  old graph no longer exists, so every query the MIE pinned to it returned 0 rows with no error. That is the
  worst kind of failure, because an agent reads it as "no such pathway". All examples and checks are now
  pinned to the right layer. Queries that walk an ontology hierarchy (disease and pathway-ontology tags)
  must name BOTH `graph/ontologies` and `graph/wp`, and the MIE now says so. One real data change surfaced:
  WP5598 lost its disease tag, so epilepsy pathways went from 20 to 19.
- `chembl` (`xdb_chebi` example): ChEMBL changed the URL form of its ChEBI cross-references
  (`…/searchId.do?chebiId=CHEBI%3AN` → `…/chebi/CHEBI%3AN`), and the example's filter on the old path returned
  0 rows. It now matches the `CHEBI%3A` part, which survives either form, and returns the same 50 drugs as before.
- `lipidmaps`, `rikenbrc_jcm`: re-measured figures (21 multi-mass formulas, not 22; the live JCM catalogue
  is now 75 strains ahead of its BRSO copy and still growing).
- Benchmark Q104 and Q110 re-pinned to the new WikiPathways graph; their answers are unchanged.
- `endpoints.csv`: five rows had LF line endings in an otherwise CRLF file; all rows are now CRLF.
- The Docker base image (`astral/uv`) is updated to digest `ee8a885`.

## [2.32.1] - 2026-11-11

PATCH: two more verified examples in the `jcm` MIE; no tool, parameter or return shape changed. They were
written for #291 but pushed after it merged, so they missed 2.30.0 (re-submitted as #300).

### Changed

- `jcm`: two examples (now 13) that combine the application text (`mccv:MCCV_000033`, "Production of …") with
  the optimum growth temperature: thermophilic producers (≥ 60 °C) and psychrophilic enzyme producers (≤ 15 °C).
  The second anchors "-ase" at the word end, since a bare `CONTAINS("ase")` also matches non-enzyme words
  ("Azaserine"). A trap notes that a temperature query copied from `rikenbrc_jcm` (unit predicate
  `brc:brs_hasUnit`) returns 0 rows on `jcm`, which uses `sio:SIO_000221`.

## [2.32.0] - 2026-11-11

Five new databases on a new external endpoint. MINOR: adds `database=` `rikenbrc_mouse`, `rikenbrc_cell`,
`rikenbrc_dnabank`, `rikenbrc_plant`, `rikenbrc_jcm` and `endpoint_name="rikenbrc"`; no tool, parameter or
return shape changed. All five are RIKEN BioResource Research Center catalogues served from RIKEN BRC's own
Virtuoso (https://knowledge.brc.riken.jp/sparql), not RDF Portal — the eighth external endpoint. Contributed by
Tatsuya Kushida (#294–#298, merged as #298).

<!-- whatsnew: 2026-11-11 | Five new databases from RIKEN BRC's own SPARQL endpoint: mouse strains (<code>rikenbrc_mouse</code>), cell lines including disease-specific human iPS cells (<code>rikenbrc_cell</code>), DNA materials (<code>rikenbrc_dnabank</code>), plant resources (<code>rikenbrc_plant</code>) and the current JCM microbial strain catalogue (<code>rikenbrc_jcm</code>). -->

### Added

- **RIKEN BRC Mouse** (`rikenbrc_mouse`, ~6.9k strains, graph `xsearch_animal`): genes and alleles, Mammalian
  Phenotype annotations (labels and hierarchy from the co-hosted MP graph), human orthologs, research
  applications. 8 verified examples, including a `SERVICE` join to NCBI Gene on RDF Portal's `ncbi`.
- **RIKEN BRC Cell** (`rikenbrc_cell`, ~9.9k cell lines, graph `xsearch_cell`): disease-specific human iPS
  cells, hybridomas, ES gene-trap clones; donor disease linked to MONDO / NANDO / Orphanet, Cellosaurus
  cross-references. 7 verified examples, including a MONDO subtree expanded on `primary` via `SERVICE`.
- **RIKEN BRC DNA** (`rikenbrc_dnabank`, ~170k clones, graph `xsearch_dnabank`): human and mouse cDNA clone
  sets, genome clones, vectors, with the carried gene on NCBI Gene. Shares NCBI Gene IRIs with
  `rikenbrc_mouse`, so one query returns a human gene's clones and the strains carrying its mouse ortholog.
- **RIKEN BRC Plant** (`rikenbrc_plant`, ~612k resources, graph `xsearch_plant`): Arabidopsis RAFL cDNA, Ds /
  FOX / TF-GR lines, TAC clones, natural accessions, cDNA of other plants; genes by AGI code and NCBI Gene.
- **RIKEN BRC JCM, latest** (`rikenbrc_jcm`, ~21.7k strains, graph `xsearch_jcm`): the current JCM catalogue,
  about 2,200 strains more than `jcm` on RDF Portal, same strain IRIs and MCCV fields but a different strain
  anchor (`rdfs:subClassOf mic:mic_1`, not `brso:BiologicalResource`).
- The gotcha every one of these MIEs leads with: each catalogue has a `_brso` twin graph holding the same
  resources, so an unpinned query returns ×2 the rows (×2.60 for mouse phenotypes). Pin the catalogue's graph.
- Usage Guide: `rikenbrc` row in the endpoint table; `references/endpoints.md` lists `rikenbrc` → `ncbi` and
  → `primary` as verified `SERVICE` callers (`rikenbrc` → SIB fails). Generated catalog: 56 databases, new
  categories `biological resource` and `model organism`.

### Changed

- `jcm` and `rikenbrc_jcm` describe the SAME strains. They are kept side by side for now: `rikenbrc_jcm` for
  current lookups and counts, `jcm` for joins with NBRC / MoG+ / other RDF Portal data. Both MIEs carry a header
  gotcha (`jcm`: new `latest_catalogue_is_rikenbrc_jcm`) saying they must never be summed.
- `stats._AMBIGUOUS_PREFIX_QNAMES["mccv"]`: five MCCV terms that were exclusive to `jcm` are now shared with
  `rikenbrc_jcm` and no longer credit it.
- The `run_sparql` description-length ceiling (2,800) now counts only written text: the three lists generated
  from `endpoints.csv` (database keys, endpoint names, external endpoints with URLs) are excluded, since they grow
  by design with every database. The five new keys had pushed the served description to 3,000 characters; its
  written text is 1,872. The external-endpoint URLs stay in the description as the data-flow disclosure.

## [2.31.0] - 2026-11-11

New database. MINOR: adds `database="cellosaurus"`; no tool, parameter or return shape changed.
Cellosaurus (SIB's cell line knowledge resource) is the first cell-line database in TogoMCP. It was
chosen from the production tool-call log (2026-07-27 to 11-10): about 15 sessions went looking for
cell-line data, querying the Cell Line Ontology graph or TogoID's Cellosaurus labels directly, with
no MIE to steer them. Other candidates on RDF Portal were rejected as frozen snapshots
(Expression Atlas ~2017, EBI BioSamples 2019-11, RefEx 2015).

<!-- whatsnew: 2026-11-11 | New database: <code>cellosaurus</code> — SIB's cell line knowledge resource, about 169,000 cell lines with donor disease, tissue of origin, mutations, STR profiles, misidentification warnings and links to DepMap, COSMIC and ChEMBL. -->

### Added

- **Cellosaurus** (168,970 cell lines, data dated 2026-06-25) as a new database
  (`database="cellosaurus"`, sib endpoint, graph `http://rdfportal.org/dataset/cellosaurus`).
  Its MIE carries 12 verified examples and 9 executable checks. They cover what an agent
  cannot guess about this graph:
  - every annotation (disease, site, species, cell type, mutation) is a per-line blank node,
    one hop away from the ontology IRI, so counting nodes is not counting genes or lines;
  - NCIt is not on the endpoint, but Cellosaurus embeds the NCIt disease hierarchy on its own
    Xref nodes, so "melanoma of any subtype" returns 3,006 lines where the exact term gives 2,234;
  - names must be anchored with `cello:recommendedName`, because `rdfs:label` holds every
    synonym ("K1" matches 10 different lines);
  - the UniProt join has to rewrite HGNC IDs (`"HGNC:1097"` vs `…/hgnc/1097`) and is anchored on
    the UniProt side (0.2 s). The other direction is correct, but how long it takes varies widely
    from one run to the next.

### Changed

- The sib endpoint now hosts 5 databases, not 4. The count is updated in the Usage Guide's
  endpoint table and the `run_sparql` description, and the generated database catalog is
  regenerated.
- `/stats` credits queries using the `cello:` prefix to Cellosaurus.
- Intro pages (EN/JA): a Cellosaurus card, and "over 40" becomes "over 50" databases
  (51 are registered).

## [2.30.0] - 2026-11-10

New database and an MIE fix. MINOR: adds `database="jcm"`; no tool, parameter or return shape
changed. JCM (RIKEN BRC Japan Collection of Microorganisms) joins NBRC as a second Japanese culture
collection on the primary endpoint. The `marpolbase` MIE, which had gone to 0 rows when MarpolBase
switched to MpTak_v7.1r2, is re-measured. `/stats` stops crediting NBRC with MarpolBase queries.

<!-- whatsnew: 2026-11-10 | New database: <code>jcm</code> — RIKEN BRC's Japan Collection of Microorganisms, about 19,000 microbial strains with culture conditions, isolation sources and links to NCBI Taxonomy and NBRC. -->

### Added

- **JCM** (RIKEN BRC Japan Collection of Microorganisms, ~19k strains) as a new
  database (`database="jcm"`, primary endpoint). Its MIE carries 11 verified
  examples, including a habitat (MEO) enumeration and two same-endpoint joins:
  to NCBI Taxonomy, and to NBRC via the zero-padded NBRC number. That second join
  matters because JCM's "NBRC 12155" never equals NBRC's own "NBRC 00012155", so
  a direct literal join silently returns nothing.
- `jcm` registered in `endpoints.csv` on the shared primary endpoint, so
  `run_sparql`/`get_MIE_file` accept `database="jcm"`.

### Changed

- The primary endpoint now hosts 22 databases, not 21. The count is updated in
  the Usage Guide's endpoint table (which now lists `jcm`) and in the
  `TogoMCP_Usage_Guide` tool description. Both are checked against
  `endpoints.csv` by tests, which failed until they matched the new registration.
- The generated database catalog (`02b_database_catalog.md` and
  `references/database-catalog.md`) is regenerated to include JCM.
- `nbrc.yaml` no longer counts JCM's 64,341 `mccv:MCCV_000001` nodes as JCM
  strains; they are equivalent-strain reference nodes. The graph-pin inflation is
  now stated on `brso:BiologicalResource` (×1.81: JCM and MoG+ strains), with a
  `check:`, and the 153,459 unpinned `MCCV_000001` figure is labelled as not a
  strain count.

### Fixed

- **`marpolbase` MIE re-measured after MarpolBase switched to MpTak_v7.1r2** (2026-11-09, #290).
  The old `MpTak_v7.1/*` graphs were removed upstream, so every example and check in the MIE
  returned 0 rows with no hint why. All graph and gene IRIs now use v7.1r2 and every figure was
  re-measured. Orthology is rewritten for the new 13-genome model (`mpo:GenomeGene`, four typed
  ortholog predicates; `mpo:hasMember` is retired), with a new `gene_orthologs` example. The
  10,000-row-cap warning is replaced by the real trap: the 30 s cutoff silently truncates a plain
  SELECT. The intro page's MarpolBase card carries the new figures.
- **`/stats` no longer credits NBRC with MarpolBase queries.** The co-query column mapped the
  `mpo:` prefix to NBRC, but MarpolBase binds `mpo:` to its own ontology, so all 22 NBRC co-queries
  in the production log through 2026-11-10 were MarpolBase queries. `mpo:` and `mccv:` (shared by
  NBRC and the new JCM) are now resolved by local name, like `schema:`, so a MarpolBase join is
  credited to MarpolBase and a term NBRC and JCM share credits neither.
- The Usage Guide's "`primary` hosts N databases" sentence now says 22. No test covers that
  line, so it had stayed at 21 when JCM was added.

## [2.29.4] - 2026-11-04

Operator dashboard and tutorial only. PATCH: no tool, parameter or return shape changed. `/stats`
now says which calls stay inside DBCLS and which leave it. The tutorial now covers the
query-provenance skill shipped in 2.29.0.

### Added

- `/stats` labels each tool with its backend and the service it calls, and
  each month totals calls as **internal** (run by DBCLS), **external**, or
  **local** (bundled files, no network). Internal covers RDF Portal SPARQL,
  other DBCLS SPARQL endpoints (TogoVar's) and the DBCLS APIs (TogoID, TogoVar,
  PubCaseFinder, TogoDX). External covers member databases' own SPARQL endpoints
  (GlyCosmos, WikiPathways, IDSM, ...) and third-party REST APIs (EBI, NCBI,
  NLM, PDBj, KEGG). This lets a reader see how much traffic leaves DBCLS
  without knowing the code. SPARQL is split per call by the endpoint host,
  because the tool name cannot say it: `run_sparql` reaches all three kinds of
  endpoint, and the ChEMBL search tools look like REST wrappers but are
  SPARQL-backed. `/stats.json` carries `backend`/`service` and
  `sparql_rdfportal`/`sparql_dbcls`/`sparql_external` per tool, and `backends`
  totals per month. `STATS_SCHEMA` is now 3, so frozen months are recomputed on
  first load while the raw log still covers them. A month the log no longer
  covers keeps its old numbers, shows "old settings", and reports its SPARQL
  calls as "no endpoint recorded".

### Documentation
- **The tutorial covers the query-provenance skill.** The skill shipped in 2.29.0 without being
  mentioned in the tutorial. Chapter 5 now lists four skills instead of three and explains what the
  skill writes (ledger, PROVENANCE.md, Methods draft). It also explains when to start it, the
  `record_for_paper` prompt (reconnect if it is missing from the menu), and how to re-run a ledger.
  Chapter 7's reproducibility steps now begin with the skill and say what a ledger does not record.
  The slides, the instructor script and the built HTML (`/tutorial`, `/tutorial/ja`) were updated
  to match.

## [2.29.3] - 2026-11-04

MIE content fix. PATCH: no tool, parameter or return shape changed.

### Fixed
- **`idsm` MIE re-measured after IDSM reloaded its datasets (around 2026-11-02; #282).** An agent
  following the old file would get wrong expectations in three places:
  - The ChEBI antifungal-role example now expects 779 compounds (previously 706), because ChEBI
    grew.
  - Dropping the graph pin when attaching ChEBI labels now doubles the rows rather than
    quadrupling them. The ontology graph stopped re-declaring ChEBI labels but still re-declares
    their types.
  - The warning that `ORDER BY ?p` crashes the engine is removed. That query now works for every
    dataset the warning named, so the warning was steering agents away from a working query.
- Every `idsm` entity count was re-measured and now states what it counts. ChEBI went from
  224,439 to 238,150 classes, pdb-ccd from 48,434 to 50,627 ligands, and named graphs from 39 to
  42. `mona_spectra` is redefined as the number of mass-spectrum records (3,601,153), because the
  query behind the old 5,010,892 was never recorded and no obvious definition reproduces it.

## [2.29.2] - 2026-11-04

Operator dashboard only. PATCH: no tool, parameter or return shape changed. The `/stats` page had
been growing by one month of tables every month and re-parsing the whole rotated log on every
refresh. This release pages it by month and freezes closed months to snapshots, so their numbers
survive log rotation.

### Changed
- **`/stats` is paged and no longer re-reads the whole log.** The page grew by one month's tables
  every month, and every refresh re-parsed the full rotated log (up to 550 MB). Now `/stats`
  shows the latest two months, with links to each month and `?month=all`. Closed months are
  aggregated once and frozen to `<TOGOMCP_QUERY_LOG>.months/` next to the log, and only the
  current month and the trap window are read from the raw log. A daily background thread freezes
  months even when nobody opens the page. Before this, a month's raw lines were lost for good once
  rotation reached them, and a half-deleted oldest month was shown as if it were complete. Such a
  month is now marked *partial*. A month frozen under other settings that can no longer be
  recomputed is marked *old settings*. No new env var: the snapshots live on the existing log
  volume.
- **The MIE-trap table covers the last 60 days** instead of all time. It is the list of what to
  fix now, and older failures mostly predate a re-verified MIE.
- `/stats.json` still returns every month by default, and accepts `?month=` to narrow it. It now
  carries `month_meta` and `snapshots`. Its `mie_trap_candidates` gains `window_days` and `since`.

## [2.29.1] - 2026-11-03

Description and documentation changes. PATCH: no tool, parameter or return shape changed. What a
model reads changed: `run_sparql` states its MIE dependency on its `database` parameter and points
to the Usage Guide, and two descriptions that issued orders now state facts. Two canary A/Bs
(Sonnet 5.5, 10 questions × 3, with and without server instructions) found no harm: means flat
within CI, no MIE re-reads (1.00 per database), cost unchanged. They could not show a benefit,
because Claude Code loads every tool schema up front and so reads the MIE 81% of the time even
without the guide, against 21% in production. The effect is to be measured in production with
`scripts/analyze_guide_mie_usage.py` (October baseline for Anthropic/ClaudeAI: 0.26 MIE calls and
0.06 guide calls per SPARQL call).

### Changed

- **`run_sparql` now states its MIE dependency where the query is written.** The `database`
  parameter description now opens with "Results depend on this database's MIE file (get_MIE_file
  with the same value)…". The tool description now leads with the dependency, ahead of the list
  of external endpoints. Production logs (July to October) showed that without the Usage Guide only
  21% of SPARQL calls had read that database's MIE, against 97% with it. The same rule stated only
  in the tool description was evidently not getting through. Since October, Claude Desktop,
  claude.ai and Claude Code send calls without a session, so the server cannot remind per
  conversation. The schema is the one place that reaches them. The graph-pin rule on `sparql_query`
  already works from that position: unpinned queries stay at about 0 to 6%. Worded as a fact, per
  the Connectors Directory rules.
- **`run_sparql` and `get_MIE_file` now point to the Usage Guide.** In Claude Desktop the guide tool is
  deferred and its description never loads unless the model looks for it, but `run_sparql` is loaded
  by every SPARQL session. Its description now says the guide lays out the workflow its results
  depend on, and that answers produced after reading it vary less between runs. The benchmark shows
  this: loss rate 1.6% vs 4.8%, per-question std 0.46 vs 0.58. It also carries the query-budget fact
  that was only in the guide's own description: on the benchmark, answers built from 3 or more
  consecutive `run_sparql` calls score ~1.1 points lower. `get_MIE_file` says it is part of the
  guide's workflow. This placement was suggested by a Claude Desktop model's own feedback, but it
  proposed "call it first", which is an order; the text here states facts. `run_sparql` is now 2,774
  characters, under the 2,800 ceiling.
- **Two descriptions reworded from orders to facts.** `get_workflow` said "call it with
  name="query-provenance" BEFORE writing anything out" (added in 2.29.0). `togoid_getAllRelation`
  said "Call this EARLY … BEFORE attempting SPARQL joins". Directory review treats descriptions
  that steer the model as prompt injection, but the existing test did not catch these wordings.
  It now rejects all-caps `BEFORE` and "call it with".

- Docker base image `astral/uv:python3.12-trixie-slim` re-pinned to digest `bf889bd` (#281, Renovate).
  Merged to main after the v2.29.0 tag, so production built from main already runs on it.
- README and intro page: if the `record_for_paper` prompt is not in the client's menu, disconnect and
  reconnect TogoMCP. After the 2.29.0 deploy, Claude Desktop kept the prompt list it had cached before
  the server restart (empty, since this is the first prompt), and showed the prompt only after the
  connector was reconnected.

## [2.29.0] - 2026-11-03

Reproducible results for papers. MINOR: a new workflow (`query-provenance`) and the server's first MCP
prompt (`record_for_paper`) are added; no tool was added, removed or renamed, and no parameter or
return shape changed. Two texts a model reads changed: `get_workflow`'s description, and new server
`instructions`. Clients with a cached tool list lose nothing. The re-run script for readers,
`scripts/togomcp_reproduce.py`, is pinned to this tag.

<!-- whatsnew: 2026-11-03 | New workflow <code>query-provenance</code> (via <code>get_workflow</code>): it records the exact queries behind each finding, re-runs them to confirm the results still hold, and packages them with a draft Methods paragraph for a paper. -->

### Added

- **`query-provenance` workflow** (served by `get_workflow` and as `skill://`). Users asked how to put
  TogoMCP results in a paper so that others can reproduce them. A prompt cannot serve that purpose,
  because an LLM does not take the same path twice; the tool calls themselves can. The workflow records
  each call that supports a claim, copied exactly as sent, into a `ledger.yaml`. It then re-runs those
  calls by calling the same tools again, and writes `PROVENANCE.md` and a draft `METHODS.md`. The
  in-session check needs no code execution, so it works on claude.ai and Claude Desktop. Values a
  session cannot observe (the server version, result hashes) are left `null` rather than guessed. A
  real end-to-end run is in `references/worked-example.md`. No server code changed; a client with
  `get_workflow` in its tool list sees the workflow without re-scanning.
- **`scripts/togomcp_reproduce.py`**, the re-run script for a paper's readers (`uv run <url>
  ledger.yaml`). It sends `run_sparql` calls straight to the recorded endpoint, bypassing TogoMCP, so
  they still reproduce if the server changes or goes away. Other tools are replayed over MCP, and the
  server's version is reported. The exit code distinguishes a mismatch (1), an unreachable endpoint (2)
  and an unreadable ledger (3). The workflow ships a copy pinned to this release's tag;
  `scripts/generate_reproduce_reference.py` keeps that copy and its URL in step, and
  `tests/test_reproduce_reference_in_sync.py` guards the two.

### Changed

- **`get_workflow`'s description now routes "save the queries for a paper" to `query-provenance`.**
  In a Claude Desktop trial the workflow was served and listed in the guide, yet the request did not
  reach it. A save-it-for-a-paper request usually comes at the END of an investigation, when the Usage
  Guide (read at the start) is far back and the tool descriptions are the only text still in view.
  The Workflows section's closing line also limited workflows to "when the question matches", which
  a request about the results is not. That line now covers requests about the results as well. A test
  pins every workflow the description names to the registry, so a rename cannot leave it pointing
  nowhere. This is a description change only (PATCH); clients with a cached tool list keep the old
  text and lose nothing.
- **The server now sends MCP `instructions`** (two sentences): call `TogoMCP_Usage_Guide` before the
  first query, and call `get_workflow(name="query-provenance")` before writing any file when results
  are to be saved, cited or reproduced. The description change above was not enough. In a second
  Claude Desktop trial the model never called the Usage Guide, and it answered "save the queries for
  a paper" with its own file tool. Afterwards it could quote `get_workflow`'s description, but a tool
  description is consulted only once that tool is a candidate, and here it never was. Hosts such as
  Claude Desktop and claude.ai keep server instructions in the system prompt for the whole
  conversation. The instructions are also re-sent on every connection, so they reach clients holding
  a stale tool list. `tests/test_server_instructions.py` pins the names they cite to the live registry
  and caps their length, because every user pays for them in every conversation.
- **Neither of the two changes above reaches Claude Desktop, so the user starts the workflow.** Asked
  directly, the Claude Desktop model reported that it had received no server instructions, and that
  every TogoMCP tool was deferred: before a call it sees tool *names* only, not descriptions. Two
  user-side routes now exist. The first is a new MCP prompt, **`record_for_paper`** ("Record this
  investigation for a paper", optional `question` argument), which the user picks from the client's
  prompt menu. Its text names each tool it needs, so a deferred tool can be found by name. Chosen at
  the start of an investigation, it also gets prospective recording, the better mode. The second is
  guidance in the README and on the intro page (Publications section): if results are for a paper,
  say so at the start. Prompts are not tools: the tool list is unchanged. `tests/test_prompts.py` pins
  the names the prompt uses.

## [2.28.1] - 2026-10-31

Trial-chat widget update. PATCH: no tool, parameter or return shape changed. The served intro pages
and their bundled widget script are the only runtime artifacts that differ from 2.28.0.

### Fixed

- **The trial chat now knows its model's context window** (#278, by @yayamamo; bundle built from
  yayamamo/llm_meta_widget 5b2c61d, which merges upstream llm_meta_widget 0.15.2). The pages hide the
  model picker, and hiding it also skipped the `/api/llms` request, so the widget never learned the
  window of `gpt-oss-120b` and did not trim oversized tool results or evict old history against it.
  It now fetches the metadata either way, which matters because long TogoMCP results can otherwise
  overrun a conversation.
- **A 304 can no longer look like an empty model or tool list.** Discovery requests use
  `cache: no-store`, since a conditional-cache response was being read as "nothing available".

### Changed

- The model (`gpt-oss-120b`) and the 10-round / 4-question limits are unchanged. The script URL now
  carries `?v=5b2c61d`, so a returning visitor does not keep the old bundle.
- `widget-deployment.md` replaces the guidance for the closed llm_meta_server #192 with the merged
  #193 free-access policy, under which `gpt-oss-120b` is admitted; server-side quotas still apply.

## [2.28.0] - 2026-10-30

<!-- whatsnew: 2026-10-30 | Two new databases: <code>bmrb</code> — NMR chemical shifts, relaxation data and sample conditions for biomolecules and metabolites — and <code>lotus</code> — which organisms a natural product is reported from, with the supporting literature. -->

Two new databases. MINOR: both reach every client at once through the catalog and the free-form
`database` parameter; no tool, parameter or return shape changed.

### Added

- **New database: `bmrb`** (Biological Magnetic Resonance Data Bank), on the existing `pdb` endpoint. Agents can now query NMR chemical shifts, relaxation data, sample conditions and metabolite entries, and join them directly to PDB structures.
- **New database: `lotus`** (natural products occurrences, release v11), on the `primary` endpoint. Agents can now ask which organisms produce a compound and which compounds an organism produces, with the supporting literature, and join to NCBI Taxonomy, MassBank and ChEBI.

### Changed

- **Usage statistics no longer credit `schema:inChIKey`, `schema:molecularFormula` or `schema:smiles` to MassBank alone**, because LOTUS uses them too. A logged query using only those terms is no longer attributed to MassBank by those terms.

## [2.27.4] - 2026-10-28

MIE corrections after upstream reloads. PATCH: no tool, parameter or return shape changed. Six MIE
files (`clinvar`, `medgen`, `ncbigene`, `pubtator`, `pubmed`, `togovar`) now match what their
endpoints return, so an agent reading them is no longer steered by figures, coverage estimates and
co-tenancy claims that the 2026-10 reloads made wrong. Two TogoVar defects found on the way were
reported upstream (togovar/togovar#529, #530); the MIE works around both.

### Changed

- Docker base image `astral/uv:python3.12-trixie-slim` re-pinned to digest `9b8477a` (#275, Renovate).
- Tutorial instructor material: an English fallback set (`tutorial/instructor/fallback/`: README,
  transcripts and built page), and the Japanese transcripts annotated with the 2026-10-20
  re-measurements. The served tutorial pages change only in a fixed emphasis bug.

### Fixed

- **Six MIE files re-measured after upstream reloads** (#276): `clinvar`, `medgen`, `ncbigene`,
  `pubtator`, `pubmed`, `togovar`. ClinVar grew 22% (4.37M variants), NCBI Gene 27% (73.4M genes), so
  every figure in those files was re-run, not only the 12 examples and 6 claims the sweep flagged.
  Four changes are about meaning, not size. The unpinned ClinVar aggregate still undercounts, but by
  ×4.8 now, not ×24.8, and the prose now warns that the factor moves between reloads. KRAS somatic
  impact is no longer sparse (11 of 21 rows). MedGen no longer links BRCA1 to C0346153. TogoVar puts a
  bare `"."` `dcterms:identifier` on 16.2M variants. Labels that were wrong are corrected too: MedGen's
  predicate roster gave triple counts as concept counts, ClinVar's `cvo:hgnc_id` is on 31% of gene
  IRIs (not ~100%), and the PubMed STRSTARTS topic count takes 260s cold, past `run_sparql`'s 90s
  timeout.
- **The same six files, finished against the `mie-generator` skill.** The first pass skipped several of the
  skill's revision steps, and running them found real problems. TogoVar has a new graph,
  `<…/variant/clinvar>`, that re-declares 4.1M ClinVar variants on the same IRIs. An unpinned
  four-predicate join on rs671 returns 16 rows instead of 1. That replaces the file's stale `probed_clean`
  with a `co_hosted` entry and a checked `union_inflation` gotcha (every example already pins its graph).
  Three coverage figures were never measured and turned out wrong. MedGen's MeSH xref coverage is 7.2%,
  not "~80%", which limits the MedGen→PubTator bridge, so `xdb_pubtator` now carries a checked trap
  saying so. PubMed abstracts are on 71.4% of articles, not "~85%". PubTator Disease/Gene annotations
  carry no `dcterms:source` at all, not "~1.6%". Eight claims that had no check now have one, each
  measured before it was written. TogoVar's optimizer estimates `tgvo:hgvsc` at ~3,700 triples, so even a one-variant hgvsc
  query starts from the whole predicate and times out. The new example `variant_hgvsc` shows the fix
  (`DEFINE sql:select-option "order"`, 0.2s), with a check on that fixed form. All six graph lists and all co-tenancy probes
  were re-run on 2026-10-27 (60 graphs on the NCBI endpoint, 17 on TogoVar; MeSH gained a `mesh/2026`
  snapshot).
- **The weekly MIE drift issue now shows claim drift.** The workflow kept only the last 80 lines of
  the claims checker's output, which held only the non-gating list of claims with no `check:`. As a
  result, none of #276's six claim drifts reached the issue. It now quotes each checker's summary
  block (counts, DRIFT, NET-FAIL).

## [2.27.3] - 2026-10-24

A TogoID fix. PATCH: no tool or parameter changed; `togoid_identifyId(verify=True)` returns what it
already promised again, and its `attested` field no longer takes the value "ambiguous".

### Fixed

- **`togoid_identifyId(verify=True)` said "no" for every candidate.** TogoID reworked `/lookup/id`
  on 2026-10-21 (togoid/togoid-config#396, closed): each entry is now `{"dataset", "table"}` instead
  of a bare table name, and it wants the ID as written (`GO:0005515`; the bare `0005515` is now
  found nowhere). The wrapper read only strings and sent the prefix-stripped accession, so every
  candidate came back `attested: "no"`, `P04637` → uniprot included, and the ranking it is meant to
  sharpen fell back to shape alone. It now sends the token unchanged and reads the holding side
  from `dataset`, which also retires `attested: "ambiguous"`: the old shape could not say which side
  of `uniprot-insdc_cds` held `P04637`, the new one says uniprot. A 404 (what an unresolvable form
  gets) counts as found nowhere instead of raising. The docstring no longer claims a full IRI helps;
  none matches a dataset pattern.

## [2.27.2] - 2026-10-24

Trial-chat widget update. PATCH: no tool, parameter or return shape changed. The served intro pages
(and their bundled widget script) and the Docker base image are the only runtime artifacts that
differ from 2.27.1.

### Changed

- **Trial chat widget updated to llm_meta_widget 0.12.2** (#270, by @yayamamo; bundle built from
  yayamamo/llm_meta_widget 89ade7f). Readers can now scroll back while a reply is streaming without
  being pulled to the end, and a finished thinking block no longer traps scrolling in Chromium. The
  panel gains a top-left resize grip (drag, or arrow keys in 32px steps) whose size survives reloads
  and stays inside the viewport, and both pages title it "TogoMCP Trial". The model (`gpt-oss-120b`)
  and the 10-round / 4-question limits are unchanged. The script URL now carries `?v=89ade7f`: the
  asset is served without cache headers, so without it a returning visitor could keep the old bundle.
- **A limit-stopped reply now says so.** When the round cap or a service resource limit cuts a
  reply short, the widget explains (in Japanese or English) that the answer may be incomplete, that
  a retry may take a different path and finish, and that a narrower question helps. Rate limits
  honour `Retry-After`; daily quotas and operator stops say to wait for reset. A resource-limit MCP
  rejection now ends the turn instead of spending another model call; ordinary query errors still
  go back to the model to fix.
- Docker base image `astral/uv:python3.12-trixie-slim` re-pinned to digest `e28141c` (#271, Renovate).

## [2.27.1] - 2026-10-24

Documentation only. PATCH: no tool, parameter or return shape changed. What changes is the tutorial
served at `/tutorial` and `/tutorial/ja` (plus the workshop slides, handbook and instructor material in
`tutorial/`, which are not served).

### Changed

- **Tutorial re-measured against 2.27.0 (2026-10-20).** Every demo was re-run and the figures that had
  drifted since August were updated: the PDB SARS-CoV-2 main-protease counts (X-ray 1,818, 1,851 counted
  by method, against 1,832 in August), the Usage Guide core size (33,813 characters), timings, and the
  `search_pdb_entity` result description (thousands of hits ranked by relevance, not 1,872 unordered).
  Where a re-run on Sonnet took a different path or gave a different answer than the August record, the
  tutorial now says so rather than presenting the old run as current.
- **The "lysosomal enzymes" demo is reframed.** It now teaches that the question failed to state its
  intent, not that one definition was wrong: a table compares three definitions the AI can pick (UniProt
  KW-0458, GO:0043202, GO:0005764) and what each lets in, then shows the question rewritten with its
  intent, re-run three times, plus the run-to-run differences that still call for cross-checking.
- **New "which model to use" advice**: Sonnet or above for real work. In the re-measurement Haiku once
  built a list from memory that it should have pulled from a database.
- The cancer-gene search example corrects its explanation (TP53 and KRAS *do* match the search; the
  name-string reason was wrong), and the sampling example notes that the 2026-10-20 re-runs did not
  sample at all.
- `tutorial/check-consistency.py` now pins the new figures and accepts the old ones only where they are
  labelled as history. The slide decks grow from 64 to 70 slides.
- README: the REST APIs are listed in full, the directory tree gains `pubcasefinder.py`, `skills.py`,
  `data/skills/` and `tutorial/`, and `compose.yaml` is described as a local main+test setup.

## [2.27.0] - 2026-10-17

<!-- whatsnew: 2026-10-17 | Every tool now shows a <strong>readable name</strong> in your client (for example “Run SPARQL query” instead of “Run Sparql”), and <code>run_sparql</code> names the endpoint each database is queried at, including the seven hosted outside RDF Portal. -->

Connectors Directory review fixes. MINOR: tools gain a `title` field; no name, parameter or
return shape changes.

### Added

- **Every tool has a human-readable title**, in both `Tool.title` and `annotations.title`
  (e.g. "Get database schema (MIE file)" instead of the name-derived "Get Mie File"). Directory
  review checks for this, and clients differ on which field they display. New tools get it through
  `**read_only_tool("<title>")`, which also carries the read-only hints; a test enforces it.

### Changed

- **`run_sparql` names where queries go**, built from `endpoints.csv`: RDF Portal
  (https://rdfportal.org/) for most databases, and by URL the seven databases that run their own
  endpoints (glycosmos, togovar, wikipathways, idsm, lipidmaps, swisslipids, marpolbase). A
  description saying only "RDF Portal" would have misstated where the data comes from for those.
  README, the intro page and `get_sparql_endpoints`/`get_graph_list` no longer imply every
  endpoint is on RDF Portal.
- **Short tool descriptions now say what they return and which API they call**: `ncbi_efetch`
  (79 → 633 characters), `ncbi_list_databases`, `ncbi_esummary`, `search_mesh_descriptor`, both
  PubChem tools, `togoid_getDescription`. `get_compound_attributes_from_pubchem` now states that an
  unknown CID is not an error but an object with empty fields.
- **Tool descriptions state facts instead of giving orders.** Directory review rejects descriptions
  that steer the model ("⚠️ CALL THIS TOOL FIRST every turn", "CALL get_MIE_file FIRST", "ALWAYS",
  "MANDATORY", "must not be reported as one") as prompt injection. The same information is now
  stated as what a tool returns and what its results depend on: `run_sparql` says correct results
  depend on the MIE file and keeps the measured inflation figures; the guide tool says what the
  guide covers and that it is meant to be read before the other tools. A test rejects the old
  phrasings in any served description.
- **Long descriptions trimmed** to at most 2,800 characters (`togoid_identifyId` 3,493 → 2,668,
  `search_chembl_molecule` 3,153 → 2,732, `search_chembl_id_lookup` 2,760 → 2,555), by cutting
  implementation detail and repetition, not usage facts. A test holds the ceiling.
- **The Usage Guide no longer tells the agent how to write its answer.** The OUTPUT QUALITY
  section (no meta-commentary, each fact once, prose or list) and the "Repetitive answer"
  troubleshooting row are gone, and the stale-tool-list row states that the user must update
  the client instead of instructing the agent what to say. The KEGG note in the database catalog
  (core and reference, via the generator) likewise states that KEGG is unavailable without
  `kegg_*` tools and why, instead of telling the agent what not to report. Answer format is the client's and the
  user's business; the public Skills (PRISM, disease analysis, article analysis) keep their own
  output templates. The query rules (graph pins, MIE before SPARQL, budgets) are unchanged.

### Security

- **The `endpoint_url` exemption for registered endpoints now covers the exact endpoint, not its
  whole host.** Through 2.26.2 any path on a registered host:port skipped the public-address check,
  so a caller could POST to, for example, a Virtuoso admin page on an internally resolving
  endpoint host. Now scheme, host, port and path must match a registered endpoint (a trailing
  slash or a query string is fine); any other path on that host goes through the same check as an
  unregistered URL.

## [2.26.2] - 2026-10-16

Security fixes only. PATCH: no tool, parameter or return shape changed; what changes is which
`endpoint_url`/`database` values are accepted, and that credentials no longer appear in errors or logs.

### Security

- **The NCBI API key no longer leaks into tool errors or the tool-call log** (Yasunori Yamamoto).
  The NCBI tools send the key as `api_key=` in the query string, and both httpx's exception text and
  `raise_for_status_with_body` embed the full request URL, so a failed NCBI call put the key into the
  error returned to the client and into the JSONL log (readable via `/stats/log` by anyone holding the
  dashboard credentials). Credentials are now masked by parameter name (`api_key`, `token`, `secret`,
  `password`, ...) and by the registered key's literal value, in error messages, in every tool result
  (a new last-line `_RedactSecrets` middleware), and in each log line before it is written. Older log
  files may still hold the key — check them and rotate it if so.
- **`run_sparql` / `get_graph_list` no longer reach internal hosts through `endpoint_url`.**
  The server POSTs the query to that URL and returns the body, and the URL was used as given, so
  any anonymous client of the public endpoint could read services on the host's own network (vs94
  sits inside DBCLS) and port-scan it from the error messages. `endpoint_url` must now be a
  registered endpoint (exact host and port from `endpoints.csv`), or an http(s) host that resolves
  only to public addresses. Federating to an outside public endpoint (e.g. Wikidata) still works.
  New env var `TOGOMCP_EXTRA_SPARQL_HOSTS` (comma-separated hostnames) allows more, e.g. `localhost`
  for a local dev endpoint; it is wired through `deploy.sh`, `compose.yaml` and `.env.example`.
  Known gap: the name is resolved once for the check and again by httpx, so a DNS-rebinding host
  could still slip through.
- **`get_MIE_file` no longer reads files outside the MIE directory.** `database` was joined into the
  path unchecked, so `database="../../../compose"` or `"/etc/x"` served any `*.yaml` file the
  process could read. Only bare names (`[A-Za-z0-9_-]+`) are now looked up; anything else gets the
  usual "No MIE file" error.

## [2.26.1] - 2026-10-16

TogoVar MIE text only. PATCH: no tool, parameter or return shape changed; `get_MIE_file(database="togovar")`
is the only served content that differs from 2.26.0.

### Changed

- **TogoVar MIE: the guidance from #265 (@mitsuhashi), fitted to 2.26.0.** It adds advice to confirm
  `togovar_search_gene`/`_disease` results with HGNC and MONDO, and a route to TogoVar's VCF/JSON
  downloads for whole-region data (`/api/download/variant` serves at most 100,000 variants). Two
  sentences 2.26.0 had made wrong ("send uppercase variant types", "the wrapper accepts integer
  offsets only") were removed. Raw-REST mechanics (headers, JSON bodies, `/suggest`) left
  `schema_delta`, which is for RDF structure; the agent never sends raw HTTP, and the wrapper and
  `togovar.py` already record those quirks.

## [2.26.0] - 2026-10-16

<!-- whatsnew: 2026-10-16 | Variant search can now <strong>page through more than 10,000 results</strong> — each full page returns a <code>next_offset</code> to continue from — and its <code>variant_type</code> filter, which failed on every value, now works in any case. -->

TogoVar variant search: one capability added, one long-standing failure fixed, plus MIE refreshes
after upstream data reloads. MINOR: `togovar_search_variant`'s existing `offset` parameter accepts
a second form and its result gains a `next_offset` field; no tool was added or renamed, and every
call that worked on 2.25.2 behaves the same.

### Added

- **`togovar_search_variant` pages past 10,000 rows.** An integer `offset` is still capped at
  `offset + limit <= 10,000`, but `offset` now also takes a `[chromosome, position, reference,
  alternate]` key, and every full page returns that key as `next_offset`. Passing it back resumes
  strictly after the previous page (the API's search-after cursor), so a large result set can be
  enumerated exhaustively instead of only by narrowing filters. The key is taken from the raw row,
  not the length-bounded allele the row displays, and is re-taken when an oversized page is trimmed,
  so trimmed rows are not skipped. Verified live: 12,000 ALDH2 rows walked in order, and a trimmed
  walk matched the raw API sequence row for row. Integer offsets behave as before.

### Fixed

- **`togovar_search_variant(variant_type=…)` failed on every value.** The API's `type` filter is a
  case-sensitive enum (`SNV`/`INS`/`DEL`/`INDEL`/`MNV` or their SO accessions), but the wrapper
  accepted only lowercase `snv`/`ins`/`del`/`indel`/`sub` and sent them verbatim, so the API
  answered HTTP 400 every time. The unit test asserted the lowercase payload, so the suite stayed
  green. Input is now case-insensitive and translated to the API's term; `insertion`/`deletion`,
  `delins` (→ `INDEL`), `mnv` and `substitution` (→ `MNV`; TogoVar's name for SO_1000002) and the SO
  accessions are also accepted. Old calls keep working. Reported in #265 (@mitsuhashi).

### Changed

- **MIE: a three-graph TiSMeD → HGNC → JoGo recipe** (`tismed` `xdb_hgnc_jogo_high_impact`, `jogo`
  `xdb_tismed_hgnc`). The obvious one-query join timed out at 90–120 s and the reverse direction
  silently returned 0 rows; `DEFINE sql:select-option "order"` plus IRI joins finishes in 4–16 s.
- **MIE refresh after upstream reloads.** TiSMeD genes now carry `rdfs:label`, but it is a snapshot
  symbol (129 of 3,333 are outdated, e.g. ACPP for ACP3), and 10 tissue terms gained a second parent.
  WikiPathways counts were re-measured for its new release. MassBank checks no longer assert a
  `SAMPLE()`-picked compound name, which is not deterministic. Clears #261.

## [2.25.2] - 2026-10-14

The landing page's trial chat switches to a larger model. PATCH: no tool,
parameter or return shape changed. The served intro pages are the only runtime
artifacts that differ from 2.25.1.

### Changed

- **The trial chat now runs on `gpt-oss-120b`** (was `qwen3-8-27b-fast`; 6069b40, by @yayamamo).
  The landing-page widget calls TogoMCP through `hub.aibranch.org`, so the model it names decides
  how well a visitor's first questions are answered. A larger open-weight model should plan and
  chain tool calls more reliably within the per-question round limit. The tool surface is
  unchanged. The 2.24.0 note that the chat runs on "a smaller model than the assistants the rest
  of the page describes" still applies, though the gap is narrower now.

## [2.25.1] - 2026-10-14

`togovar_search_variant` now explains its `stat=True` breakdowns correctly. When
TogoVar reloaded its data on 2026-10-09, the `significance` and `consequence`
facets changed what they count, and our `statistics_caveats` text (and the tool
description) kept describing the old units. An agent reading them was told the
numbers meant something they no longer do. PATCH: no parameter or return shape
changed; only the explanatory text did.

- **`consequence` now counts variants, once per consequence term** found on any
  of the variant's transcripts. It used to count per variant-transcript, and the
  caveat warned of a "~5-6x, 400+ at BRCA1" fan-out. Measured 2026-10-14: BRCA1
  pathogenic stop_gained gives `filtered` = 652 and `stop_gained` = 652.
- **`significance` now counts variants, once per classification label** found in
  any of the variant's records. It used to count per variant-condition record.
  Measured 2026-10-14: rs421016 has 15 classification records and counts 1 each
  under Pathogenic, Likely pathogenic, Risk factor and Uncertain significance.
- The caveats now say what still bites: each value is <= `filtered`, but the
  sums exceed it, adding labels (Pathogenic + Likely pathogenic) double-counts
  variants that carry both, and labels you did not filter on can appear.
- The tutorial's TogoVar exercise was rebuilt on the new units in #262.
- **PubCaseFinder MIE:** the `absent_phenotypes_as_present` gotcha now says the
  converter was fixed upstream (PubCaseFinder/pubcasefinder-rdf#8, 2026-10-09) but
  RDF Portal still serves the old conversion, so the workaround still applies. Its
  live check will fail when the corrected data is loaded, which is the cue to
  retire the gotcha.

## [2.25.0] - 2026-10-09

<!-- whatsnew: 2026-10-09 | Variant search can now filter on four more allele-frequency panels — BioBank Japan <code>bbj1k</code> and <code>bbj2k</code>, <code>jogo</code> and <code>tommo_jsv1</code> — and returns gene and dbSNP/ClinVar cross-links again after a TogoVar data reload. -->

Follow-up to 2.24.0, finishing the adjustment to TogoVar's October 2026 reload and correcting
figures that had gone stale in the text every client reads. MINOR: `togovar_search_variant`
accepts four new values for its existing `dataset` parameter. No tool or parameter was added,
renamed or removed, and no return shape changed.

### Added

- **`togovar_search_variant` accepts four more frequency panels: `bbj1k`, `bbj2k`, `jogo` and
  `tommo_jsv1`.** TogoVar added them in its October 2026 reload. Their frequencies already
  appeared in each row, but the `dataset` filter refused the names, so there was no way to ask
  for, say, variants rare in JoGo. The bare `bbj_riken` panel, which TogoVar now rejects with an
  opaque schema error, is refused up front with a message naming `bbj1k`/`bbj2k` as its
  replacement; its sub-populations still pass. The description also warns that a filter on the
  bare `jga_wgs` matches no variants and names the two cohort keys that do.

### Fixed

- **Usage Guide endpoints reference no longer says TogoVar re-types 2.9M variant IRIs across two
  graphs.** That was true until TogoVar's October 2026 reload removed the graph that did it;
  2.24.0 corrected the `togovar` MIE and the tool description but missed this sentence.
- **Usage Guide graph counts re-measured (2026-10-09).** PubChem serves 69 graphs, not 68, and
  UniProt owns 17 on `sib`, not about 16. The other counts (GlyCosmos ~150, PDB 46, DDBJ 43,
  IDSM 39, MarpolBase 7, TogoVar 16) and the ×2.00 MarpolBase multiplier were confirmed unchanged.
- **Stale figures in tool descriptions corrected (all re-measured 2026-10-09).** Every client
  reads these on every session, so they outlive the documents that correct them.
  - `TogoMCP_Usage_Guide` said the `primary` endpoint hosts 18 databases; it hosts 20 since
    `jogo` and `tismed`. A test now checks the quoted counts against the registry.
  - `get_MIE_file` still promised a "ShEx schema", which the v3 MIE format dropped in 2.9.0.
    The intro pages repeated it.
  - `run_sparql` quoted ×3.27 as a measured inflation; that query (GO) now measures ×2.84, and
    the HCO figure is ×45,848 rather than ×45,360.
  - `togoid_getRelation`: 274 of 308 pairs have no reverse entry (was 270 of 302).
  - `togovar_search_disease`: MONDO_0007254 expands to about 28,000 variants (was ~24,550).
  - `togovar_search_variant` offered `bbj_riken` as a frequency panel; TogoVar now rejects the
    bare name and accepts only its sub-populations.

## [2.24.0] - 2026-10-09

<!-- whatsnew: 2026-10-09 | Two new databases: <code>jogo</code> — phased human gene haplotypes from 258 long-read genomes, with per-population counts and annotated variants — and <code>tismed</code> — 3,347 genes and 1,930 proteins called tissue-specific across independent transcriptome and proteome datasets. -->

Two new databases, and repairs for a TogoVar reload that had quietly broken both the `togovar`
MIE and the variant search tool. MINOR: `jogo` and `tismed` are new `database` values; no tool
or parameter was added, renamed or removed, and `togovar_search_variant` returns the same
fields as before — three of them are populated again, and `variant_iri` is non-null on more
rows.

**If you use TogoVar:** counts from the `togovar` SPARQL database are not comparable with
those taken before early October 2026 (the variant set roughly tripled), and saved queries
that use the old `togovar.biosciencedbc.jp/vocabulary/` prefix now return nothing.

### Added

- **New database `jogo` (JoGo).** Phased human gene haplotypes from 258 long-read genomes across
  1000 Genomes populations: 19,194 gene regions catalogued at protein, CDS, transcript and
  gene-body level, per-population haplotype counts, the sample phases that carry each haplotype,
  and 16.3 million snpEff-annotated variant records with allele frequencies on GRCh38. It answers
  "which protein sequences of this gene exist, and in whom" — something no variant-frequency
  database on the server can, because those lose phase. Joins to `hgnc` on the same endpoint,
  and its variant IRIs equal the `variant_iri` that `togovar_search_variant` returns.
- **New database `tismed` (TiSMeD).** 3,347 human genes and 1,930 proteins called
  tissue-specific by agreement across independent transcriptome and proteome datasets, each
  linked to a tissue, organ or organ system with a confidence score, a specificity score and a
  supporting-dataset count. The graph holds no gene symbols; the MIE shows the join to `hgnc`
  that supplies them, and the join to UBERON for anatomy.

Both reach every client without a tool-list refresh: `database` is validated server-side and
the catalog ships inside `TogoMCP_Usage_Guide`.

### Fixed

- **`togovar_search_variant` returns `genes`, `rs` and `clinvar` again.** The TogoVar REST API
  renamed two row fields (`external_link` → `external_links`, `symbols` → `genes`) when it was
  reloaded in early October 2026. The wrapper read only the old names, so all three fields came
  back as empty lists on every row, with no error. It now reads either spelling.
- **`variant_iri` is present on rows without a `tgv_id`.** It used to be withheld there, because
  a variant with no tgv ID had no record in the SPARQL graph. After the reload most variants
  have no tgv ID and are in SPARQL regardless, so the gate was hiding the round-trip key for
  most rows. The tool description no longer tells agents to gate on `tgv_id`, and its totals
  are current (REST 1,229,026,068; SPARQL 1,227,614,941 — no longer a 2.8× subset).
- **The `togovar` MIE works against the restructured endpoint.** The vocabulary namespace
  moved to `http://togovar.org/vocabulary/` and the ClinVar annotation graph was folded into
  the core graph, so four of the eight example queries returned nothing and the counts were a
  quarter of the live figures. Re-authored and re-verified on 2026-10-09; counts over
  annotations must now be `COUNT(DISTINCT ?variant)`, because annotation nodes are stored
  repeatedly.
- **The weekly MIE drift sweep reports what it finds.** A shell-option mistake made the job
  abort at the first checker that found drift, before it could file the issue or print the
  report, so four sweeps ended as a bare failure with no findings. A measurement that times
  out is also no longer counted as drift.
- **`reactome` and `chebi` examples re-measured.** Reactome moved from BioPAX export 95 to 97,
  which renumbered every entity IRI as the file warns it will; the stable-ID example no longer
  asserts one. The Reactome→ChEMBL example had `ORDER BY` on phase alone with `LIMIT 10`, so
  the ten rows it returned were arbitrary; it now has a total order. ChEBI's amino-acid
  subclass count is 1,669 (was 1,577).

## [2.23.3] - 2026-10-09

A regression fix. 2.23.0 broke `TogoMCP_Usage_Guide` for any client holding a cached tool list;
this restores it. Also brings the last two oversized MIE files under the inline limit. PATCH:
the guide tool returns what it returned through 2.22, and no tool or parameter moved.

**If your client reported an error calling `TogoMCP_Usage_Guide` between 2.23.0 and 2.23.2, no
action is needed once the server is on 2.23.3**: the call works again without reconnecting.

### Fixed

- **`TogoMCP_Usage_Guide` declares its output schema and returns structured content again.**
  2.23.0 removed both so that a host saving an oversized result would save plain Markdown. MCP
  clients validate a result against the schema they received at `tools/list` time, and many
  hosts cache that list, so a client still holding the pre-2.23 definition rejected every call
  with "has an output schema but did not return structured content". It hit the tool agents
  are told to call first, on a healthy server with green tests, and re-listing tools did not
  always clear it (seen on a claude.ai connector, 2026-10-09). The schema is back exactly as
  it was through 2.22. A client that cached the 2.23.0–2.23.2 definition is unaffected:
  structured content sent to a client that expects none is ignored. The tiered core (33.6 KB)
  arrives inline either way, so nothing is lost.
- **`massbank` and `marpolbase` MIE files now arrive inline.** As served they were 52,164 and
  50,101 characters, past the 50,000 at which Claude Code saves a tool result to a file. On the
  2026-10 benchmark transcripts Sonnet 5.5 then read a median 14,000 to 17,000 characters of the
  saved file, about a third of the schema it was about to query. Both are trimmed to about
  44,400 and 44,900 by cutting restated facts and authoring history (including long header
  comments, which are served too). No example, query, verified figure or `check:` block
  changed; the live example and gotcha checkers are clean on both.

### Added

- `tests/test_output_schema_stability.py`: pins the 29 tools that declare an output schema.
  Removing one strands every client with a cached tool list, the same class of break as
  renaming a tool, and nothing else catches it.
- `tests/test_mie_size.py`: every MIE must reach the host in at most 47,000 characters,
  measured on the form the host receives (`check:` blocks stripped, trap banner added, JSON
  framing included). The largest is now `marpolbase`; `glycosmos` is next.

## [2.23.2] - 2026-10-09

One change to what the landing page shows when the trial chat is switched off. No tool, parameter
or return shape moved, and a deployment that leaves the chat on serves exactly what 2.23.1 did.

### Changed

- **`TOGOMCP_TRIAL_CHAT=0` now removes the whole box under the hero**, not only the chat panel
  inside it. Until now the box stayed behind holding just the English / 日本語 links, which told a
  visitor nothing once the chat was gone. A side effect to know about: all of the Japanese on `/ja`
  is in that box, so with the chat off `/ja` serves the English page. With the chat on, nothing
  changes.

## [2.23.1] - 2026-10-09

Two fixes to the landing-page trial chat, and a correction to a figure in the 2.23.0 notes.
Nothing on the tool surface changed. PATCH: behaviour the page already promised now works.

### Fixed

- **The trial-chat launcher no longer covers the back-to-top button** (#253, by @yayamamo). It
  sits 96px above the bottom edge (plus the device safe area) on both language pages.
- **A trial question may use ten internal model rounds, not four** (#253). Four could run out
  during schema lookup and query retries, before any answer was written. The limit of four
  user questions per conversation is unchanged.
- **With `TOGOMCP_TRIAL_CHAT` off, the page carries no trace of the widget.** The launcher's
  style block was added outside the regions the switch removes, so it stayed on the page.
  Harmless to a visitor, but the off page is meant to be free of the chat entirely.

### Changed

- **Corrected the 2.23.0 notes below:** calls rejected for a wrong argument fell from 1.13 per
  session to 0.05, not "from 2.2 to none". The first count included
  `get_MIE_file(dbname=...)`, a legacy alias the server accepts. The message of the 2.23.0
  release commit still carries the old figure.

## [2.23.0] - 2026-10-09

The Usage Guide now reaches the model. It had stopped doing so without anything failing: at
57 KB it was past the size at which Claude Code shows a tool result inline, so agents were
handed a file path instead of the workflow, the rules and the database catalog. This release
splits the guide into a core that fits and reference files fetched on demand. MINOR, because the
guide tool's return shape changes (plain text, no structured copy); no tool or parameter moved.

Measured before release on the frozen 110-question benchmark (Sonnet 5.5, three replicates,
isolated sessions), new guide against old: the core arrived inline in 330 of 330 sessions (old:
0 of 330); calls rejected for a wrong argument fell from 1.13 per session to 0.05 (372 to 16),
and all errored calls from 1.35 to 0.28; answers took 40 s instead of 45 s. Answer quality did
not change measurably (Opus 4.8 judge +0.25 ± 0.25 of 20, Gemma4 −0.00 ± 0.20). Cost per answer
rose about 18%
($0.149 to $0.176), the price of the guide actually being in context. No session fetched a
reference file, so that route is exercised by tests but not yet by real use.

<!-- whatsnew: 2026-10-09 | The <strong>Usage Guide now arrives in full</strong>: it was too large for Claude Code to show the model, so it is now a compact core (workflow, rules and a one-line-per-database catalog) with detail fetched on demand through <code>get_workflow(name="usage-guide", …)</code> — fewer failed tool calls and faster answers. -->

### Changed

- **The Usage Guide is tiered (v7): `TogoMCP_Usage_Guide` returns a 34 KB core, and the rest
  is fetched on demand.** The v6 guide was 57,287 characters, past the size at which an MCP host
  stops showing a tool result to the model. Claude Code has two such limits (50,000 characters;
  25,000 tokens) and the guide crossed both. Measured on the 2026-10 benchmark transcripts:
  Sonnet 4.5 sessions got a saved file and a 2 KB preview; Sonnet 5.5 sessions got an error and
  a saved file with no preview, and **none of 330 received the whole guide** (median 2 KB read,
  31% read nothing). Nothing failed visibly, which is why it lasted.
  - The core keeps every rule a correct answer depends on (gates, critical rules, budgets, MIE
    reading order, the endpoint table, TogoID, SPARQL discipline, the eleven silent-failure
    traps as one line each) plus a **compact catalog**: one line per database with its top six
    keywords, because the transcripts show agents use the catalog as a keyword lookup.
  - Six reference files hold the depth: the full catalog, co-tenancy worked examples,
    endpoint/federation detail, the full troubleshooting table, bulk mode, tool tiers. Fetch
    with `get_workflow(name="usage-guide", path="references/<file>")`; the guide's last section
    says when each is needed, and `get_workflow()` lists them. No new tool and no new parameter:
    `get_workflow` already served files by name and path.
  - A client whose cached tool list predates `get_workflow` gets the core only. That is why the
    core is self-sufficient, and why the stale-tool-list row stays in it.
- **`TogoMCP_Usage_Guide` returns plain text, with no structured `{"result": ...}` copy.** A host
  that saves an oversized result saves the structured form: one JSON line that a line-paged
  file reader cannot page. Return-shape change, hence MINOR.

### Added

- **`TOGOMCP_TRIAL_CHAT`: an off switch for the landing-page trial chat.** The chat added in
  2.22.0 depends on an external hub, and until now the only way to take it down was to edit two
  HTML files and rebuild. Setting the variable to `0` (or `false`/`no`/`off`) serves `/` and `/ja`
  without the chat panel and the widget; the language links and everything else stay. It is on by
  default, so an existing deployment does not change. The variable is wired through
  `deploy.sh`, `compose.yaml` and `.env.example` (with a `_TEST` variant), because a knob missing
  from `deploy.sh`'s list is inert in production.
- `tests/test_usage_guide_size.py`: fails when the core grows past 40,000 characters, when a
  reference file is unindexed or unreachable, or when the guide regains an output schema. The
  catalog gains a row with every database, so without a guard the core drifts back over the
  limit one release at a time.
- `scripts/generate_usage_guide_catalog.py` now writes both catalogs (compact in the core, full
  under `references/`); the sync test and the CI check cover both.

## [2.22.0] - 2026-10-08

A trial chat on the landing page, and a Japanese entry page. Nothing on the tool surface changed:
no tool, parameter or return shape moved, so an agent sees exactly what it saw in 2.21.1. This is
MINOR for the same reason 2.8.0 was: the server gained a user-facing capability it did not have.

Until now a visitor could only read about TogoMCP before connecting a client, and connecting
one needs an account with an MCP-capable assistant. The trial chat lets them ask a real question
first.

<!-- whatsnew: 2026-10-08 | <strong>Try TogoMCP before you install anything</strong>: the landing page now has a trial chat with no sign-in, up to four questions per conversation, backed by the live tools. The page also has a <a href="/ja">Japanese entry point</a>. -->

### Added

- **Anonymous trial chat on the landing page** (#251, by @yayamamo). A "Try TogoMCP chat" panel
  under the hero opens a chat widget that answers with the live TogoMCP tools. No sign-in. Each
  conversation allows four submissions (`max-exchanges`) and up to ten LLM/tool rounds per submission
  (`max-rounds`). The count survives a reload, Clear starts a new conversation, and failed or
  cancelled submissions count too.
- **The chat depends on an external service.** The widget talks to the public hub at
  `https://hub.aibranch.org`, which runs the model (`qwen3-8-27b-fast`) and calls TogoMCP from
  there. Three consequences: the hub's CORS policy must allow the deployment origin, so the chat
  can work on one host and fail on another; the four-question limit is enforced in the browser
  and is not an abuse quota (that has to live on the hub); and the answers come from a smaller
  model than the assistants the rest of the page describes, so they are a taste of the tools
  rather than a measure of them.
- **`/ja`: a Japanese entry page.** It introduces the trial in Japanese and says plainly that the
  technical reference below it is still in English. The two pages link to each other.
- **`/assets/llm-meta-widget.js`**: the widget is served by the server itself from a fixed path, so
  the page loads no third-party script. It is a built bundle of
  [yayamamo/llm_meta_widget](https://github.com/yayamamo/llm_meta_widget/tree/d20130f)
  (Apache-2.0, license shipped next to it). `data/docs/widget-deployment.md` records the
  provenance and how to rebuild it.

### Changed

- **Container base image digest bumped** (#250, Renovate): `astral/uv:python3.12-trixie-slim` to
  `28d570c`. It takes effect at the next `scripts/deploy.sh` build.
- Benchmark (not in the wheel): answering sessions were found to receive this repository's
  auto-memory and to be able to read other sessions' transcripts. Both arms are now isolated, the
  runner fails closed on a detected leak, and `audit_transcripts.py` checks every transcript
  (sub-agents included) after the fact. Also: the refusal screen recognises the 2026-10 `[bio]`
  refusal format, `judge_agreement.py` and `analyze_conditions.py` are new, and the ablation
  runner can continue a sweep on its own snapshot (`--allow-stale-variants`).

## [2.21.1] - 2026-10-01

No tool, parameter or return shape moved. Four MIE files gain a global gotcha for a defect in
the underlying RDF that makes a natural query return a wrong answer without any error. Each
gotcha carries a `check:` count, so it is re-verified against the live endpoint instead of
going stale. All four were found while writing held-out benchmark questions; each check avoids
the question's subject so the MIE does not leak the answer.

### Fixed

- **`chembl`: 5,189 small molecules have no structure in the RDF** (`structureless_small_molecules`).
  They are mostly metal-containing compounds; cisplatin and manganese chloride keep only formula
  and weight. SMILES/InChI routes, including IDSM, whose ChEMBL index is built from this RDF, miss
  them silently. Fall back to the name or the formula.
- **`swisslipids`: exact InChIKey joins to LIPID MAPS/ChEBI miss about 40% of curated links**
  (`inchi_and_inchikey_disagree`). SwissLipids stores the major microspecies at pH 7.3, so acids
  and phospholipids are anions whose key differs from the neutral parent in its last character:
  of LIPID MAPS' 12,558 links, 7,563 match exactly, 4,253 differ only there and 739 in the stereo
  block. Compare the first 25 characters, or use ChEBI's conjugate-base link. This gotcha first
  warned that 15% of records had an InChI and InChIKey describing different structures. That
  was true until SwissLipids' 2026_09_30 RDF release, which fixed all of them a day after we
  reported it, and the release check caught the drift. The gotcha now records it as history
  and warns that the `lipids.tsv` export of the same date still carries the old values.
- **`gwascatalog`: 8.6% of associations sit on deprecated EFO traits** (`deprecated_trait_iris`).
  A query that starts from the current term (often MONDO) misses them; coronary artery disease
  has 3,950 associations on the old EFO IRI and 0 on its MONDO replacement. The gotcha gives the
  reverse mapping, which needs `STR()` because `term replaced by` is usually a string. Upstream has
  stopped publishing GWAS Catalog RDF, so this drift is permanent.
- **`pubcasefinder`: absent phenotypes are stored as present** (`absent_phenotypes_as_present`).
  The HPO annotation conversion drops the NOT qualifier and 0/N frequencies (519 Orphanet NOT
  annotations, 853 OMIM 0/N), and SPARQL cannot tell them apart. Reported upstream
  (PubCaseFinder/pubcasefinder-rdf#8).

### Changed

- **Tutorial refreshed for 2.21** (served at `/tutorial` and `/tutorial/ja`). It now lists 45 databases (37 in
  August). Chapter 3 shows the v3 MIE example, corrects the "the canonical isoform is `-1`" rule
  (782 Swiss-Prot entries differ), re-measures the insulin timeout example (the lesson is graph
  pinning, not speed), lists the verified federated `cross_db` combinations, and explains the
  empty-result notes from `run_sparql`.
- Benchmark (not in the wheel): 110-question set frozen with a strict `held_out` field, 16
  questions refreshed against the current data, a `benchmark-runner` skill for periodic
  evaluation, and the ablation harness ported to MIE v3.

## [2.21.0] - 2026-09-29

Upgrade to FastMCP 4 (`fastmcp>=4.0.10,<5`, `mcp` 2.2.0), which adds support for the MCP
2026-07-28 stateless protocol: clients that skip the `initialize` handshake and describe
themselves per request are now served, and handshake clients keep working unchanged. The tool
surface is identical — same 33 tools, schemas, descriptions and annotations — but a plain
dependency bump would have shipped three silent regressions, all passing the old test suite.
This release is the bump plus the fixes (#174).

### Fixed

- **Tool-call log kept its client attribution.** In `mcp` 2.x the handshake field is
  `client_info`, so the old `clientInfo` read returned `None` for *every* client and the `client`
  column that `/stats` groups by would have gone blank. Both protocol eras now resolve through
  one accessor, since the SDK builds the client params from a stateless request's `_meta`.
- **Host-header allow-list is enforced again.** FastMCP 4 turned Host/Origin protection off by
  default, and with it off `allowed_hosts` is accepted but ignored: a forged `Host` got 200 where
  3.4.3 answered 421. `run()` now passes `host_origin_protection=True`.
- **Handshake sessions expire after 30 minutes idle.** `mcp` 2.x refuses new sessions with 503
  once 10,000 are open, while FastMCP 4 never expires them, and most clients never close theirs,
  so a long-running server would eventually lock out every new handshake client. The timeout is
  set in code rather than via `FASTMCP_HTTP_SESSION_IDLE_TIMEOUT`, which `deploy.sh` would not
  forward.

### Changed

- **Log records gain `meta.protocol_version`**, so `/stats` can show how much traffic has moved
  to the stateless protocol. For stateless calls `session_id` is `null`: FastMCP generates a
  fresh UUID per call there, which would read as a session that never repeats.
- `benchmark/scripts/gemma_togomcp_prototype.py` uses `fastmcp.Client`, because
  `mcp.client.streamable_http.streamablehttp_client` was removed in `mcp` 2.x.

## [2.20.1] - 2026-09-25

No tool, parameter or return shape moved. The bulk is LOTUS tooling (`scripts/lotus/` is
developer tooling for the proposal to host LOTUS on RDF Portal and is not in the wheel), plus CI
now running the test suite, a `togoid_convertId` description note for an upstream TogoID
behaviour change, and a README catch-up.

### Changed

- **LOTUS RDF reuses existing vocabularies instead of minting its own terms** (#243). Of the 43
  fields the converter emits, 20 now carry a standard predicate — Schema.org (`schema:inChIKey`,
  `schema:smiles`, `schema:molecularFormula`), Darwin Core (`dwc:scientificName` and the seven
  rank properties), Dublin Core (`dcterms:references`, `dcterms:title`, `dcterms:issued`) and
  BIBO (`bibo:doi`, `bibo:pmid`) — and 4 more are emitted as `rdfs:seeAlso` IRI links, on the
  principle that an external identifier points at another resource rather than describing the
  Wikidata subject. Only the 19 fields with no standard equivalent stay in the LOTUS namespace,
  which moves from the retired `http://rdfportal.org/ontology/lotus#` to
  `http://purl.jp/bio/lotus/ontology/`. Class IRIs follow: a structure is a
  `schema:MolecularEntity`, an organism a `dwc:Taxon`, a reference a
  `dcterms:BibliographicResource`; only `lotus:Occurrence` remains ours, because a
  literature-supported compound–taxon association is not a Darwin Core observation at a place
  and time. Several near-misses were deliberately left unmapped rather than forced: exact mass is
  not `schema:molecularWeight`, and a full species name is not a `dwc:specificEpithet`.

  The vocabulary is now inline (`builtin_ontology()`, 100 triples covering exactly the 19
  residual terms) rather than the hand-authored `lotus_ontology.ttl` added in 2.16.1, and it is
  still emitted into the same named graph as the data for the same reason as before — every
  TogoMCP query pins its graph. `--ontology PATH` now *adds* a vocabulary and rejects one in the
  retired namespace, so the shipped `lotus_ontology.ttl` is legacy and no longer loadable; it is
  kept in the tree for reference only. `rdfs:isDefinedBy` is dropped on emit: the graph is the
  definition, so pointing at an external document would be a promise the graph cannot keep.

  **Cross-reference predicates move to `rdfs:seeAlso`; the IRIs stay joinable.** `skos:exactMatch`
  is a SKOS concept-mapping predicate and asserted more than a cross-reference should, so #243 was
  right to drop it. The IRI is a separate question: #243 also moved the PubChem object to
  `https://pubchem.ncbi.nlm.nih.gov/compound/<n>`, the web page rather than the RDF resource, and
  both `pubchem` and `idsm` key on `http://rdf.ncbi.nlm.nih.gov/pubchem/compound/CID<n>` — so a
  LOTUS→PubChem join, on 97.3% of structures, silently stopped lining up. The RDF form is
  restored, keeping `rdfs:seeAlso`: the predicate states the strength of the claim, the IRI
  decides whether the claim is usable. NCBI Taxonomy and PubMed were unaffected — `pubmed` keys on
  the form LOTUS already emits, and `taxonomy` keys on both DDBJ and identifiers.org forms. OTT,
  GBIF and PMC have no RDF Portal counterpart, so their web IRIs are correct.

  One casualty of the same change is not restored: the CID no longer also appears as a
  `lotus:pubchemCompoundId` literal. With the RDF IRI back it is derivable from the link, and
  re-minting a `lotus:` term would cut against the point of the release — but `pubchem` exposes
  the bare CID as `dcterms:identifier` if a literal join is wanted, and `schema:inChIKey` at 100%
  coverage is a CID-independent route.

### Added

- **CI now runs the test suite** ([tests.yml](.github/workflows/tests.yml)). Until now every
  workflow here was a narrow targeted guard — the catalog, the changelog, the MIE claims, the
  What's New block — and `uv run pytest` ran only on a developer's machine, so #243 merged into
  `main` with three failing tests and a fully green check list. It runs on every pull request with
  **no path filter** (the whole point is that a change to one file breaks a test over another,
  which is exactly what happened) and on pushes to `main` and `dev`, and installs from `uv.lock`
  with `--frozen` so CI runs the dependency set the lockfile pins rather than a fresh resolve.
  The suite is hermetic, so it needs no secrets and is safe on a fork PR; live-endpoint checking
  stays with `mie-drift.yml`.

### Fixed

- **`tests/test_lotus_ontology_in_sync.py` was left behind by #243 and `main` was briefly red.**
  The suite still checked the converter against `lotus_ontology.ttl`, which the same change had
  just retired, so three tests failed on a file that is no longer the source of truth. They now
  check `builtin_ontology()`, and the drift guard is sharper than before because the new model
  has three ways to emit a field and each can rot differently: a residual `lotus:` term must be
  defined (and nothing may be defined that is never emitted), a `PROPERTY_IRIS` mapping must
  actually leave the LOTUS namespace or the reuse is cosmetic, and a link field must never reach
  `sink.lotus` — the subtle one, since `pmcid` is listed in `REF_WD_PROPS` but intercepted into a
  PMC `rdfs:seeAlso`. Also pinned: `emit_ontology` strips `rdfs:isDefinedBy`, the legacy
  `lotus_ontology.ttl` is still rejected by `--ontology`, and the cross-reference IRIs still match
  the graphs they point at. 8 tests become 13, and each new assertion was mutation-tested to
  confirm it fails when the invariant it names is broken.

- **`scripts/lotus/lotus_schema.md` described the pre-#243 model throughout.** Same drift, second
  file, and unlike the tests nothing would ever have failed because of it: the namespace table,
  the model diagram, all four property tables, the vocabulary section, the worked instance, all
  four example queries and two of the open questions still documented `lotus:` terms that had
  moved to Schema.org, Darwin Core, Dublin Core and BIBO, and `skos:exactMatch` arrows that are
  now `rdfs:seeAlso`. Rewritten against the current model, with the mapping derived from the
  converter rather than transcribed. Two figures are deliberately **not** restated as fact — the
  total triple count and the output size both moved when the CID literal was dropped and the
  taxon ids became links, and re-measuring needs a fresh conversion of the 1.3 GB source, so they
  are marked for re-measurement rather than guessed. The example queries are retargeted but
  flagged as not re-run for the same reason.

- **`togoid_convertId` now tells the agent that ontology IDs come back as CURIEs.** TogoID
  changed the default of its `/convert` endpoint (announced by the TogoID team, 2026-09): a
  dataset whose first `format` is not a bare `%s` is now returned prefixed on *both* sides of
  each pair — `GO:0000151`, `MONDO:0005015`, `DOID:…`, `HP:…`, `ORPHA:…`, `MGI:…`, `UBERON:…`,
  21 of 119 datasets — even when the input was bare. `convertId` passes TogoID's pairs through
  untouched, so nothing broke, and the new default is kept rather than pinned back with
  `prefix=no`: a CURIE is the form agents already use with OLS4 and the MIEs, while a bare
  `0005515` is ambiguous across ontologies. What an agent could still get wrong is dropping the
  CURIE straight into SPARQL, so the description now says the IRI form (`obo:GO_0005515`) is
  needed there. UniProt, NCBI Gene, HGNC, ChEBI, EC and the other unprefixed datasets are
  unchanged.

- **README database table was several releases behind.** Added Fanta.bio, MarpolBase, IDSM,
  LIPID MAPS and SwissLipids (a new Lipidomics row), WikiPathways and PubCaseFinder, plus a row
  for TogoID identifier conversion. `bh26microbes` stays unlisted, as on the intro page, because
  it is experimental.

## [2.20.0] - 2026-09-18

Adds one database and changes nothing else: no tool, parameter or return shape moved, so every
existing call keeps working. A new database reaches every client immediately — the catalog ships
inside `TogoMCP_Usage_Guide` at query time and `database=` is validated server-side — so no
connector re-scan is needed to use it.

<!-- whatsnew: 2026-09-18 | New database <code>marpolbase</code> — the <em>Marchantia polymorpha</em> reference genome (MpTak_v7.1): 18,007 annotated genes, 18,232 orthogroups, a 740,830-edge co-expression network and 2,609 curated gene-literature assertions. -->

### Added
- **`marpolbase` database** — MarpolBase, the *Marchantia polymorpha* reference genome
  (MpTak_v7.1), on its own Virtuoso endpoint (`https://marchantia.info/sparql`, endpoint group
  `marpolbase`). The first plant genome in the corpus, and the first bryophyte: 18,007
  protein-coding genes with structural and functional annotation (GO, Pfam, KEGG, KOG), 18,232
  orthogroups, a 740,830-edge co-expression network over 164 RNA-seq conditions with a PECO/PO-mapped
  controlled vocabulary, and 2,609 hand-curated gene–literature assertions across 510 papers. No
  tool, parameter or return shape changed, and it reaches every client at once through the Usage
  Guide catalog — no connector re-scan needed.

  The MIE carries 13 verified examples and 7 database-wide gotchas, every falsifiable claim
  machine-checked. The traps are the reason it is worth its bytes: each returns a plausible wrong
  answer rather than an error. Results are capped at 10,000 rows and a larger `LIMIT` does not lift
  it (enumerating the 18,080 genes silently returns 10,000, while `COUNT` correctly says 18,080, and
  ordered `OFFSET` paging fails two different ways) — partition instead. `ORDER BY` on an ungrouped
  aggregate is silently regrouped, turning one row of 18,080 into 18,080 rows of 1. The database's
  own two main graphs re-declare identifiers and labels on the same gene IRIs, so an unpinned lookup
  inflates ×2.00 — pinning "the database's graphs" is not enough here, exactly one graph must be
  pinned. `ORDER BY` sorts `xsd:double`/`xsd:integer` lexically. `faldo:begin > faldo:end` on the
  minus strand (50.1% of genes), so a `begin`/`end` range query silently drops half the genome.
  `SERVICE` is refused by permission, so every cross-DB hop is a second query.

## [2.19.0] - 2026-09-18

Adds one experimental database and changes nothing else: no tool, parameter or return shape moved,
so every existing call keeps working. A new database reaches every client immediately — the catalog
ships inside `TogoMCP_Usage_Guide` at query time and `database=` is validated server-side — so no
connector re-scan is needed to use it.

### Added
- **`bh26microbes` database (experimental)** — the BioHackathon 2026 KofamScan KEGG Orthology
  assignments for 57.6M RefSeq proteins across 23,434 prokaryotic genomes
  (`https://rdfportal.org/microbes/sparql`, endpoint group `microbes`). It is the only source in
  the corpus for "which genomes encode function X" as KO gene content. It may change shape or be
  withdrawn. It reaches every client at once through the Usage Guide catalog; no tool changed. The
  MIE flags the traps that return wrong answers without any error: `rdfs:seeAlso` includes the 24%
  of hits KofamScan marks not significant, and hit records are duplicated once per genome that
  shares a protein. It also covers QLever's quirks: every prefix must be declared, `bif:contains`
  returns nothing, and multi-KO `VALUES` can run out of memory. Genomes carry no organism names;
  the MIE shows how to get them from UniProt proteomes via `SERVICE`.

## [2.18.0] - 2026-09-17

TogoMCP now serves its analysis workflows itself. PRISM (set-intersection mining), research-article
claim validation and multi-scale disease analysis were client-installed skills, so a fix reached
nobody who already had a copy and tool-only hosts (Claude Desktop, claude.ai) could not use them at
all. One new tool and new `skill://` resources; no existing tool, parameter or return shape changed.
Clients with a cached tool list (ChatGPT connectors) will not see `get_workflow` until re-scanned,
though the Usage Guide's new Workflows section reaches them immediately.

<!-- whatsnew: 2026-09-17 | Analysis workflows served from the server: the new <code>get_workflow</code> tool delivers <strong>PRISM</strong> set-intersection mining, <strong>research-article claim validation</strong> and <strong>multi-scale disease analysis</strong> to any client — no local skill install, and always the current version. -->

### Added
- **`get_workflow` tool** serving the three public analysis workflows (`prism`,
  `research-article-analysis`, `disease-analysis`) from the server. Until now they only worked
  if a user had installed them locally, and a fix to one reached nobody who already had a copy.
  The server copy is now canonical, and hosts whose models only call tools (Claude Desktop,
  claude.ai) can use them. `get_workflow()` lists them; `get_workflow(name)` returns a header
  (files, sizes, content digest) plus `SKILL.md`; `get_workflow(name, path)` returns a reference file.
- **`skill://` resources** for the same files (FastMCP `SkillsDirectoryProvider`), for hosts that
  read skills over MCP resources. Both routes read one directory, `togo_mcp/data/skills/public/`.
- **Workflows section in `TogoMCP_Usage_Guide`**, placed after GATE 0 and generated from the
  registry: the tool route has no description-based skill triggering, so the guide routes instead.

### Changed
- The stale-tool-list canary in the Usage Guide now names `get_workflow`.
- The public skills moved from `.claude/skills/` to `togo_mcp/data/skills/public/` (symlinked
  back, so Claude Code still finds them); `package-skills.yml` packages from the new location.
  Developer skills stay in `.claude/skills/` and are served by neither route.

## [2.17.0] - 2026-09-16

TogoID errors now say which routes DO work, and `togoid_identifyId` can check which datasets
actually hold an ID. One new optional parameter; no existing call changes behaviour except that
no-route errors carry more text.

### Added

- **`togoid_identifyId` takes `verify=True`**, which asks TogoID's `/lookup/id` which
  conversion tables actually contain each ID. Pattern matching can say `672` is a
  well-formed ID for 17 datasets, but not which ones hold it; verification marks each
  candidate `attested` = `yes` / `ambiguous` / `no` / `unknown` and sorts on it (live:
  chebi, meddra, pubchem_substance, iuphar_ligand drop to `no`). `ambiguous` exists
  because a table name does not say which side holds the ID — `P04637` sits in
  `uniprot-insdc_cds`, which would otherwise "attest" a UniProt accession as INSDC CDS.
  Opt-in and capped at 10 IDs: a short bare number takes 8–14 s to look up.
- **No-route errors now list routes that work.** When `togoid_getRelation`,
  `togoid_countId` or `togoid_convertId` hit a pair with no direct table, the error
  carries up to five ≤2-hop routes from TogoID's `/route` (for a multi-hop `convertId`,
  for the hop that broke), shortest first. Routes through a non-entity dataset
  (`ncbigene,taxonomy,uniprot`) are named as group links, since `/route` offers them
  beside real bridges. `getRelation` also names an unknown dataset key on that path
  instead of reporting "no pair". Both endpoints were pointed out by TogoID's
  maintainers in togoid/togoid-config#396 in place of the config changes we asked for.

  We did **not** switch candidate generation to `/search/id`: across one example ID
  per dataset plus CURIE forms (127 probes) it returned exactly our local matches,
  unranked, at one request per ID.

## [2.16.2] - 2026-09-16

LIPID MAPS schema-guide corrections, plus a checker bug that only a non-RDF-Portal database could
expose. No tool, parameter, or return shape changed.

### Fixed

- **`lipidmaps` published one number where there were three.** `classification_nodes: 607` was
  presented as the count of classification nodes; it is in fact the count of nodes holding at least
  one child. There are **708** `category/*` IRIs — 672 labelled (all of which appear in subject
  position), 36 unlabelled and object-only, 607 with ≥1 child, and 571 in the intersection. The
  three are now three keys with the set arithmetic recorded beside them, so they cannot be silently
  re-merged. The 101 subject-only nodes resolve as the 8 roots plus **93 orphaned empty classes**
  (`GL0303` Dialkylmonoacylglycerols, `GP0502`) — orphaned specifically: "no members and no
  children" alone describes a set of 112, because 19 further empty leaves do have a parent. The
  deepest tier is **190** nodes, 164 of which actually hold lipids, correcting a `183` that
  conflated "reachable" with "holds lipids".
- **Keyword search on `rdfs:label` has 0.2–4% recall for a lipid CLASS, and fails silently.** New
  `label_search_low_recall` gotcha. "cardiolipin" matches 2 records while class GP1201 holds 1,306;
  "prostaglandin" matches 11 against FA0301's 291. The cause is structural rather than a data
  defect: every lipid carries a systematic name and a shorthand abbreviation, and the class noun a
  biologist would type appears in neither — it lives only on the category node. PGE2, the most
  cited eicosanoid there is, has exactly two labels and neither contains "prostaglandin". The new
  `enum_by_headgroup` example gives the route that survives this (`STRBEFORE(?abbrev, " ")`), and
  it agrees with the category tree exactly for CL — 1,306 either way — so the two check each other.
  This is the label-side counterpart of the formula-side defects found in 2.16.0: the identifier a
  human would search on is the one the record does not carry.
- **The LIPID MAPS WAF workaround is one character.** 2.16.0 documented that Cloudflare 403s legal
  SPARQL containing `SUBSTR(` or `CONCAT(` and suspected the trigger depended on client and IP. It
  depends on client, not IP, and the rule is `\b(substr|concat|char)\(` matched against the **raw
  request body** — a query whose only occurrence is inside a string literal is blocked too, which
  is what proves it never reaches SPARQL, and is why `GROUP_CONCAT(` passes (the `_` defeats the
  word boundary). So `SUBSTR (?s, 33, 2)` — one space before the paren — is valid SPARQL, clears
  the WAF and returns correct values, which is far lighter than restructuring a query around
  `VALUES`/`STRSTARTS` as previously advised. Separately, a Python client that never sets a
  User-Agent sends `Python-urllib/3.x`, which is 403'd wholesale including the control query, and
  so cannot tell that condition from the token rule. Both now carry live checks, and the trap is in
  the Usage Guide (endpoint behaviour in `02`, symptom-first rows in `04`) rather than only in the
  MIE, because the symptom presents as "the endpoint rejected my query" long before a reader thinks
  to open a schema guide.
- **`check_mie_examples.py` ignored an example's `endpoint_name`** and ran every query against its
  own database's endpoint — wrong for precisely the examples carrying the key, since a `cross_db`
  example names another endpoint *because* its own database is the wrong place to run it.
  Resolution is now per query, `endpoint_url` > `endpoint_name` > the database's own, matching
  `run_sparql`; an unknown name is MALFORMED rather than a fallback, since falling back is the bug.
  It survived 41 files because 61 of the 62 examples carrying the key resolve to the endpoint the
  file would have used anyway — for a database hosted *on* RDF Portal its own endpoint IS the named
  group's, making the key a no-op. Only `lipidmaps`, which cannot `SERVICE` out, could expose it,
  and its cross-DB example had been net-failing on every run with the same Cloudflare 502 its own
  MIE documents. It is correct: 15 rows from `ebi`. Two corpus guards now assert that every shipped
  `endpoint_name` resolves and that the override is still exercised, so the feature cannot quietly
  become dead code and leave the other assertions vacuous.
- `check_guide_claims.py` gains the User-Agent it alone lacked, plus a one-shot status probe:
  `run()` retries four times and collapses everything into "unreachable", which is right for a
  claim asserting a result and wrong for one asserting a rejection.

## [2.16.1] - 2026-09-16

LOTUS tooling only — `scripts/lotus/` is developer tooling for the proposal to host LOTUS on
RDF Portal, is not in the wheel, and the tool surface a client sees is unchanged. The served
server is byte-identical to 2.16.0; the bump is here so the two LOTUS fixes below are citable
against a version rather than a commit range.

### Added

- **LOTUS graph now ships its own vocabulary, on by default** (`scripts/lotus/lotus_ontology.ttl`;
  developer tooling, nothing in the wheel, tool surface unchanged). The converter emitted 9.1 M
  triples in which every one of the 48 `lotus:` terms was used and none was defined — a consumer
  asking the graph what `lotus:manuallyValidated` means got silence. The vocabulary is now a
  hand-authored Turtle file (4 classes, 44 properties, 290 triples) with `rdfs:label`,
  `rdfs:comment`, `rdfs:domain` and `rdfs:range` on every term, emitted **into the same named
  graph as the data** because every TogoMCP query pins its graph: a vocabulary in a second graph
  is invisible under that pin, so SPARQL schema discovery would return 0 rows and the properties
  would merely look undocumented instead of obviously absent. RDF Portal's `taxonomy` graph
  carries its DDBJ TBox inline the same way (verified live 2026-09-16). It is a separate *file*
  because it is prose on its own review cycle — a comment fix must not cost a 100 s re-conversion
  of a 1.3 GB output — and the flag defaults **on** because leaving it out is precisely how the
  vocabulary went missing in the first place. The comments carry the traps an agent would
  otherwise learn only from the MIE file: `lotus:manuallyValidated` is *absent*, not `false`, when
  unchecked; `lotus:ncbiTaxonId` reaches only 78.0% of organisms; and `lotus:inchikey` plus the
  three `lotus:npclassifier*` properties are repeatable, so they are deliberately **not**
  `owl:FunctionalProperty` (only the three `lotus:Occurrence` links are). Parsed by a small
  stdlib-only Turtle-subset reader whose output was checked byte-for-byte against
  `rapper -i turtle -o ntriples`; it raises with a file and line rather than guessing.
  `tests/test_lotus_ontology_in_sync.py` fails if the converter ever emits a property the
  vocabulary does not define, or defines one it never emits. v11 totals become 9,138,012 triples
  (9,137,722 data + 290 vocabulary).

### Fixed

- **LOTUS converter read one of the release's two CSV tables and silently dropped 48 occurrences**
  (`scripts/lotus/`; developer tooling, nothing in the wheel, tool surface unchanged). A LOTUS
  release ships a core table and a metadata table. The metadata table carries every attribute, so
  the converter read only that one — but the **core table is authoritative for which triples the
  release contains**. Measured on v11: 48 `(structure, organism, reference)` triples are in core
  and absent from metadata, and 2 manually-validated triples are flagged in core but not in
  metadata (178 validated keys vs 176); metadata contains nothing core omits. So the conversion
  lost 0.007% of the data with no error and no warning — and what it lost was the triple *set*,
  the one thing a frozen release exists to pin down. `--core` now adds the missing occurrences and
  validation flags and touches nothing else (257 triples added, none removed). Totals for v11 are
  now 9,137,722 triples over 672,413 occurrences, 227,256 structures, 37,486 organisms and 91,426
  references; the schema doc's coverage figures are recomputed on those denominators, and every
  number in `scripts/lotus/` is cross-checked against a run's output rather than quoted from an
  earlier one.

## [2.16.0] - 2026-09-16

A lipid release. **SwissLipids** joins as the 43rd database: SIB's curated reference, 777,965
lipids in a six-level hierarchy, and the only database here that records which fatty acid sits at
which sn-position — so "lipids with palmitate at sn-1" becomes a structured query instead of a
name match. Alongside it, an audit of the **LIPID MAPS** MIE found a category count inflated 3.1x
by an upstream data defect, which the MIE had presented as genuine multi-classification, and
found that ChEBI ↔ LIPID MAPS joins returned 0 rows because the two databases use different
property names for the same fields. Both are fixed. The `database=` values work everywhere
immediately, and no tool, parameter or return shape changed.

<!-- whatsnew: 2026-09-16 | New database: <strong>SwissLipids</strong> — SIB's curated reference, 777,965 lipids from category down to isomeric subspecies, and the only one here that records <strong>which fatty acid sits at which sn-position</strong>, so "lipids with palmitate at sn-1" is a structured query rather than a name match. -->

### Added

- **`swisslipids` — SwissLipids, the 43rd database** (contributed by @kozo2, #228). SIB's curated
  lipid reference: 777,965 lipids in a six-level hierarchy, from category down to isomeric
  subspecies, with formula, charge, SMILES/InChI and cross-references to ChEBI, LIPID MAPS, HMDB and
  MetaNetX. It is the only database here that records which fatty acid sits at which sn-position,
  so "lipids with palmitate at sn-1" is a structured query rather than a name match. `lipidmaps`
  has the shorthand notation but no composition model. The endpoint is SIB's own, and its
  maintainers' published example queries are unreliable: the ID-mapping ones use `rdfs:seeAlso`,
  which carries only Wikidata links, so they return 0 rows. The MIE gives the working predicates.
  It also covers the hierarchy traps: `rdfs:subClassOf+` is right but can take minutes, and a
  fixed-depth query that is complete for a class undercounts a category (87% of Sphingolipids
  missed). Unlike `lipidmaps`, it can call out to Rhea with `SERVICE`.
- **LOTUS onboarding proposal: schema draft + CSV→RDF converter** in `scripts/lotus/` (developer
  tooling; nothing ships in the wheel and the tool surface is unchanged). LOTUS — referenced
  structure–organism occurrences of natural products — lives in Wikidata and publishes no RDF, so
  it cannot be added as a `database=` pointing at a live endpoint: there is no named graph to pin
  (the subset is a query pattern), Wikidata's endpoint cuts every query at 60 s (six of twelve of
  LOTUS's own published examples exceed it), and the live data carries no version string. The
  proposal instead converts LOTUS's frozen CSV release (v11, 2026-04-13) into a dated graph for
  RDF Portal to host: entities keep their Wikidata IRIs so the graph joins to `idsm`'s Wikidata
  mirror with no mapping table, and cross-references use the IRI forms `pubchem`/`taxonomy`/`pubmed`
  already use. v11 converts to 9,137,465 triples, verified with `rapper` and reproducible apart
  from its conversion timestamp. `scripts/lotus/README.md` records the traps found while building
  it — QLever reports a timeout as HTTP 200 with a truncated body, Wiley DOIs contain `<`/`>` which
  terminate an N-Triples IRI, NPClassifier cells pack several classes behind `" $ "`, and per-row
  coverage overstates per-entity coverage (NCBI taxon ids: 86.6% of rows but 78.0% of organisms).

### Fixed

- **LIPID MAPS MIE: the Prenol Lipids count was inflated 3.1× and the MIE called it genuine.** An
  upstream LIPID MAPS defect, a spurious `category/6 → category/101` edge, pulls the whole
  Fatty Acids and Conjugates [FA01] subtree into Prenol Lipids [PR]. Any category-scoped query
  therefore reported 8,558 prenol lipids instead of 2,739. The MIE's `category_breakdown` example
  presented the resulting overcount as "4,599 lipids in 2–7 categories" of real multi-classification.
  Without the edge, only 57 lipids sit in two categories. The example now drops that edge and
  returns correct counts, and a new warning explains the trap. Three more upstream data defects are
  now flagged where they cause silent wrong answers:
  - arsenolipid formulas are not in Hill order (`C18H35O3As` where ChEBI has `C18H35AsO3`), so a
    formula copied from ChEBI or PubChem matches nothing;
  - four deuterated internal standards carry a formula that contradicts their own mass or ChEBI;
  - three InChIKeys are each shared by two LIPID MAPS IDs.

  A fifth warning is not a data defect: the endpoint sits behind a Cloudflare firewall that answers
  valid SPARQL containing `SUBSTR(` or `CONCAT(` with HTTP 403. The MIE now names the workaround,
  so an agent stops debugging a query that has nothing wrong with it.
- **ChEBI ↔ LIPID MAPS joins returned 0 rows with no error.** LIPID MAPS uses the old `chebi:`
  property names (`chebi:formula`, `chebi:inchikey`), while ChEBI's own RDF moved them to
  `chemrof:`. Neither MIE mentioned the other database. Each now points to its counterpart,
  recommends the InChIKey as the join key (1,498 of 1,500 pairs agree), and says to run the join
  from the `ebi` endpoint.

## [2.15.0] - 2026-09-15

TogoMCP can now help with rare-disease diagnosis. Two new tools wrap the PubCaseFinder service:
one ranks diseases or genes against a patient's HPO phenotypes, the other lists published case
reports for a disease. Two new databases arrive with them: **PubCaseFinder**'s own RDF and
**LIPID MAPS**, the reference lipid classification. The tool list grew, so a client with a cached
tool list sees the two tools only after it refreshes; the two `database=` values work everywhere
immediately. No existing tool, parameter or return shape changed.

<!-- whatsnew: 2026-09-15 | Rare-disease diagnosis support: <strong>PubCaseFinder</strong> now ranks diseases and genes against a patient's HPO phenotypes and lists published case reports, in English and Japanese — plus <strong>LIPID MAPS</strong>, 52,175 classified lipids searchable by the lipidomics shorthand (such as <code>PC 34:1</code>) that result tables report. -->

### Added

- **`pubcasefinder_rank_by_phenotypes` and `pubcasefinder_get_case_reports` — two tools on a new
  `pubcasefinder` sub-server.** The first ranks OMIM diseases, Orphanet diseases or genes by how well
  they match a set of HPO phenotypes: PubCaseFinder's differential-diagnosis scoring, which weights
  terms by information content and matches through the HPO hierarchy. The RDF cannot reproduce this.
  For three Marfan-like phenotypes, a SPARQL "has all three" query finds 6 unordered diseases; the
  ranking puts 9 at score 1.0 and grades every partial match below them. The second lists published
  case reports per MONDO disease, in English (PubMed) or Japanese (J-STAGE). That index is built by
  text mining, not MeSH: 507 of Marfan syndrome's 1,615 reports carry no Marfan MeSH heading, and the
  MeSH route over the pubmed RDF did not finish in 200 s. Results carry names, MONDO IDs and genes, so
  the output of one tool feeds the other. Why only these two: most of the PubCaseFinder REST API is a
  front end over the same RDF that `database="pubcasefinder"` already serves. Two things to know. The
  documented ranking endpoint returns 404, so the tool uses the path the PubCaseFinder web app calls.
  And DBCLS caps API use at 10 requests/minute, 100/hour and 1,000/day for the whole server; the tools
  cache results and refuse with an error, rather than exceed that. New tools reach a client only
  after it refreshes its tool list, so the Usage Guide's stale-tool-list canary now names
  `pubcasefinder_rank_by_phenotypes`.
- **`pubcasefinder` — PubCaseFinder RDF, the 41st database** (RDF Portal `primary`). The knowledge
  base behind DBCLS's rare-disease diagnosis-support service: 18,375 OMIM and Orphanet diseases,
  379,263 disease–phenotype (HPO) annotations from the HPO consortium, Orphanet and DBCLS text
  mining (the text-mined ones cite PubMed articles that carry MeSH subject terms), 15,446
  gene–disease associations, inheritance modes, and the endpoint's only Japanese HPO and disease
  names. The MIE documents traps that return a plausible wrong answer rather than an error: HP
  labels are re-declared by three ontology graphs (×3.15 rows unpinned); 82% of Marfan syndrome's
  322 phenotypes are text-mined only; OMIM and Orphanet list the same syndromes separately (17,830
  diseases collapse to 14,385 MONDO terms); and the article→MeSH predicate is minted without its
  separator (`fabiohasSubjectTerm`), so the correctly spelled one finds nothing.
- **`lipidmaps` — LIPID MAPS Structure Database, the 42nd database** (contributed by @kozo2, #226).
  52,175 classified lipids under the eight-category LIPID MAPS hierarchy, with formula, monoisotopic
  mass, InChIKey, ChEBI/SwissLipids cross-references, and the lipidomics shorthand used in result
  tables (`PC 34:1`): 34,567 structures map onto 6,988 shorthand strings. No other database here
  resolves that notation. It runs on LIPID MAPS' own endpoint, and it breaks habits the rest of the
  corpus teaches. It has no named graphs, so a `GRAPH`/`FROM` pin returns nothing. Its
  category-to-category `rdfs:subClassOf` runs upside down, so the obvious "all lipids in category X"
  query returns 0 rows. Cross-database joins work only when driven from RDF Portal's `ebi` endpoint
  with LIPID MAPS inside `SERVICE`; every outbound `SERVICE` from LIPID MAPS returned a gateway 502.
  The data is CC BY 4.0, so cite LIPID MAPS when you use it.

### Changed

- **The NCBI tools accept E-utilities' own parameter names**: `retmax`/`retstart` on
  `ncbi_esearch` (for `max_results`/`start_index`) and `id` on `ncbi_esummary`/`ncbi_efetch` (for
  `ids`). Agents that know the raw API reach for these names, and until now every such call was
  rejected before it ran: 134 calls in the 2026-07-27→09-15 production log, from claude-code,
  claude.ai, Cursor and scripted clients alike. If both names are sent, `ids` wins over `id`, but
  `retmax`/`retstart` win over `max_results`/`start_index` (those have defaults, so the server can't
  tell whether the caller set them).
- **Old tool names from out-of-date client tool lists now work or explain themselves.** ChatGPT
  connectors cache the tool list and never refetch it, so some still call names this server dropped
  months ago. `ncbi_ncbi_esearch`/`_esummary`/`_efetch`/`_list_databases` (renamed in April) are now
  served under their current names, with a notice at the end of the result telling the agent to have
  the user refresh the connector. Before this, every NCBI call from such a client failed: 107 calls
  in the 2026-07-27→09-15 production log, one Codex user on five separate days in September.
  `find_databases`/`list_databases`/`list_categories` still fail, but the error now says they were
  retired and points to the Usage Guide's Database Catalog instead of a bare "Unknown tool". Neither
  set of names appears in `tools/list`, and the call log keeps the name the client sent.

### Fixed

- **`run_sparql`'s empty-result advice was wrong on endpoints with no named graphs.** Its probe
  for telling "the entity is absent" from "the query is broken" was always
  `ASK { GRAPH <the-graph> { <anchor> ?p ?o } }`. On an endpoint that keeps everything in the
  default graph (LIPID MAPS, PR #226), that probe is false for every entity, so a broken query was
  diagnosed as a true negative. The probe now follows the query's own scoping: it uses `GRAPH` only
  when the query pins a graph.
- **ChatGPT setup instructions: updating the tool list is now described correctly.** Every page told
  users to "re-run Scan Tools, or remove and re-add the connector." OpenAI's help article
  ("Developer mode and MCP apps in ChatGPT", revised about 2026-08-22, checked from a browser copy
  because the page blocks automated fetches) says ChatGPT uses a *frozen snapshot* of the tool list
  and updating it depends on the plan. On **Business**, published apps can't be updated at all, so an
  admin must recreate and republish. On **Enterprise/Edu**, an admin clicks **Refresh** under
  *Action control*, and new tools arrive **disabled** until switched on. So a workspace user following
  the old advice couldn't have fixed it, and an Enterprise admin who refreshed still wouldn't see new
  tools. The intro page, the handbook (EN/JA), the Usage Guide's stale-tool-list row, and the notice
  the server attaches to old tool names now give the per-plan steps. The intro page also notes that
  deep research can use TogoMCP but agent mode can't, that a tool selection applies to one message
  (so @mention it again), and that OpenAI has paused new sign-ups to the $200 Pro plan. The plan tiers
  and menu paths were confirmed unchanged; a third-party blog and OpenAI's undated developer guide
  still disagree with them and were not followed.
- **ChatGPT Pro: add TogoMCP as a Plugin, not from the "MCP" tab.** A Pro user found that when
  TogoMCP is registered from the "MCP" tab, some of its tools are not recognized or used. Adding it
  through the newer **Plugins** page works: Plugins → **+** → Server URL, No Auth → **Create** →
  **Try in Chat**. The page needs Developer mode and a web browser; it doesn't appear in the desktop
  app. The intro page and handbook (EN/JA) now give this as the recommended Pro route, keep the
  App route for Business/Enterprise/Edu, and add a troubleshooting row for "ChatGPT ignores some
  tools". A plugin has no Refresh button, so on Pro a stale tool list is fixed by deleting the
  plugin and creating it again; the server's stale-name notice and the Usage Guide say so.
- **Tutorial HTML regenerated.** The published EN/JA tutorials still said `SERVICE` federation is
  disabled on rdfportal.org, a claim the handbook source had corrected on 2026-08-26 without the
  HTML being rebuilt.

## [2.14.0] - 2026-09-15

Two new databases, both on endpoints of their own rather than on RDF Portal: **WikiPathways**
for community-curated pathway diagrams, and **IDSM**, which adds something no other database here
can do — search by chemical structure. No tool, parameter or return shape changed; both
`database=` values reach every client immediately, including ones with a cached tool list.

<!-- whatsnew: 2026-09-15 | Two new databases: <strong>WikiPathways</strong> — 2,087 community-curated pathway diagrams across 39 organisms, with signed interactions and ontology tags — and <strong>IDSM</strong>, which lets you <strong>search by chemical structure</strong>: one SMILES returns the molecule's identifier in PubChem, ChEMBL, ChEBI, Wikidata, DrugBank and four more datasets at once. -->

### Added

- **`wikipathways` — WikiPathways, the 39th database** (contributed by @kozo2, #223). 2,087
  pathway records across 39 organisms, with gene-product, protein and metabolite nodes, signed and
  directed interactions, Pathway/Disease/Cell-type Ontology tags, and BridgeDb cross-references. It
  runs on WikiPathways' own Virtuoso (`endpoint_name` `wikipathways`), and `SERVICE` federation to
  RDF Portal works from it. The MIE documents five traps that return a plausible wrong answer rather
  than an error — among them that a pathway's record lives at a revision-pinned IRI while the bare
  accession is a different node, and that `dcterms:isPartOf` also points at interactions and
  complexes, so "pathways containing MTOR" reads 304 instead of 107.
- **`idsm` — IDSM (Integrated Database of Small Molecules), the 40th database** (contributed by
  @kozo2, #224). The first database here that searches by **structure**: its `sachem` extension
  runs exact, substructure and similarity searches over nine small-molecule datasets (PubChem,
  ChEMBL, ChEBI, Wikidata, DrugBank, PDB-CCD, MolMeDB, MoNA, ISDB), turning one SMILES into that
  molecule's identifier in all of them — a crosswalk that xref predicates and TogoID cover only
  patchily. The endpoint is PostgreSQL-backed, not Virtuoso, so the literal-typing trap documented
  across the rest of the corpus does not apply there (plain and `^^xsd:string` literals match
  alike), while its own traps do: a union default graph (×30 unpinned), `sachem:topn` capping per
  dataset rather than per query, and broad scaffolds that stay slow however they are capped —
  benzene's 93.9M hits take ~46s even with `LIMIT 20`, against `run_sparql`'s 90s timeout.
- **Intro-page cards for WikiPathways and IDSM.** The database grid is hand-written and not
  checked against the registry, so new databases do not get a card unless someone adds one.

### Fixed

- **WikiPathways: one compound is filed under several ChEBI IDs.** "Which pathways contain
  compound X?" keyed on one ChEBI ID undercounts — nodes labelled "Glucose" point at six ChEBI
  entries, and the most-used one finds 59 pathways where the six together find 109 (×1.85). The
  MIE now says so and shows how to collect the full ID set first.
- **WikiPathways cross-DB example pointed agents at the wrong endpoint** (fixed before merge in
  #223). `xdb_uniprot_reviewed` said `endpoint_name: sib`, but the query reads the WikiPathways
  graph and federates out to SIB, so following it literally returned 0 rows. CI did not catch it
  because `check_mie_examples.py` routes by `database` and ignores an example's `endpoint_name`.
- **`endpoints.csv` had mixed line endings** — the `fantabio` row added in 2.13.0 used LF where
  every other row uses CRLF. Content unchanged.
- **Usage Guide statements that the new databases made untrue.** None of these are generated or
  tested, so they drifted silently:
  - "`primary` hosts 16 databases" — 17 since `fantabio`.
  - Cross-endpoint work was described as TogoID or NCBI only. `wikipathways` and `idsm` can also
    federate with `SERVICE` (to UniProt on SIB and to Rhea); the guide now says so, and that the
    query must run on the calling endpoint.
  - The two-argument `REGEX()` trap claimed to hold on "every endpoint". Re-tested on the two new
    ones: WikiPathways has the bug, IDSM (PostgreSQL, not Virtuoso) does not — so it is 11 of 12.
    The advice (always pass a third argument) is unchanged.

### Changed

- **CI actions moved to their Node 24 releases** — `actions/setup-python` v5 → v7 and
  `actions/github-script` v7 → v9 — clearing the "Node.js 20 is deprecated" warning on every
  Python job. Neither upgrade's breaking changes touch how these workflows use them.
- Container base image digest updated (`astral/uv:python3.12-trixie-slim`, via Renovate).

## [2.13.0] - 2026-09-14

A new database for gene regulation: **Fanta.bio**, the cis-regulatory elements (promoters and
enhancers) behind FANTOM. Until now TogoMCP could say where a gene is and what variants sit in it,
but not which regulatory elements act on it or which transcription factors bind there. No tool,
parameter or return shape changed; the new `database="fantabio"` value reaches every client
immediately, including ones with a cached tool list.

<!-- whatsnew: 2026-09-14 | New database: <strong>Fanta.bio</strong> — 821,722 human and mouse cis-regulatory elements (promoter- and enhancer-level), each with linked genes, transcription directionality and overlapping <strong>ChIP-Atlas</strong> transcription-factor peaks, ENCODE SCREEN cCREs and FANTOM5 annotations. Ask things like "which regulatory elements are linked to this gene, and which factors bind them?" -->

### Added

- **`fantabio` — Fanta.bio RDF, the 38th database.** 821,722 CREs defined from CAGE
  transcription-start activity, 513,895 human (GRCh38) and 307,827 mouse (GRCm38), each classed as
  promoter-level or enhancer-level activity. Each carries a location, a strand-directionality score,
  linked genes (27% of CREs), transcript TSSs within ±500 bp, and overlaps with 11.7M ChIP-Atlas
  antigen peaks (1,839 human / 904 mouse antigens, 51,180 SRA experiments), ENCODE SCREEN cCREs,
  FANTOM5 CAGE peaks and enhancers, and refTSS. It is on the `primary` endpoint we already query,
  so this is a registry row plus an MIE — no new infrastructure.
  The MIE ships 13 live-verified examples (enumeration by gene and by transcription factor, region
  overlap, two aggregations, and joins to the co-hosted `hgnc` and `hco` graphs). It documents the
  traps an agent cannot recover on its own. **fantabio and HCO spell the same chromosome
  differently**: `identifiers.org/hco/11/GRCh38` here versus HCO's backslash form `hco/11\/GRCh38`, so
  an IRI join returns 0 rows; the example joins on the string instead. **11,104 linked-gene nodes name
  several genes at once**, and their symbols cannot be paired with their IDs, so gene questions must
  key on the HGNC/MGI IRI. Labels are plain literals (`^^xsd:string` silently matches nothing),
  antigen symbols follow each species' capitalisation (`CTCF` human, `Ctcf` mouse), refTSS links are
  mouse-only, and most FANTOM5 CAGE-peak IDs are hg19/mm9 coordinates, not the CRE's assembly.
  Every falsifiable claim carries a `check:`; example, gotcha and leakage checks are all clean.

## [2.12.2] - 2026-09-14

The schema guides now check their own answers. Every worked example in an MIE file records
the result it returned when it was verified; until this release nothing compared that record
with what the endpoint returns today, so a query that kept running but started answering
differently looked healthy. Making that comparison — across all 334 examples — is what found
this release's fixes, most importantly a NANDO guide describing a data release that had been
replaced, whose MONDO join was silently missing ~88% of mapped diseases. No tool, parameter or
return shape changed.

<!-- whatsnew: 2026-09-14 | The worked examples in every database schema guide now <strong>check their own answers</strong> against the live endpoints, not just that they still run. The first full comparison found a guide that had quietly gone stale: <strong>NANDO</strong>'s MONDO mapping had moved to a different predicate in an upstream release, so its example join missed about <strong>88%</strong> of mapped diseases. It is fixed, along with two examples that returned duplicate or misdescribed rows. -->

### Added

- **MIE examples now assert their recorded result, and CI checks it.** Spec §4.1 said "a CI job
  can execute every example and assert its `verified` result", but `verified:` was free-form —
  334 examples used 198 different key sets, mostly prose — so the weekly drift job could only catch
  queries that errored or returned nothing. `verified:` now carries at least one reserved key that
  `scripts/check_mie_examples.py` asserts against the live endpoint: `n` (a COUNT), `row_count`
  (below any LIMIT), `min_rows` (LIMIT-capped), `has_values` (identity values; numbers within
  `tolerance`). A mismatch is DRIFT, an unassertable block is MALFORMED, and both fail the PR and
  weekly jobs. The whole corpus was migrated by re-running every example and comparing against its
  old record rather than stamping today's figure over it; the comparison is what surfaced the
  fixes below.

### Fixed

- **NANDO's MIE described a release that is no longer loaded.** NANDO 2026-05-22 moved most
  MONDO mappings from `skos:closeMatch` to `skos:exactMatch`, so the file's MONDO join
  (`xdb_mondo`) silently missed ~88% of mapped diseases. The same release also added the pediatric
  chronic-disease program (notification numbers now repeat across two programs), left 19
  obsolete classes reachable from the program trees, and moved KEGG links to `oboInOwl:hasDbXref`.
  The file was revised against the live graph: both mapping predicates in every MONDO query, the
  designated-disease count scoped to its program (348, matching the official figure), a new
  pediatric enumeration example, and a Virtuoso trap found on the way (a `FILTER NOT EXISTS` on a
  variable bound only by `rdfs:subClassOf+` is ignored when an OPTIONAL follows — 47 rows instead of
  32 — fixed by typing the variable). Every changed claim is dated and carries a `check:`.
- **`chebi` `role_and_hierarchy` returned duplicate rows** — `rdfs:subClassOf+` yields one solution
  per hierarchy path, so its 5 amino acids came back as 18 rows under `LIMIT 20`. Now `SELECT DISTINCT`.
- **`ontology` `part_of_partonomy` named parts that are not in its result** (diencephalon,
  cerebellum); the recorded examples are now ones the query returns.
- Re-measured figures that moved with upstream releases, each with a dated note of the old value:
  `taxonomy` species (+4.9%), `hgnc` EC-code xrefs (+3.8%), `amrportal` subregion countries, `chembl`
  Parkinson mechanisms, `mediadive` recipe rows, `oma`/UniProt function comments, and `pubchem`
  descriptors (every descriptor is now typed twice, CHEMINF and PubChem vocabulary).
- **`go`'s graph-pin warning quoted a ×3.27 inflation that is now ×2.84** — caught by this release's
  own PR check. The set of co-hosted graphs re-declaring GO classes changed upstream (glycosmos'
  glycoprotein graph dropped out, MONDO joined), so the figure, graph list and `check:` were
  re-measured together. The advice — pin the graph — is unchanged.
- **`endpoints.csv` sent NANDO keyword search to OLS4, which does not index NANDO** (0 hits for
  `searchClasses(ontologyId="nando")`). The registry now says `sparql`.

- **Benchmark-leakage gate for MIE examples** (`scripts/check_mie_leakage.py`, MIE spec §4.6).
  §4.6 forbade an example from using a benchmark question's subject as its vehicle and prescribed
  "a one-line grep" at authoring time — nothing ever ran it, and the two leaks it was written
  after (LIM domain/q066, antimicrobial/q075) were caught by eye. The checker matches every
  question's keyword (name and `keywords:NNN` IRI forms), answer heads and answer IDs against
  the examples of each database the question uses, and runs in CI on any PR touching an MIE
  *or* a question. First full run: 19 matches over 100 questions × 37 MIEs, all generic
  vocabulary ("Chromosome" in mco), recorded as reasoned waivers that fail once stale; no leak.

### Fixed

- **UniProt MIE: a protein's canonical isoform is not `isoforms/ACC-1`** ([#219](https://github.com/dbcls/togomcp/issues/219)).
  The `sequence_mass` example taught agents to fetch the canonical sequence by naming the `-1`
  node. Measured across all 575,503 reviewed entries, 782 have a different canonical (fibronectin
  P02751's is `-15`). In 613 of those, a non-canonical `-1` still exists, so the lookup returned
  the **wrong sequence** instead of no rows. The example now uses the rule that holds for every
  reviewed entry: `up:Simple_Sequence` **and** an IRI starting with the entry's own accession.
  Neither condition works alone. The fix also removes two wrong traps: that every sequence node
  is also typed `up:External_Sequence`, and a 200s timeout that no longer happens. The query
  posted in the issue has a bug of its own: its accession test sits inside an `OPTIONAL`, so it
  still returns other entries' sequences. That pitfall is now a trap too. Each new trap carries
  a `check:`.

## [2.12.1] - 2026-09-01

Housekeeping ahead of an upstream deploy. TogoID fixed the malformed `hgnc_symbol`
pattern we reported ([togoid-config#396](https://github.com/togoid/togoid-config/issues/396),
commit `352910c0`), but has not yet published it. Our ranking reads collision scores
from the live config and so needs no change — verified by running `identifyId` against a
config carrying the revised pattern. What did need changing was one guard and one
number, both armed for the moment that fix lands.

### Fixed

- **`getAllDataset`/`getDataset` no longer overwrite a `regex_flavor` TogoID publishes
  itself.** We asked upstream to add exactly that field
  ([togoid/togoid-config#396](https://github.com/togoid/togoid-config/issues/396)), so
  asserting `"ecmascript"` over the top was a latent bug waiting on our own request
  being granted: if TogoID ever switches the published form to `(?P<...)` and labels it
  `"python"`, clobbering that would make us the source of a false claim about someone
  else's data. We now defer to an upstream value and only fill in the default when the
  field is absent. `regex_python` stays correct either way — the rewrite is a no-op on a
  pattern that is already Python-shaped.

### Changed

- **Docs stop hard-coding collision figures that upstream controls.** `hgnc_symbol`'s
  `pattern_collisions` was quoted as `1474` in the client-visible `identifyId`
  description. Ikeda fixed the malformed pattern we reported
  (togoid-config `352910c0`, 2026-09-01), which takes the score to ~1,115 and stops it
  matching CURIEs like `CHEBI:15377`. Scores are read from the live config, so the code
  needed no change — but a docstring quoting a stale number is a docstring lying to the
  model reading it. The description now gives magnitudes and says the figures move.

  No behavioral change on our side, before or after that fix deploys: verified by
  running `identifyId` against a config carrying the revised pattern. Ranking is
  identical for `AEK21611`, `P38398`, `2HHB` and `672`; `CHEBI:15377` simply stops
  offering a spurious `hgnc_symbol` candidate and resolves to `chebi` alone.

## [2.12.0] - 2026-09-01

A same-week follow-up to 2.11.0, from the same reporter testing the thing we shipped
them. `identifyId` answered their question with the right *set* of candidates in the
wrong *order* — which for a client that reads `candidates[0]` is indistinguishable from
being wrong. The fix is a better signal, not better prose: the previous release already
warned against trusting rank, in the description the reporter was reading.

### Changed

- **`togoid_identifyId` now ranks candidates per-ID, not per-pattern.**
  Reported on [#213](https://github.com/dbcls/togomcp/issues/213) after 2.11.0 shipped:
  `pattern_collisions` is a property of a pattern alone and cannot know anything about
  the ID in hand, so for the protein accession `AEK21611` the gene-level `insdc` (63)
  outranked `insdc_cds` (73) — a client taking `candidates[0]` got the wrong dataset
  for the exact case that motivated the tool.

  Candidates are now sorted first on `shape_matches_examples` — whether the ID's
  character-class shape (`AEK21611` → `L3D5`) is one the dataset's *own* published
  examples take (`insdc_cds`: all `L3D5`; `insdc`: `L1D5`/`L2D6`) — with
  `pattern_collisions` breaking ties within a tier. Measured leave-one-out over all
  1,840 published example IDs, top-1 accuracy rises from **73.3% to 82.1%**. Shape only
  ever re-orders; nothing that matched is dropped, so an ID whose shape is absent from a
  dataset's ~10 examples costs a rank, never a result.

  The remaining 18% is irreducible and the tool says so more bluntly than before: a bare
  `672` is a well-formed ncbigene, pubmed, chebi *and* homologene ID, and no property of
  the string can separate them. The description now tells clients outright not to take
  `candidates[0]` blindly — the previous wording said order was "evidence, not an answer"
  and was read past, which is itself the argument for fixing the ranking rather than the
  prose.

### Added

- **`shape_matches_examples` on each `identifyId` candidate**, so a client can see *why*
  something ranked where it did rather than trusting an opaque order.

### Upstream

`catalog` is the literal string `"FIXME"` in **20 of 119** datasets (`affy_probeset`,
`atc`, `uberon`, `rnacentral`, …), also spotted on #213. We pass the field through
untouched — inventing a value would be fabricating metadata about someone else's
registry — so this is reported at
[togoid/togoid-config#396](https://github.com/togoid/togoid-config/issues/396).

## [2.11.0] - 2026-08-31

<!-- whatsnew: 2026-08-31 | TogoID ID conversion stopped misleading callers: a new <code>togoid_identifyId</code> turns a bare accession like <code>AEK21611</code> into the dataset key a conversion route needs, <code>getRelation</code> no longer reports a working route as nonexistent, and dataset ID patterns now ship in a form Python can actually compile. <strong>ChatGPT users must re-run <em>Scan Tools</em></strong> to see the new tool. -->

A release about a discovery surface that lied in three different directions — reported
from the outside, by someone running an automated pipeline where an LLM picks the tool
calls ([#213](https://github.com/dbcls/togomcp/issues/213)). Every one of the three was
a tool saying "no" to something the server would happily have done, which is the worst
shape a bug can take for an agent: it does not retry, it concludes the task is
impossible and moves on. Two of the root causes are TogoID's rather than ours; what
ships here is wrapper-side compensation, with the originals filed at
[togoid/togoid-config#396](https://github.com/togoid/togoid-config/issues/396).

### Added

- **`togoid_identifyId` — resolve a bare accession to its TogoID dataset key.**
  Closes the gap reported in [#213](https://github.com/dbcls/togomcp/issues/213): given
  an identifier like `AEK21611`, there was no supported way to ask which dataset key
  `convertId`'s `route` wanted. Agents guessed, and the guesses were wrong in a
  characteristic way — `ncbi_protein` (GenBank/ENA/DDBJ protein accessions are filed under
  `insdc_cds`), `entrez_gene`, `uniprotkb`. Each guess cost a failed call.

  Candidates are ordered most-specific-first by `pattern_collisions`: how many of the other
  118 datasets' published example IDs that dataset's pattern also matches. The measure is
  data-derived rather than syntactic, which matters — nearly every TogoID pattern contains a
  `+` or `*` somewhere (the optional `(?:\.\d+)?` version suffix alone), so counting
  quantifiers ranks everything as loose. Collisions separate `uniprot` (10) from
  `insdc_cds` (73) from `hgnc_symbol` (1474, a catch-all that matches almost any token,
  `CHEBI:15377` included). Order is evidence, not an answer, and the tool says so: bare
  numeric IDs (ncbigene, pubmed, chebi, …) genuinely cannot be told apart by shape and all
  tie at 170. Narrow with `category=`, or pass a CURIE — `insdc.cds:AEK21611` resolves to
  exactly one dataset.

- **`regex_python` and `regex_flavor` on `getAllDataset` / `getDataset`.**
  TogoID publishes every dataset's ID pattern with .NET/JavaScript named groups —
  `(?<id>...)` — which Python's `re.compile` rejects outright. **All 119 datasets are
  affected**, so the `regex` field was unusable from Python as served. The dangerous part
  is the failure mode, not the incompatibility: a consumer wrapping the compile in a bare
  `try/except` turns "cannot compile" into "matches nothing", which is a silently wrong
  answer rather than an error — exactly what happened to the reporter of #213.

  `regex` is now left byte-identical to upstream and labelled `regex_flavor: "ecmascript"`,
  with a `regex_python` twin beside it. The rewrite only touches group openers (the
  lookahead requires a name character), so lookbehind stays intact.

### Fixed

- **`togoid_getRelation` no longer denies routes that `convertId` traverses.**
  TogoID's relation config is authored one directory per *directed* pair, and only 32 of
  302 pairs are registered both ways — so `getRelation(source="insdc_cds",
  target="uniprot")` returned HTTP 404 `no database config found` while
  `convertId(route="insdc_cds,uniprot")` returned `[["AEK21611", "G0YV74"]]`. `/count/`
  and `/convert` both accept either orientation, which left `getRelation` as the only
  surface that reported a working route as nonexistent — in a *discovery* tool, whose
  whole job is telling the agent what is possible.

  It now falls back to the swapped pair, re-orients `forward`/`reverse` into the caller's
  direction (otherwise each label reads as its own opposite), and marks the result
  `registered_direction: "target-source"`. A pair registered in neither orientation still
  raises, so "no such route" stays distinguishable from "registered the other way".

- **Unknown dataset keys in a route now fail locally, naming the key and a replacement.**
  `convertId(route="ncbi_protein,uniprot")` used to surface TogoID's
  `no route: ncbi_protein <> uniprot` — true, but it does not say which half is wrong or
  what to use instead. `convertId` and `countId` now validate every key against the dataset
  list before spending the request and raise
  `not a TogoID dataset key: 'ncbi_protein' (did you mean: insdc_cds, refseq_protein …?)`.
  Suggestions come from a curated alias table ahead of edit distance, because string
  similarity cannot get this right: `ncbi_protein` is lexically closest to
  `ensembl_protein`, while the answer is `insdc_cds`. If the dataset config cannot be
  fetched, validation is skipped rather than blocking a call that would have worked.

### Upstream

The root causes of the regex dialect and the one-way relation config belong to
[togoid/togoid-config](https://github.com/togoid/togoid-config); the changes above are
wrapper-side compensation. Also worth reporting there: `hgnc_symbol`'s pattern is
`^(?<id>[A-Z0-9_(?:orf)\-]+\@?)$`, where the `(?:orf)` was evidently meant as an
alternation but sits *inside* the character class, making `(`, `?`, `:`, `o`, `r`, `f`, `)`
literal members. That is why it matches `CHEBI:15377`.

## [2.10.0] - 2026-08-29

<!-- whatsnew: 2026-08-29 | When a SPARQL query comes back <strong>empty</strong>, the server now says so and explains why. An empty result has two causes that need opposite answers — the data is genuinely absent, or one line of the query is wrong and the real answer is not zero — and the reply now names the fork and the one probe that settles it. In a month of production logs, empty results outnumbered errors <strong>7.6 to 1</strong> and were mostly going unnoticed. -->

A release about the failures that do not look like failures. Across 2026-07-27..08-29,
`run_sparql` raised 163 times and returned HTTP 200 with an empty result **1,237 times** —
and agents treated the second like a success, abandoning the task at 50.0% after a zero-row
result versus 43.8% after a real one. Roughly 342 of those empty results were a broken query
whose true answer was non-zero, and every one of them reached a user as "there is no data".

### Added

- **`run_sparql` now diagnoses an empty result instead of returning a bare header.**
  This is the server's largest failure mode and it was invisible: across 2026-07-27..08-29,
  `run_sparql` raised 163 times and returned HTTP 200 with an empty result **1,237 times**.
  Agents did not react to the second — abandonment after a zero-row result (50.0%) barely
  exceeded abandonment after a *successful* one (43.8%), and only 6.9% re-read the MIE
  afterwards, the same rate as after a success.

  An empty result is now prefixed with `#` comment lines (the CSV body is preserved
  verbatim below them, so nothing that parsed before stops parsing). The block does not
  merely say "0 rows" — it names the fork the wire format cannot express: **(A)** the
  pattern is right and the data is genuinely absent, which on a sparse database *is* the
  answer, versus **(B)** one triple pattern matches nothing and the real answer is
  non-zero. Of those 1,237, roughly 816 were (A) and 342 were (B), and every (B) was
  reported to a user as if it were (A). The block gives the single `ASK` probe that
  settles it, worded as the pivot the 2-consecutive-SPARQL rule already reserves rather
  than as a third query.

  Two subtler cases are handled deliberately. An **aggregate that is 0 over an empty
  match** — `SELECT (COUNT(*) AS ?n)` with no `GROUP BY` returns one row of `0`, so it is
  structurally fine and invisible to any row-count test — gets the same treatment and the
  same message; add `GROUP BY` and the identical query returns 0 rows instead (both
  verified live 2026-08-29). An **`ASK` that is false** is left alone: it is an answer,
  not an absence, and flagging it would teach agents to distrust it.

  Up to two shape-aware lines are appended, ranked by measured lift in those logs: a
  `VALUES` block of IRIs (17.6% empty vs 8.6% for literal `VALUES`) points at trap #11;
  a query of >=1,200 chars (25.7% empty vs 8.0% at 400-700) gets bisection advice; quoted
  literals point at trap #7. Capped at two, because past that the block stops being read.

  Implemented at the tool layer, not in `execute_sparql` — `chembl.py` and `get_graph_list`
  both parse that CSV, and prose in its return value would corrupt both. Follows the
  existing ChEMBL convention that an empty result is not an endpoint failure and must not
  be reported as one. MINOR when released: behaviour on a success path changes, all
  existing calls still work.

- **Usage Guide: silent-failure trap #11 — cross-namespace joins through TogoID relation
  graphs.** A relation graph (`dataset/togoid/relation/<a>-<b>`) keys each side by TogoID's
  canonical IRI for that dataset, which is frequently *not* the form the source database's own
  graph mints: `chembl` uses `rdf.ebi.ac.uk/resource/chembl/molecule/CHEMBL25`, the relation
  graph holds `identifiers.org/chembl.compound/CHEMBL25`. The join finds no shared RDF term and
  returns 0 rows with HTTP 200. Production logs (2026-07-27..08-29) show a MassBank spectra
  lookup failing this way for every compound it asked about.

  The rule is **not** "always use identifiers.org" — the form varies per dataset, and assuming
  it would introduce the same bug in the other direction. Verified 2026-08-29: `ncbigene-go`
  and `ensembl_transcript-go` key on `identifiers.org/`, while `chebi-inchi_key` keys ChEBI as
  an OBO PURL and `nando-mondo` pairs an OBO PURL with a `nanbyodata.jp` IRI. The guide gives a
  one-row probe that reports both sides before the join is written.

  This was documented only in `massbank.yaml`, so it reached an agent only if it happened to
  open that file first; the convention belongs to the relation graphs, not to any one database.
  A matching TROUBLESHOOTING row notes that on a sparse database the empty join is
  indistinguishable from a true negative.

## [2.9.1] - 2026-08-26

<!-- whatsnew: 2026-08-26 | The per-database schema guides that steer every SPARQL query are now <strong>re-checked against the live endpoints automatically</strong>, weekly. The first full audit corrected <strong>28 incorrect warnings</strong> across the corpus — most of them claimed a query would time out when it in fact returns a plausible but <em>wrong</em> answer in seconds, which is the failure that actually costs you. -->

A correctness release, not a feature one: the tool surface is byte-identical (no tool, parameter or
return shape added, removed or renamed — verified by diffing the assembled schema). What changed is
the accuracy of what the server *tells* an agent, and whether anything checks it.

Two findings drove it. First, MIE prose was never executed the way MIE examples are, and it had
rotted: of 37 "this times out" warnings in the corpus, **28 were wrong**, and after accounting for
Virtuoso's buffer cache exactly **one** survives. Second, the instruction telling agents to read the
MIE file before querying had been sitting in a docstring that FastMCP does not serve — no client had
ever received it.

### Added

- **`check:` — falsifiable MIE prose is now machine-testable** (MIE v3 spec §3.6, new
  `scripts/check_mie_gotchas.py`). A `global_gotchas` `say` or a `traps_avoided` line that asserts a
  count, a multiplier, "returns 0 rows", "is not here" or "does not run" must now carry a `check:`
  block — one or two SPARQL queries plus the expected outcome — which the script re-executes against
  the live endpoint. Five kinds: `count`, `ratio`, `zero_rows`, `absent`, `error`.

  **Why this exists.** `check_mie_examples.py` has executed every example query a reader might copy
  since 2026-07. Nothing executed the claims a reader is meant to *believe*. On 2026-08-25 four MIE
  headers were cross-checked against the live SIB endpoint for the first time, and all four carried a
  factual defect — while their example queries were clean, because examples get run and prose does
  not. `uniprot`'s `reviewed_filter` prescribed the *reverse* of the portable literal form; `oma`'s
  `mandatory_graph_pin` claimed ×2.00 where the realistic join measures ×6.29; and **six separate
  "this times out" warnings turned out to describe operations that finish in 0.2–41 seconds.**

  `kind: error` is the load-bearing one: under it, an operation that **completes** fails the check.
  Six-for-six in the same direction is structural, not luck — nobody writes "this hangs" just after
  watching something return, so a false timeout is always inherited and then never re-tested, because
  the warning's own advice is not to run it. It is a claim that immunises itself against the
  experiment that would kill it, and it does real damage: it converts a route that answers in a
  second into one the reader is told to avoid — spec §4.4's failure arriving through the opposite
  door.

  `check:` blocks are **stripped by `get_MIE_file` before serving** (`_strip_check_blocks`), so they
  cost the reader nothing and a deliberately-broken `zero_rows`/`error` query is never shown to an
  agent told that every SPARQL string in the file is a verified route. They are excluded from the
  §5 item 7 byte-share measurement for the same reason. `mie_spec` stays `3`: the key is additive,
  and consumers test that field for equality, so bumping it would strand every reader over a change
  that breaks none — the spec now says so explicitly.

- **`.github/workflows/mie-drift.yml`** — neither MIE checker had ever been wired to CI, so both ran
  only when someone remembered. A PR touching an MIE now runs both against just the files it
  changed; a weekly sweep runs the whole corpus and keeps **one** issue updated. Network failure never
  fails either job — both scripts already separate a dead gateway from a wrong claim, and an outage
  reading as drift would make the signal worthless inside a month.

### Fixed

- **The `get_MIE_file`-first instruction never reached a single client.** `run_sparql` carries an
  explicit `description=` on its `@mcp.tool` decorator, and FastMCP serves that *instead of* the
  docstring — so "Use `get_MIE_file()` to understand the RDF graph structure", which had lived in the
  docstring body, was invisible to every agent that ever called the tool. Moved into the served
  description and strengthened: it now orders the call (`FIRST`, per database, per session) and names
  the real consequence. Deliberately NOT "your query will fail" — skipping the MIE file does not
  produce an error, it produces a well-formed wrong answer, and an agent told to watch for a failure
  reads a clean result as success. The description now says so, with the measured inflations (×3.27,
  ×6.29, ×45,360, all returned in seconds) as evidence.

  The same reminder is now also on the **`sparql_query` parameter**, because that is the field the
  agent is filling in at the moment it types a triple pattern — the moment CLAUDE.md identifies as
  where these traps get missed. `endpoint_name`/`endpoint_url` gained the priority rule
  (`endpoint_url > endpoint_name > database`) they only documented in the dropped docstring body.

- **One source per parameter — the duplicated half had already rotted.** Where a parameter has a
  `Field(description=...)`, its docstring `Args:` line is dead text that no client ever receives.
  Measured across the corpus: 107 parameters were Field-only and 28 Args-only (both fine, single
  source), but 11 carried both — **and 7 of those 11 had already diverged.** A 64% drift rate in
  exactly the duplicated set, and always in the same direction: the `Field` got improved and the
  `Args:` line was left behind. `run_sparql.sparql_query`'s dead line still called it merely "the
  SPARQL query to execute", omitting the entire graph-pinning warning; `endpoint_url`'s omitted the
  priority rule. The stale copy is the one a maintainer reads.

  All 16 dead entries removed (11 detected plus 5 more nested under PDBj's indented sub-headings —
  the same nesting that hid them from FastMCP in the first place). Verified by snapshotting all 29
  tool descriptions and 146 parameter descriptions before and after: **zero served bytes changed.**
  That check earned its keep — deleting `get_graph_list`'s now-empty `Args:` section removed the
  boundary FastMCP uses to stop parsing, which silently appended a stray `Returns:` block to its
  served description. Caught and fixed before it shipped.

  Guarded by a test that detects duplication by provenance (served text absent from the docstring ⇒
  Field-sourced ⇒ any `Args:` entry for it is dead), so the pattern cannot creep back.

- **Convention settled: docstring by default, `description=` only when the text must
  interpolate.** The two are not interchangeable and not additive — a `description=` REPLACES the
  docstring body — so mixing them creates a second copy that rots, which is precisely how the
  `get_MIE_file` instruction above ended up invisible. The deciding constraint is mechanical, not
  stylistic: **an f-string cannot be a docstring** (`__doc__` becomes `None`), so a tool whose text
  injects a runtime value has no choice. `run_sparql` lists the live 37-database registry and the
  endpoint names, so it keeps `description=`; its docstring now holds no second copy to drift from,
  only a maintainer note saying where the contract lives.

  `get_graph_list` was using `description=` for a string that interpolates **nothing** — paying the
  drift tax for no benefit, with a fully dead docstring underneath. Converted to docstring-only:
  one copy, and the `Args:`/`Field` layering keeps working. All seven substantive claims from the
  old string were checked present in the new one (an assertion caught one — the graph-ranking rule
  had been narrowed to the bypass branch — before it shipped). `rdf_portal.py` is down to a single
  `description=`, on the one tool that genuinely needs it.

- **58 tool parameters shipped with no description a client could read**; now zero. Two distinct
  causes, neither visible in the source:
  - **Docstring layout the `Args:` parser cannot map.** PDBj's seven structured filters (`method`,
    `res_min/res_max`, `source`, `ligand`, `formula`, `smiles`) were documented under an *indented
    sub-heading*, and TogoVar's four region/frequency filters as *combined* entries ("start, stop:").
    Both read well to a human and yield nothing to the schema. Now explicit `Field(description=...)`,
    which beats the docstring regardless of layout.
  - **`Annotated[T, Field(...)] | None` buries the description in `anyOf[0]`** instead of putting it
    on the property. Write `Annotated[T | None, Field(...)]` — union *inside* the Annotated. Six
    parameters were affected.
  - The 47 query-alias parameters (`search`/`term`/`keyword`/`keywords`/`search_term`/`name`) were
    blank; they now say what they alias and that supplying two conflicting values raises.

  Guarded by two new tests that assert on the **assembled tool list** rather than on `__doc__` — the
  only way to catch this class of defect, since the source looks correct in every case. Both fail
  against the pre-fix tree.

- **The corpus-wide timeout sweep: 31 more claims tested, 22 of them false.** Following the four-file
  header sweep above, every remaining `timeout`/`unrunnable` claim in the corpus was re-measured against
  its live endpoint — 31 claims across 14 databases and 6 endpoints (`amrportal`, `chembl`, `ddbj`,
  `ensembl`, `go`, `hco`, `mesh`, `mogplus`, `ncbigene`, `pubchem`, `pubmed`, `pubtator`, `reactome`,
  `taxonomy`). **Combined with the earlier six, 28 of 37 timeout claims in this corpus were wrong**, and
  after accounting for the cache effect below, **exactly one survives**: `ddbj`'s `gene_cds_protein`
  COUNT(DISTINCT), which failed five consecutive runs, warm and cold.

  What the false ones were hiding, in every case, was a *silent wrong answer* wearing a timeout's
  clothing. `hco` warned that an unscoped cytoband query "TIMES OUT at 60s"; it returns 78,201,718 rows
  in 3.8s against HCO's own 1,724 — a **×45,360 scope bleed**, the widest in the corpus, delivered in
  under four seconds. `ddbj`'s unpinned feature join is a **635,762,148-row Cartesian product**, not a
  hang. `go`'s unpinned label query is a ×3.27 overcount in 8s. A reader told to expect a hang watches
  for the wrong symptom entirely — and the ones that answer fastest are the ones that mislead best.

  `pubtator`'s `annotation_count_ceiling` was the sharpest case: it said an unscoped range filter "times
  out, it does NOT return 0 fast." It returns 0 in 1.4s. The warning was not merely wrong, it was
  precisely inverted — it named the correct observation and denied it.

  Where a claim was false, the prose now states what actually happens plus the measured figure, and
  carries a `count`/`ratio` `check:`. Where it was true (`ddbj` ×2, and the shapes that are genuinely
  expensive) it carries `kind: error` or a calibrated cost. 49 checks now run corpus-wide.

- **Runtime is a property of the cache, not of the query — and it broke three "confirmed" timeouts.**
  Four claims survived a *first* re-measurement, so they were written up as `kind: error`. Re-running
  them exposed Virtuoso's buffer cache: `ncbigene`'s un-scoped gene enumeration and `pubmed`'s STRSTARTS
  topic COUNT both collapsed from >75s to **0.1s on the very next run**, and `pubchem`'s open STRSTARTS
  did the same after failing three times in a row. A single cold measurement is how a false timeout gets
  written; a single cold *re*-measurement is how one gets confirmed by mistake.

  All three were rewritten as calibrated costs ("exceeded 75s cold, 0.1s warm — budget for the cold
  case") and check a stable figure — the result value, or the fix the gotcha prescribes — because a
  `kind: error` check on a cacheable query is a coin flip that will redden CI for no reason. The spec
  (§3.6) and the skill (Phase 5e-2) now require running a candidate `kind: error` query **at least
  twice**, and pass the operational half to the reader: **never diagnose a query's correctness from how
  long it took.** Fast may only mean warm — and every silent-wrong-answer trap in this corpus is fast.

- **`supercon`'s `synthesis_text_search` example returned 0 rows** (found by the first full-corpus run of
  `check_mie_examples.py`, outside the sweep). It joined `?sample sio:SIO_000008 ?prep`, but
  `Schema:SamplePreparation` is 97% orphaned — only 654 of 22,165 nodes have any incoming edge, and none
  of the 32 sinter matches does. Its `verified: {matches_for_sinter: 32}` was the count for the query
  *without* that leg: the figure and the shipped query had never described the same thing. The leg is
  gone, the orphan rate is documented and checked, and the `bif:contains` lesson the example exists for
  is intact.

- **Four MIE files corrected against the live endpoint** (`uniprot`, `rhea`, `oma`, `bgee`), every
  figure re-measured 2026-08-26 rather than carried over:
  - `uniprot`: `reviewed_filter` said to use integer `1` and that `true` returns 0 rows. Backwards for
    portability — this Virtuoso treats them identically (589,957 either way), but on UniProt's *own*
    endpoint `1` returns 0 and only `true` matches, which is why replayed upstream queries died.
    `flat_lineage` and the `xdb_rhea` trap both blamed timeouts that do not happen (the transitive
    lineage form is *rejected* outright, or merely 30× slower; the aggregate join takes 16.8s).
    `schema_delta` called `dcterms:identifier` absent from every UniProt graph — six graphs carry it,
    1.6M triples in `citations` alone. The OMA re-typing was understated 52× (17,544,694, not the
    335,971 that is just the reviewed overlap).
  - `oma`: three claims all warned that something *hangs* when it in fact completes — the unpinned
    gene join returns a ×6.29 wrong answer in 0.8s, the two whole-class COUNTs take 18s and 41s (they
    were recorded as uncountable estimates), and the unbound prefix scan takes 30.4s. `organism_no_label`
    forbade the scientific-name route, which works when pinned — a §4.4 violation found inside our own
    corpus, now the first-class example `species_by_scientific_name`.
  - `rhea`: a release moved every count (18,071→18,854 master, 17,635→18,184 approved, 14,485→17,265
    named compounds). `count_timeout` was false end to end (0.2s / 0.3s). `schema_delta` said
    stoichiometric coefficients cannot be read as numbers; they can, and it is now a worked example.
    Added the direct UniProt reaction-level join (`up:catalyticActivity`/`up:catalyzedReaction`) that
    upstream examples use throughout and this file reached only via the many-to-one EC detour.
  - `bgee`: `huge_call_table` said an unfiltered COUNT times out — the bare typed COUNT returns
    709,482,280 in 4.7s; what costs 129s is an aggregate that *joins through* the call table, so the
    old wording had readers avoiding the cheap query to dodge the expensive one. Genes carry seven
    `rdf:type` assertions, not six, and only 87% carry all seven. `up:commonName` **conflicts by case**
    across co-tenants ("human" vs "Human") on the predicate most upstream Bgee examples filter by.
    `lscr:xrefUniprot` is 16-valued for one gene, half of it unjoinable mnemonic forms — not the two
    forms documented.

- **`graphs.absent_here` (uniprot)** — graphs this endpoint does *not* have, declared positively.
  `uniparc`, `uniref` and `chebi` are absent; the EC and DB-registry graphs are renamed (`enzyme` vs
  `enzymes`, `databases` vs `database`); and Rhea is at `rdfportal.org/dataset/rhea`, not the upstream
  `sparql.rhea-db.org/rhea`. A graph merely missing from a list is indistinguishable from one nobody
  wrote down, and naming a graph that does not exist returns 0 rows with no error — this was the
  single largest cause of silent failure when upstream queries were replayed (13 examples on the
  missing graphs, 6 more on the Rhea IRI alone).

- **`SERVICE` is not disabled on rdfportal** — corrected in the tutorial (EN + JA) and the `prism`
  skill, which all three said it was. A bounded `SERVICE` reaches out and returns real rows (a
  nonexistent host fails with `HTCLI HC001`, proving the traffic is real). What fails is federation
  *in practice*: an unbounded federated join ran past 130s with no result, and Virtuoso rejects
  aggregates and `BIND` inside a `SERVICE` block (`SP031`). **The advice is unchanged** — join inside
  one endpoint with `GRAPH` — but "disabled" tells a reader not to try, while "does not scale" leaves
  a small bounded `SERVICE` available when nothing else reaches.

- **`check_mie_examples.py` no longer walks into `check:` blocks.** Half the check kinds hold a query
  written to fail, and all of them would have been reported as broken examples.

### Changed

- **`mie-generator` skill: Phase 5e-2 and the Phase-2g→`check:` handoff.** Phase 4 now says to paste
  the pinned/unpinned queries Phase 2g *already ran* straight into the `check:` rather than composing
  new ones — the cheapest recurrence prevention available, and it closes the gap where a hand-written
  check "confirms" a figure measured separately (worse than no check, because it looks verified).
  Phase 5e-2 requires `check_mie_gotchas.py <db>` clean, and singles out timeout claims: re-measure
  every inherited one, and if it completes, the note is not "this became stale" but "this was wrong".

### Changed

- **Tutorial: an RDF/SPARQL primer before the first query.** Chapter 0 gains a "What are RDF and
  SPARQL" section and chapter 3 a data-model preamble, both in Japanese and English. The framing is
  deliberately narrow — the reader is not being taught to *write* SPARQL (the AI does that), only the
  four words needed to follow what it does and to distrust a number that comes back: predicate, IRI,
  graph, triple. Each is tied to the failure it causes (wrong predicate → 0 rows; unpinned graph →
  wrong count), so the vocabulary arrives attached to a symptom the reader will actually meet.
- **Tutorial: an English slide deck** (`slides/togomcp-tutorial-en.html`), 64 sections mirroring the
  Japanese deck.

### Added

- **`tutorial/check-consistency.py`** — cross-file check that every measured figure in the teaching
  material agrees. The slide decks are hand-written HTML and sit outside `build-handbook.py`, so
  editing a number in a handbook `.md` never propagated to them: a re-measured PDB per-method
  breakdown stayed wrong on the slides for months, and was nearly projected to a room. The figures now
  live in one table and the build fails on disagreement. Also adds a `<!-- nobuild -->` marker for
  maintainer-only notes that should reach neither audience.

## [2.9.0] - 2026-08-21

Repairs five readers that the v2→v3 MIE flip (2026-07-24) silently stranded, and adds the marker that
would have made all five fail loudly on day one.

None of them raised. Each used `.get()` with a fallback against a v2 key name that v3 had renamed, so a
missing key was indistinguishable from "nothing recorded" — and each was covered by a test that built
its own v2-shaped fixture instead of reading the shipped corpus, so the suite stayed green for a month
while the functions returned nothing for all 37 databases. That is the actual defect being fixed here;
the individual repairs are downstream of it.

MINOR rather than PATCH: no tool, parameter, or return shape changed, but `get_MIE_file` now returns a
document carrying one field it did not carry before, and a documented log field changes value.

### Added

- **`mie_spec: 3` — a machine-readable format marker**, the first key of every MIE file (+0.33% corpus
  bytes). Every file already declared "MIE v3" in a leading *comment*, invisible to every parser; the
  format could only be inferred from which key names happened to be present. `load_mie_dates` now skips
  and logs any file whose spec it does not recognize, and `tests/test_stats.py` asserts all 37 declare
  it — so an unreadable corpus is visible rather than empty. Documented in `MIE_v3_spec.md` §2, which
  also records why a hand-maintained *content* version is **not** coming back: v2 had one, its values
  ran 1.2–7.1 with no cross-file meaning, and its only consumer hashed it.

### Fixed

- **`mie_bundle_version` was frozen, and failed deceptively.** It hashed each MIE's `mie_version:`
  field, dropped in v3, so every lookup returned `None` and the digest reduced to a hash of the *file
  names* — stuck at `91ba06da8a78` across a month of edits while still looking like a healthy 12-hex
  value. It stamps every tool-call log record's `meta`, where its whole job is identifying which MIE
  content was live when a query ran, so **log records between 2026-07-24 and 2026-08-21 cannot be
  attributed to an MIE bundle**. Now a derived `sha256` over file bytes, which moves on any edit,
  add, remove, or rename. The old test asserted the value was truthy and 12 characters — a filename
  hash satisfies both; the new one asserts the property.
- **The MIE-trap-candidate date filter had been inert since the flip.** `load_mie_dates` scanned for
  `mie_created`/`mie_updated`, absent from v3, and returned `{}` for all 37 databases, so correction
  #1 of the feed (drop failures predating the current MIE) excluded nothing and `excluded_pre_mie` was
  always 0 — fail-open, so the feed was noisier than designed, never wrong. Now reads
  `min(examples[].verified.date)`, which is spec-required and 37/37 populated. **`min`, not `max`:**
  typically only 1–2 of a file's 8–15 examples carry the newest date, so `max` would let a single
  re-verified example advance a whole database by up to 29 days (chembl) and suppress a month of real
  trap signal. Parsed as YAML rather than regex — `verified:` ships in three syntactic shapes across
  the corpus, and `pyyaml` is a hard dependency, so the old "no YAML dependency" constraint bought
  nothing.
- **`_mie_trap_banner` read v2 first and v3 as fallback** — a two-day compat shim from the migration
  that the flip inverted and nobody re-ordered, leaving the dead path checked first for a month. v2
  reads removed; banner output verified byte-identical across all 37 files.
- **`MIE_v3_spec.md` contradicted itself** on the `entity_counts` timestamp key: §2 said `on:` while
  §4.1 forbids it (YAML 1.1 parses bare `on` as boolean `True`). §2 now says `date:`. The trap has not
  fired anywhere — 0 boolean-keyed entries corpus-wide.
- **The tutorial silently lost a table.** `build-handbook.py`'s workshop/public marker patterns ended
  in `\n?` to swallow the marker's own line. Where a marker sits *inline* — mid-sentence or at
  end-of-line, as in chapter 1's intro and the exercise files — that ate the line's newline instead,
  collapsing the blank line after it so the following paragraph and table ran together. python-markdown
  then gives up on the table and emits it as prose full of pipe characters: **no error, the table just
  disappears.** Chapter 1's Route A/B/C table was lost this way in all three generated documents. The
  patterns now match the marker pair only and never touch surrounding whitespace (an earlier attempt to
  branch on line position swallowed content wherever two markers shared a line). Because the failure is
  invisible, the build now counts source tables against `<table>` in the output and exits non-zero on a
  mismatch. Regenerating restores **+1 table** in each of `tutorial-ja`, `tutorial-en`, and the Japanese
  handbook; the instructor fallback document is unaffected.

### Removed

- `scripts/bootstrap_mie_keywords.py` (+ its gitignored output) — the fifth casualty. It read
  `schema_info.title/description` for its inputs, 0/37 in v3, and emitted an empty suggestions file:
  output that looks like "no keywords needed". Its job now belongs to the `mie-generator` skill's
  `discovery` block.
- `scripts/run_docker.sh` — unreferenced, pre-dates `deploy.sh`, and actively hazardous: it uses
  `docker` rather than rootless podman and sets neither `TOGOMCP_ALLOWED_HOSTS` nor
  `TOGOMCP_FORWARDED_ALLOW_IPS`, walking a follower into both silent failures CLAUDE.md documents.
- Dead constants and imports: `KW_SEARCH_INSTRUCTIONS` (pointed at a directory that does not exist),
  `kgml._RELATION_CLASSES`, an unused `retmax` local, and three unused imports.

### Notes

- `benchmark/studies/ablation/` is **also** v2-pinned — its `CANONICAL_SECTIONS` has zero overlap with
  v3 and `--mie-dir` defaults to the live corpus, so a re-run today strips 0 of 11 sections and every
  "ablated" arm is a duplicate baseline. Its banked `FINDINGS.md` remain valid (produced against the
  v2 corpus). Documented in its README rather than fixed; reviving it means re-deriving the sections
  and the `GROUPS` partition from `MIE_v3_spec.md` §1.3.

## [2.8.0] - 2026-08-21

A tutorial, and the routes to serve it. Nothing on the tool surface changed — no tool, parameter, or
return shape — so an agent sees exactly what it saw in 2.7.8. This is MINOR rather than PATCH because
the server gained a user-facing capability it did not have: it now serves documentation of its own, at
its own origin, in two languages.

The gap this closes is an onboarding one. The landing page could get a user connected and then left
them there; the measured failure modes of *using* the thing — asking a question no database can answer,
believing a fluent answer that came from the model rather than the endpoint, not noticing a count is
wrong rather than the answer — were written down nowhere a new user would find them.

<!-- whatsnew: 2026-08-21 | A <strong><a href="/tutorial">self-study tutorial</a></strong> now ships with the server — nine chapters and an appendix taking a life-science researcher from a first question to a result they can defend, plus exercises with worked solutions. No RDF or SPARQL background assumed; also in <a href="/tutorial/ja">日本語</a>. -->

### Added

- **Tutorial pages, served by the server itself** at `/tutorial` (English) and `/tutorial/ja` (Japanese).
  A single self-contained HTML handbook each, built from `tutorial/` and bundled under
  `data/docs/tutorial/`, so they deploy with the wheel and need no separate hosting. Content: setup by
  three routes, two worked demos, how the MIE/SPARQL layer actually works, a deliberate *failure* demo,
  question-writing patterns, a four-step verification procedure, troubleshooting, and seven exercises
  with worked solutions. The two languages cross-link to each other.
- The intro page now points at the tutorial from the hero, the sticky menu, the end of the Setup
  section, and the footer — previously nothing on the landing page led a new user past "it is
  connected" to "here is how to use it well".

## [2.7.8] - 2026-08-20

Three field reports, no tool, parameter, or return shape changed — two MIE files and one docstring.
The common shape is a query that runs, returns rows, and is wrong or fragile in a way nothing signals.
Worth noting for anyone triaging the next one: **two of the three reports named the wrong cause**, and
the investigation only found the real one because the claim was reproduced rather than accepted. The
ChEMBL report was right. The UniProt performance report blamed a `FILTER(CONTAINS())` that turned out to
be the smaller half of the problem — a missing `FROM` pin was the larger. The `search_uniprot_entity`
report described a silent full-text fallback that does not exist; the tool was working, its docstring was
incomplete, and the results that looked wrong were correct. Deliberately no `whatsnew` marker: none of
this is visible to a user who is not writing SPARQL or tool queries by hand.

### Fixed

- **`chembl.yaml` did not warn that one UniProt accession maps to SEVERAL ChEMBL targets of different
  `cco:targetType` — so the obvious `?target a cco:SingleProtein` silently returns a fraction of the
  answer.** ChEMBL curates a mechanism onto whichever target entity the curator judged right, and that is
  frequently *not* the single protein: P10253's VOGLIBOSE and CELGOSIVIR hang off the PROTEIN FAMILY
  "Alpha glucosidase", and P18505 (GABA-A β1) has **no** mechanism on its single-protein target at all —
  all 69 of its drugs, the benzodiazepines and anaesthetics among them, sit on PROTEIN COMPLEX / PROTEIN
  COMPLEX GROUP targets. Measured 2026-08-20: SINGLE PROTEIN carries only 4,948 of 6,990 mechanisms
  (70.8%), so the type pin discards 2,042 of them, and 1,974 of the 12,253 UniProt-linked accessions
  (16.1%) map to more than one target type. There is no error and no empty result — just a short answer,
  which is what makes it worth a file entry rather than a docstring line.

  A new verified example, **`moa_target_types`**, carries the positive route: bind `cco:targetType` as a
  returned column instead of pinning an `rdf:type` class. That works because `cco:targetType` is on all
  17,803 Target entities and on **zero** TargetComponents, so it admits every target kind while still
  keeping components out of `?target` — which matters, because simply deleting the type pin is the wrong
  fix: `cco:hasProteinClassification` and `cco:organismName` are carried by TargetComponents too. There is
  also no `cco:Target` umbrella class to pin instead (`?t a cco:Target` returns 0 rows), so an `rdf:type`
  constraint can only ever name one kind. On the example's three accessions the query returns 143 rows /
  76 molecules; with the pin, 5 rows / 5 molecules.

- **The same trap was live in two existing examples, and both now say so.** `class_enum` returns 29 of the
  48 typed human phosphodiesterase targets — the families (including "Phosphodiesterase 4"), selectivity
  groups, protein-protein interactions, the complex and the chimera all carry the same classification IRI
  and were being dropped. `moa_integration`'s pin is a deliberate narrowing and stays, but now records what
  it omits and points at `moa_target_types`. Following the placement rule in the MIE spec, the finding is
  filed as a worked example plus `traps_avoided` lines rather than a `global_gotchas` paragraph: it has a
  concrete query that avoids it, and a query an agent can copy is worth more than prose it must translate.

- **`uniprot.yaml`'s `sequence_mass` example was fragile under extension, and the cause was not the one it
  looked like.** The example selected the canonical isoform with `FILTER(CONTAINS(STR(?seq), "/P01308-1"))`
  and carried **no `FROM` pin** — so it ran against the union of all 63 graphs on the SIB endpoint, OMA's
  584M triples included. Alone it returned in 0.19s; bolt on two `OPTIONAL`s and it did not finish. The 2×2
  measured 2026-08-20 (`OPTIONAL`s on `rdfs:seeAlso`/`up:database` and `up:classifiedWith`/`rdfs:label`):
  unpinned `FILTER` form **>200s, no result**; unpinned direct-IRI form **>200s** as well; pinned `FILTER`
  form **5.6s**; pinned direct-IRI form **~1.5s**. So the missing pin — which the file's own
  `union_inflation` gotcha already prescribes — was the larger half, and naming the IRI removes the
  remaining ~4×. The example now pins the graph and states `isoforms/P01308-1` directly: no `?seq` variable,
  no post-filter, 0.4s standalone.

  Three findings from verifying the replacement are recorded as `traps_avoided` rather than left implicit.
  `isoforms/ACC-1` is **not** universal — 2,985 of 3,000 sampled reviewed human entries have it, and the
  rest start at `-2`, `-3` or `-5` because the canonical was merged or demoted, so a direct-IRI lookup that
  returns 0 rows needs the accession-scoped fallback. The cross-accession trap the example already warned
  about is not a one-off: O94854 hangs five `Q9UPN3-*` isoform nodes off `up:sequence` and has no
  `O94854-1` node at all. And every sequence node is typed **both** `up:Simple_Sequence` and
  `up:External_Sequence`, so binding `?seq a ?class` doubles the rows.

- **`search_uniprot_entity`'s docstring never mentioned the `go` field, which reads as a silent failure when
  it is not one.** A `go:0043202` query returns proteins that look unrelated to lysosomes (keratocan,
  osteomodulin, syndecan-3), and with `go` absent from the documented field list the natural conclusion is
  that the tool accepted an unsupported field and fell back to full text. It does not: all three proteins
  genuinely carry `GO:0043202` in UniProt's own RDF (confirmed by SPARQL), and an unknown field name is
  rejected upstream with HTTP 400 (`'go_id' is not a valid search field`), surfacing as this tool's
  documented `"Error:"` string. The docstring now documents `go` along with the two ways it *can* mislead —
  the ID must be zero-padded to 7 digits (`go:43202` is a valid field with an unmatchable value: 0 rows,
  HTTP 200), and the match includes GO **descendants** (192 reviewed entries carry GO:0043202 directly, 214
  once its two children are counted). A new warning at the top of the docstring states the actual failure
  mode: a bad *field name* errors, a bad *value* is what fails silently.

## [2.7.7] - 2026-08-20

Logging release: the client IP can now be recorded in the clear, so an abusive caller can be
identified and blocked rather than merely counted. **No tool, parameter, or return shape changed** —
this is a patch against the tool surface, which is the contract semver applies to here. The change
that matters most is the one under *Fixed*: the address the log recorded was caller-supplied and
therefore spoofable, which was survivable while it was only ever hashed and is not survivable once
it is meant to identify someone.

### Added

- **`TOGOMCP_LOG_RAW_IP`: record the client IP in the clear, for abuse attribution.** Off by
  default. When set (`1`/`true`/`yes`/`on`), each tool-call record gains an `ip` field carrying
  the raw client address alongside the existing `ip_hash`, plus `forwarded_for` — the raw,
  untrusted `X-Forwarded-For` chain, kept verbatim next to the observed peer so the two can be
  compared. **This reverses a guarantee `log_file_specs.md` previously made unconditionally**
  ("client IPs are never stored raw"); that document's privacy model has been rewritten rather
  than patched, and now states the trade explicitly: with the knob on, the log is personal data
  and `/stats/log` streams it verbatim to whoever holds the dashboard credentials. The knob is
  fail-closed — absent, empty, or misspelled all mean off — so a `deploy.sh` env-forwarding miss
  loses the raw address instead of silently leaking one. Wired into all three places a knob must
  appear (`compose.yaml`, `.env.example`, `deploy.sh`'s forwarded list).

  `ip_hash` is still written unconditionally and remains what `/stats` aggregates on, so an
  excerpt can be shared with `ip` stripped and still aggregate identically. The dashboard is
  unchanged: reach is a *count* of distinct addresses, never a list, and a regression test now
  pins that no raw address can reach any aggregate.

### Fixed

- **The logged client IP was the caller's `X-Forwarded-For` header, not the peer — i.e. spoofable.**
  The middleware read the header directly, ahead of `request.client.host`, which skipped uvicorn's
  `ProxyHeadersMiddleware` entirely: that middleware substitutes the header into the peer address
  *only* for peers trusted via `forwarded_allow_ips`, walking the chain right-to-left to the first
  untrusted hop. Reading it ourselves meant anyone able to reach the port could write any address
  they liked into the log, and that the stored value was a comma-separated *chain* rather than an
  address. Both were invisible while the field was only ever hashed; neither is survivable once the
  value is meant to identify someone. The middleware now records the peer as uvicorn resolved it,
  leaving the trust decision where it is configured. On the production path (rootless podman, peer
  `10.0.2.100`, inside the default allow list) uvicorn has already substituted the forwarded client
  into that peer, so this yields a strictly better value than before.

  One consequence for anyone reading logs across the change: `ip_hash` was previously computed over
  the *header string* and is now computed over the resolved address, so the same client hashes
  differently on either side of the boundary. Reach counts spanning it can double-count a client.

## [2.7.6] - 2026-08-19

Usage-analysis release: the `/stats` dashboard was reporting numbers that could not be read
correctly, and three of them were actively wrong. **No tool, parameter, or return shape changed** —
this is filed as a patch against the tool surface, which is the contract semver applies to here.
Everything below is aggregation and presentation, computed from the log format as it already is;
the new columns work retroactively on logs already on disk.

The one deployment-facing addition is `TOGOMCP_STATS_EXCLUDE_CLIENTS`, wired into all three places
a knob has to appear (`compose.yaml`, `.env.example`, `deploy.sh`'s forwarded list).

### Added

- **`/stats` co-query attribution: cross-database work is no longer invisible.** A record gets one
  primary database (its `database=` arg), so a UniProt-Rhea join on the co-hosted SIB endpoint was
  filed entirely under uniprot — all 532 of them in 2026-08, while rhea's own row read 1 query and
  looked unused. A new **co-query** column credits every database whose namespace a query actually
  touched, derived from the prefixes already recorded in `extra.query_shape.predicates` (present on
  100% of logged SPARQL, so this works retroactively). It is counted separately from `calls` on
  purpose — one query legitimately credits several databases, and folding them together would stop
  the row adding up. A new **Cross-database joins** table lists the filed-under → also-queried pairs.
- **`/stats` now reports reach, not just volume.** Every per-database and per-tool row carries
  **IPs** (distinct hashed client addresses) and a new **Per client** table gives each client its
  calls, IPs, days, and **calls/IP**. That one ratio is the demand-vs-script tell: in 2026-08
  `openai-mcp` sent 693 calls from 355 IPs (2.0 each — a crowd) while `mcp`, the MCP SDK's default
  client name, sent 8,415 from 11 (765 each — a harness). The same column resolves rows that look
  alike by volume: massbank's 229 calls came from **150** IPs and rhea's 228 from **9**.

  Distinct *sessions* is deliberately NOT reported. It looks like the natural measure and is
  actively misleading: ChatGPT connectors are stateless and open one session per call, so
  `openai-mcp` scores 1.00 calls/session — identical to a scripted sweep, and the opposite of what
  that number suggests. Caveat on IPs: with `TOGOMCP_LOG_HASH_SALT` unset the salt is regenerated
  per process, so one client counts once per server restart. The dashboard says so inline.
- **`TOGOMCP_STATS_EXCLUDE_CLIENTS`** (new, optional) drops named clients from the aggregate — the
  escape hatch for a known self-inflicted source. On this log, excluding `mcp,glyconavi,mcporter`
  removes 29,051 of 33,500 records; massbank's row is untouched at 229 calls / 150 IPs, while rhea
  falls from 228 to 2. It is empty by default and never inferred: which traffic is real is an
  operator's judgement and a wrong guess silently deletes real users. Whatever is excluded is
  stated at the top of the dashboard. Wired into `compose.yaml`, `.env.example` **and**
  `deploy.sh`'s forwarded list — a knob missing from that list is inert in production.
- **MIE traps now name the other databases the failing query touched** (`co_databases`, rendered as
  *also touched*). Three of the uniprot timeouts in this log are Rhea-predicate queries: the gap may
  be in rhea's MIE, which was previously unreachable from rhea's row.

`SIGNATURE_PREFIXES` is precision-biased: a prefix qualifies only if it is declared in an MIE file
*and* binds to a namespace owned by exactly one database, which excludes shared vocabularies
(`obo:`, `sio:`, `bp:`, `orth:`, `faldo:`, …). The cost is a documented blind spot — go, chebi,
mondo, reactome, oma, bgee, hgnc and brenda are expressed *only* in shared vocabularies, so they
always read 0 co-query: undetectable, not unused. Removing that blind spot needs the collection
layer to record namespace IRIs instead of prefix strings, since a prefix string is the client's
choice rather than a property of the data.

**Colliding prefixes are resolved by local name** (`_AMBIGUOUS_PREFIX_QNAMES`). `schema:` is the
live case and it is not a *shared* vocabulary but a *collision*: bacdive, mediadive and taxonomy
bind it to DSMZ's own `https://purl.dsmz.de/schema/`, while massbank binds it to real schema.org —
a trap each of those MIEs already warns about, because declaring the wrong one returns 0 rows with
no error. In this log 128 records used `schema:` under a massbank primary and 10 under bacdive, so
mapping the bare prefix either way would have mis-credited the other. Qnames exclusive to one
database (`schema:describesStrain` → bacdive, `schema:CultureMedium` → mediadive, `schema:inChIKey`
→ massbank) are mapped; the genuinely shared bacdive↔mediadive join vocabulary (`schema:Strain`,
`schema:hasBacDiveID`, `schema:partOfMedium`) is deliberately left unmapped because it belongs to
both. The sets are derived from the MIE corpus and a test re-derives them, so they fail loudly when
a database's vocabulary moves.

### Fixed

- **`/stats` per-database table: `calls` no longer conflates reading an MIE with querying an
  endpoint.** The single `calls` column made two opposite rows unreadable. massbank showed
  229 calls / 176 SPARQL and looked like it had a REST API it does not have — the gap was 53
  `get_MIE_file` calls. rhea showed 228 calls / 1 SPARQL and looked unused — 223 of those were
  MIE reads. `calls` is now split into **query / graphs / search / MIE / other**, which sum
  exactly to it. Classification is by *tool identity*, not transport: the ChEMBL search wrappers
  are SPARQL-backed, so counting them as queries recreated the same confusion in mirror image
  (1,215 of chembl's 7,410 endpoint hits in 2026-07 were wrapper calls, not queries anyone wrote —
  and 4,963 of its 12,373 `calls` that month were MIE reads).
- **NCBI E-utilities traffic no longer contaminates the RDF per-database rows.** `db=`/`database=`
  on `ncbi_*` names an E-utilities database, and pubmed, clinvar, medgen and taxonomy are *also*
  RDF Portal keys — so the two namespaces silently merged. In 2026-08 the pubmed row read 3,589
  calls when its real RDF usage was 48, and clinvar 1,513 against a real 48. `database_of()` had
  documented this exclusion since it was written but never implemented it.
- **Three database-specific wrapper tools were missing from the per-database attribution map** and
  their calls vanished from the table entirely: `search_chembl_id_lookup`, `get_pubchem_compound_id`,
  `get_compound_attributes_from_pubchem` (52 calls in 2026-08). A new test scans the `@mcp.tool`
  registrations in `api_tools.py`/`chembl.py` and fails if a wrapper is added without a mapping.

Aggregation only; the log format and the tool surface are unchanged (`sparql` is still the
endpoint-hit count the MIE-candidate feed scores against).

## [2.7.5] - 2026-08-17

<!-- whatsnew: 2026-07-26 | Second paper out: <em>Measure before you rewrite</em> (<a href="https://doi.org/10.37044/osf.io/6v5ra_v1" target="_blank" rel="noopener">BioHackrXiv</a>) — the ablation study behind MIE v3, the schema-documentation format this server serves. -->

Citation-only release. No tool, parameter, or return shape changed — but the landing page is served
from the wheel (`server.py` mounts `docs/togomcp-intro.html` at `/`), so the second paper does not
reach <https://togomcp.rdfportal.org/> without a build and deploy. That is the whole reason this
carries a version bump rather than riding as a docs-only merge.

The whatsnew marker is dated 2026-07-26, the BioHackrXiv publication date, so it sorts *below* the
five entries the generator renders and does not appear in "What's New". That is deliberate: the
citation belongs in the Publications section, not the news feed. Redate it to surface it.

### Documentation

- **README + intro page: added the MIE v3 report** (Kinjo & Yamamoto 2026, BioHackrXiv,
  [doi:10.37044/osf.io/6v5ra_v1](https://doi.org/10.37044/osf.io/6v5ra_v1)) alongside the
  *Database* system paper. It is the published measurement behind the format `get_MIE_file`
  currently serves: single-section and group-level MIE ablations are null, whole-MIE removal
  costs 0.9/20, and the query-construction group alone recovers 99% of that — which is why v3
  reorganized around the verified executable example. Both surfaces now read "Publications"
  (plural); the intro page's spec (`make_intro.md`) was updated to match.

## [2.7.4] - 2026-08-15

Closes the last gap in the 2.7.1–2.7.3 arc: the Usage Guide is served on **every** session and nothing
ever checked what it asserts. No tool, parameter, or return shape changed.

The literal task — "test the SPARQL queries in the Usage Guide" — turned out to be nearly empty. The
guide contains exactly **two** fenced `sparql` blocks and neither is a runnable query; both are
fragments (a triple pattern, a `FILTER`). The guide's testable surface is not queries but **empirical
claims**: *"without `^^xsd:string` the join silently returns 0"*, *"pinning only `.../uniprot` returns
empty for a taxon-name leg"*, *"two-argument `REGEX()` returns 0 for alternation"*. Each is a statement
about live endpoint behaviour, each is what the surrounding advice rests on, and each rots silently
when an endpoint is reloaded. (The one hand-written table, ENDPOINTS, was already drift-guarded by
`test_server.py` — no second copy added.)

### Added

- **`scripts/check_guide_claims.py` — 6 claims, all passing.** Each is encoded as a *pair* of queries
  plus the expected relationship, almost always "the documented-broken form returns 0 **and** the
  documented-good form does not". That is stronger than either half: it fails loudly both when a trap
  disappears (endpoint patched → the guide now scares readers off a working pattern) and when a
  workaround stops working (→ the guide's fix is wrong). Covers guide items 1, 7, 9 and 10. A script
  rather than a pytest test, for the same reason `check_mie_examples.py` is: these endpoints returned
  502s, 503s and 90 s timeouts repeatedly across a single afternoon, so a live test in the suite would
  go red for reasons unrelated to any change.
- **`tests/test_guide_claims_in_sync.py`** — offline, 9 cases. Every claim carries an `anchor`: the
  load-bearing phrase that must still appear in the served guide. This closes the drift in *both*
  directions, both otherwise silent — guide rewritten and the checker keeps happily verifying a
  sentence nobody ships (still reporting "6 ok"), or a claim quietly dropped from the checker while the
  guide keeps asserting it. It caught a defect on its first run: an anchor written from memory that
  spanned a hard-wrapped line. Anchors must now stay within one source line, and that is noted where
  they are defined.

### Fixed

- **Guide item 7 cited two examples that no longer show what it said they showed.** It claimed
  `GO_0005183` and `CHEBI:29108` carry labels "twice — plain and `xsd:string`". Live, both carry
  **only** `xsd:string`: `GO_0005183` in 2 graphs (efo, go) and `CHEBI_29108` in 5 (Rhea, efo, uberon,
  pro, pro-reasoned), same value and same datatype every time. That is cross-graph *duplication* —
  item 1's co-tenancy trap — not a datatype split, so the two IRIs were illustrating the wrong lesson.
  The rule itself is sound and stays: the item is re-anchored on a case that is live and checked,
  `ontology/fma`'s `rdfs:label` at **104,919 `@en` + 17 `xsd:string`** in one graph on one predicate,
  and widened past plain-vs-typed to the forms the corpus actually contains (`@en`, `^^xsd:anyURI`,
  `^^rr:Literal`).

## [2.7.3] - 2026-08-14

**2.7.2's rule was too narrow, and one of the two fixes it offered was bad advice.** Asking "is any MIE
inconsistent with the new rule?" turned up no inconsistency in the corpus — but checking the *mechanism*
behind the bug, rather than only grepping for it, showed the rule itself was wrong. No tool, parameter,
or return shape changed.

Alternation is not the only construct the two-argument `REGEX()` mishandles. Brace quantifiers fail
identically, and on the same 10 of 10 endpoints:

```sparql
VALUES ?s { "ab" "aab" "aaab" }  FILTER(REGEX(?s, "a{1,2}b"))   -- returns 0. The answer is 3.
```

Verified across `{n}`, `{n,}` and `{n,m}`, and for alternation across `A|B`, `A|B|C`, one-sided `A|` and
`A|A`. Both are consistent with Virtuoso taking a "looks literal" fast path that mis-parses certain
metacharacters — which means the two known-broken constructs are what has been *tested*, not a proof
that nothing else is affected.

### Changed

- **The rule is now "always pass a third argument", full stop** (guide SILENT-FAILURE TRAPS #10,
  `04_reference.md`, and the mie-generator skill). 2.7.2 offered parenthesising and the flags argument as
  equal alternatives. Parenthesising does fix both known cases — but it requires the author to know
  *which* metacharacter is affected, which is precisely the knowledge the trap denies them, and it does
  nothing for a construct nobody has tested yet. The flags argument is unconditional and costs three
  characters. The unaffected list (plain substrings, `[Ff]entanyl`, `? + *`, anchors, `.`, escapes,
  `(?:…)`) is kept, because that asymmetry is *why* the bug survives review — a single-term filter works
  until someone widens it to a family or adds a count.
- **massbank + hco: `REGEX` calls updated** to the three-argument form. hco's `bands_on_arm` (`"^13q"`)
  and `position_to_band` (`"^13[pq]"`) were **not** broken — anchors and character classes are unaffected,
  and both re-run to their stored figures exactly (32 rows; 13q14.2 / gpos50 / 46700001 / 50300000, dates
  re-stamped). They are changed because they were one edit away from `"^13p|^13q"`, which is the latent
  form this rule exists to prevent.

### Added

- **`tests/test_regex_two_arg_guard.py` — the rule is now enforced, not advised.** It bans the
  two-argument form outright in any executable `sparql` field across the corpus (37 parametrised cases),
  and asserts the guide still documents the fix and both broken constructs. Two reasons it is a static
  test rather than a live one: `check_mie_examples.py` flags zero-ROW results, so it catches a broken
  `REGEX` only when that filter zeroes the *whole* query — inside an `OPTIONAL` or one `UNION` branch it
  returns rows, just silently fewer, and nothing notices. And a live test would pass the day an endpoint
  is patched, which is exactly when the corpus should still be written defensively. It found hco
  immediately; the ad-hoc grep that preceded it did not, because that grep only looked for patterns
  containing `|`.

## [2.7.2] - 2026-08-14

Promotes 2.7.1's `regex_alternation` finding from one MIE to the Usage Guide, after establishing that it
is not a MassBank fact — or even an RDF Portal fact. No tool, parameter, or return shape changed.

2.7.1 hedged: "Virtuoso engine behaviour … it plausibly affects every database on the endpoint." That
hedge is now a measurement. The bug reproduces with a query that touches **no data at all** —

```sparql
SELECT (COUNT(*) AS ?n) WHERE {
  VALUES ?s { "Fentanyl" "Sufentanil" "Aspirin" }
  FILTER(REGEX(?s, "Fentanyl|Sufentanil"))     # returns 0. The answer is 2.
}
```

— which makes it testable on every endpoint regardless of what each one hosts. All **10 of 10** in the
registry return 0: `primary`, `sib`, `ebi`, `pubchem`, `pdb`, `ncbi`, `ddbj`, `nims`, `glycosmos`,
`togovar`. Grouped `(A)|(B)` and three-argument `REGEX(…, "")` return 2 everywhere.

### Added

- **Usage Guide: `REGEX()` alternation is now SILENT-FAILURE TRAPS #10** (`03_workflows.md`). That section
  is where the endpoint-wide zero-row traps already live — the `^^xsd:string` join that returns 0, the
  plain-vs-typed literal split — and SPARQL DISCIPLINE already points at it before writing. The entry
  leads with both copyable fixes rather than the warning, on the ablation result that query content
  carries the effect and guardrail prose alone does not. It also names the reason the bug survives review:
  single terms, character classes and `.*`-anchored patterns all work, so it only appears when someone
  widens a *working* single-term filter into a family — and the empty result reads as "the database
  doesn't have those."
- **Usage Guide: a troubleshooting row** (`04_reference.md`) pointing at #10, for the case where the
  agent already has an empty result and is working backwards. Pointer only, no restatement.
- **mie-generator skill: the same rule under "Virtuoso-specific pitfalls"** (`references/query-strategy.md`),
  which until now covered only `bif:contains`. Different audience and different purpose: it stops all 37
  future MIE revisions from shipping a bare-alternation example or re-deriving the bug per file, and says
  explicitly that the rule belongs in the guide rather than in each MIE.

### Changed

- **massbank: the `regex_alternation` gotcha is trimmed to its local evidence plus a pointer.** With the
  universal rule in the guide, the file keeps what is genuinely MassBank's — the 44 matching compound
  nodes, the session that read 0 as "no fentanyls", and the fact that compound-name search is a common
  entry point here — and drops the restated general rule. The load-bearing part was always
  `find_compound_by_name` demonstrating the safe form, which is unchanged.

## [2.7.1] - 2026-08-14

No tool, parameter, or return shape changed — this is one MIE file. It is the second release driven by
reading the production tool-call log for *silent* failures rather than errors (2.5.2 did it for mogplus),
and the first where the log said the file was **covering the wrong questions** rather than getting a fact
wrong. Deliberately no `whatsnew` marker: nothing here is visible to a user who is not writing MassBank
SPARQL, and the intro page's five-item list is better spent elsewhere.

The evidence: 202 MassBank calls over 2026-07-29 → 08-14, 137 of them `run_sparql`. Two query classes
dominated and both failed badly — peak/diagnostic-ion search (52 queries, **29% errored**: 90 s timeouts
and gateway 502s) and batch InChIKey screening (48 queries, **63% returned empty**). Neither had an
example. Meanwhile every predicate the file spent an example or a `schema_delta` line on —
`has_peak_annotations`, `ch_exact_mass`, `molecularFormula`, `smiles`, `retention_time`, `pk_splash`,
literature refs — was touched **zero** times in 137 real queries. All nine pre-existing examples still
reproduced their stored figures exactly, so this was not drift; the file was accurate and aimed wrong.

### Added

- **massbank: a fragment-search route, where the file had only a prohibition.** 51 of 60 logged
  `mb:has_peak` queries were unanchored, because "which spectra contain these product ions?" inherently
  is; the file's only guidance was `peak_list`'s *"ALWAYS anchor on a specific spectrum IRI"*, and agents
  ignored it because nothing was offered instead. The new `peak_diagnostic_ions` example puts the rarest
  ion in a `DISTINCT` subquery and tests the rest with `FILTER EXISTS`: **1.10 s**, against 47–52 s for
  the `VALUES ?target` + `ABS()` form when it finished at all and a repeated 90 s timeout for the
  four-way `UNION`. Anchor choice is the whole trick and is now stated with numbers — the 188.1434 ±5 mDa
  window selects 159 spectra, the 105.0699 window 4,874. Three Virtuoso traps came out of reproducing the
  logged failures: `HAVING(COUNT(DISTINCT ?b) = 4)` over a `BIND`-only group raises `SQ200`,
  `IF(cond, ?ik, 1/0)` raises `SR084` because both arms are evaluated, and — the dangerous one — a
  `{ FILTER(?mz >= a && ?mz <= b) BIND(…) }` `UNION` branch whose `?mz` is bound in the *enclosing* group
  is silently not filtered, returning all 117,295 spectra for two different ion windows.
- **massbank: batch compound screening that reports its misses.** 30 of 48 logged screens returned empty
  and were then rewritten five or six times chasing a bug that was not there: MassBank holds 17,921
  structures, and of the 191 distinct InChIKeys the log queried only **31** have any spectrum. The new
  `screen_inchikey_batch` wraps the join in `OPTIONAL` so every queried key returns, misses as
  `n_spectra = 0`, and the caller can report coverage instead of a short list that reads as failure. The
  base rate is now `entity_counts.size_caveat`, so "no reference spectrum published" is a reportable
  answer rather than a suspected outage.
- **massbank: the cross-DB direction real traffic uses.** The file documented MassBank → external ID; 34
  logged queries went the other way. `xdb_ids_to_spectra` takes a ChEMBL/PubChem list to spectra in one
  query on one endpoint, and both cross-DB examples now say the call needs `database=massbank` **and**
  `endpoint_name=primary` — 7 logged calls died in schema validation having passed `endpoint_name` alone,
  a shape the old example's bare `endpoint_name: primary` field plausibly taught.
- **massbank: `find_compound_by_name`**, the one legitimate text-search route (MassBank has no name→IRI
  index), and `mb:ac_instrument` — 100% coverage, the free-text instrument model behind the 49-value
  controlled `mb:instrument_type` — documented for the first time.

### Fixed

- **massbank: bare `REGEX` alternation silently returns 0 rows, and now has a gotcha.** A logged user
  searched `"fentanyl|sufentanil|alfentanil|…"`, got nothing, and concluded MassBank has no fentanyls; it
  has 44 matching compound nodes. Verified on `rdfs:label`: the two-argument
  `REGEX(STR(?n), "Fentanyl|Sufentanil")` returns **0**, and so does `"Fentanyl|Fentanyl"` — while the
  same pattern matches 30 as `"(Fentanyl)|(Sufentanil)"`, 30 with an empty third argument `""`, and 44
  with `"i"`. `LCASE()` does not rescue it. Two fixes, both verified: always pass a flags argument, or
  parenthesise every branch. Single terms, character classes and `.*`-anchored patterns are unaffected.
  This is Virtuoso engine behaviour rather than a MassBank fact — scoped to this file for now, but it
  plausibly affects every database on the endpoint.
- **massbank: the ChEMBL bridge was documented in a form that does not exist in the data.** The cross-DB
  example recorded its result as the bare accession `CHEMBL277474`, so an agent that knows ChEMBL's own
  RDF minted `http://rdf.ebi.ac.uk/resource/chembl/molecule/CHEMBL112` and got 0 rows with no error —
  exactly what the log shows. The relation graph's subjects are `identifiers.org/chembl.compound/…`.
  All four subject IRI templates (ChEMBL, ChEBI, PubChem, HMDB) were read off live triples and are now in
  `id_join_map.same_endpoint_joins`, with the wrong-form trap called out by name. The inverse predicate
  `tid:TIO_000021` (InChIKey as *subject*) also exists and is the more natural direction from MassBank;
  the file previously documented only `TIO_000020`.
- **massbank: the skeleton-matching advice was 75× slower than necessary.** `spectra_by_inchikey` told
  callers to use `STRSTARTS` on the 14-character InChIKey skeleton. On an identical 178-skeleton batch,
  both returning the same answer: `STRSTARTS`+`CONCAT` **80.7 s**, `BIND(SUBSTR(STR(?ik), 33, 14))` +
  `VALUES` **1.07 s**. The new `screen_inchikey_skeleton` example uses the fast form, and scopes the
  warning to the correlated multi-skeleton case — a single skeleton with a constant literal prefix has no
  `CONCAT` and is fine. Also measured: skeleton matching lifts 31 exact hits to 32 skeletons / 47 keys, so
  it recovers stereo variants, not an order of magnitude.
- **massbank: drifted and missing coverage figures.** `precursor_mz_value` is 80.0% (was "~81%"),
  `precursor_type_value` 78.4% (was "~79%"); the remaining AnalyticalMethods predicates now carry
  measured coverage. `mb:collision_energy` was described as free text but without the vocabulary — it has
  **769 distinct strings** across 95,772 spectra, in which `"10"` (3,594 spectra) and `"10 eV"` (2,276)
  are the same physical setting, so the exact-match attempts seen 17 times in the log silently miss most
  of their target. Entity counts, xref coverage (CAS 69.6% / PubChem 55.3% / ChemSpider 38.4%) and the
  2g co-tenancy probe were all re-run and reproduce; `graphs.co_hosted` now records the probe as clean on
  all three legs (type, entity, hub) rather than asserting it.

## [2.7.0] - 2026-08-12

The other half of 2.6.0, plus the failure mode that made the original bug hard to read. Deliberately no
`whatsnew` marker: 2.6.0's entry already tells a user that ChEMBL target lookups now find targets by
their own name, and they do not know or care which of the two tools they went through — a second
near-identical line would push a genuinely distinct item off the five-item list for no benefit.

### Fixed

- **`search_chembl_id_lookup` carried the same target-name bug, and now does not.** Its TARGET branch
  searched only the protein component's `skos:altLabel` while returning the target's own `rdfs:label` as
  `name`, so `"Aldehyde dehydrogenase"` returned 0 rows there even after 2.6.0 had made
  `search_chembl_target` return CHEMBL3542434 for it — two tools disagreeing about the same question.
  The branch is now an inner UNION over both name locations, with `cco:hasTargetComponent` confined to
  the synonym leg, so component-less targets are reachable too: `entity_type="TARGET"` on `"CCRF-CEM"`
  went from 0 rows to CHEMBL382. `cco:targetType` was added to that branch as a guard — without it the
  new leg would match any labelled entity and stamp it `entity_type="TARGET"`. Worth knowing when
  reading results: a cell line exists **twice** under different IDs, as a `cco:CellLine` entity
  (CHEMBL3307641) and as a CELL-LINE *target* (CHEMBL382); finding one is not finding the other.
- **`search_chembl_id_lookup` empty results now carry a `hint`**, on the same reasoning as 2.6.0's: a
  0-result is not an error and was indistinguishable from an outage. This tool stays exact on purpose —
  a predictable cross-entity front door is worth more than a clever one — so instead of a substring
  fallback the hint names the tools that do fall back (`search_chembl_target`,
  `search_chembl_molecule(mode='extract')`), and flags a narrowing `entity_type` when one was passed.
- **A gateway 5xx no longer tells the agent its query is too heavy.** 502/503/504 come from a reverse
  proxy, not from Virtuoso, so the SPARQL engine may never have seen the query — advising "add LIMIT" is
  then actively wrong. Observed 2026-08-12 on the ebi endpoint, where `ASK {}` and a one-IRI lookup
  502'd identically in ~0.1s seconds after the same queries had succeeded. The status code alone cannot
  say whether the backend is down or just dropped one request, so the liveness probe added in 2.5.3 is
  now used to ask: probe fails → the endpoint-down message and the circuit breaker, exactly as for a
  timeout; probe passes → a message saying the endpoint is up, this failure is specific to this request,
  and the right first move is to **retry once unchanged** rather than rewrite. A plain 500 is Virtuoso's
  own and is untouched — it keeps the query-weight advice and spends no probe. Logged as
  `sparql_status: "http_gateway"` (classified `server_error`, so it stays out of the MIE-trap counts).

Also documented, not changed: on a default cross-kind `search_chembl_id_lookup`, `has_more=true` can
mean an entire `entity_type` is missing from the page — the kinds are UNIONed and the limit applies to
the whole, so "Liver" at `limit=5` returns 5 TARGET rows and no TISSUE row although both exist. The
docstring now says so explicitly, since "no tissue named Liver" is exactly the kind of false conclusion
this release is about.

## [2.6.0] - 2026-08-12

<!-- whatsnew: 2026-08-12 | Target lookups in ChEMBL now find a target by its <strong>own name</strong> (<em>"aldehyde dehydrogenase"</em> used to return nothing at all), reach the 4,894 targets that have no protein component — cell lines such as <em>CCRF-CEM</em>, plus tissues and organisms — and fall back to a substring match when a single word like <em>"dehydrogenase"</em> finds no exact hit. -->

MINOR rather than PATCH: nothing was removed or renamed and no existing key changed meaning, but two
response keys are new (`match_mode`, `hint`) and the tool answers queries it used to answer with an
empty array — a widening of what the tool accepts, which is where the agent-pragmatic policy files
additive change.

### Fixed

- **`search_chembl_target` can now find a target by the name it returns.** It could not: a target's name
  lives on two different RDF nodes — the protein component's `skos:altLabel` (gene symbols, UniProt
  recommended names) and the target's own `rdfs:label` — and only the first was searched, while the
  second is what came back as `name`. So `search_chembl_target("aldehyde dehydrogenase")` returned an
  empty array although CHEMBL3542434 is named exactly "Aldehyde dehydrogenase"; that target carries no
  `skos:altLabel` at all, so component synonyms could never reach it, while `"ALDH2"` found it fine.
  The match block is now a UNION over both, still exact and case-insensitive.
- **4,894 ChEMBL targets were unreachable by any query at all.** The old WHERE clause required
  `cco:hasTargetComponent` outside any UNION, and 2,383 ORGANISM, 1,997 CELL-LINE, 294 TISSUE,
  62 NUCLEIC-ACID and others simply have no protein component — even though the `target_type` parameter
  advertises CELL-LINE/TISSUE/ORGANISM as valid filter values, so those filters could never match
  anything. The target-name leg of the UNION requires no component, so `search_chembl_target("CCRF-CEM")`
  now resolves CHEMBL382 (CELL-LINE) instead of returning nothing.
- **A single word now finds something.** When the exact pass finds nothing, one substring pass over
  target names runs as a fallback, labelled `match_mode: "substring"` in the response so a caller knows
  the results are looser and unranked. Exact-first is still the default and still the reason this module
  resolves names over SPARQL rather than the EBI REST index (token-OR ranking buries the intended entity
  — EGFR lands around rank 6 among orthologs and ligands); a pass that runs only on zero results and
  ranks nothing reintroduces none of that. Breadth is bounded in practice: "dehydrogenase", about as
  broad as a caller would plausibly type, matches 250 target labels, not thousands.
- **An empty result now says it is not an outage.** A 0-result is not an error, so a caller could not
  distinguish "no such target" from "the endpoint is down" — and on 2026-08-12 an empty target search was
  in fact read as a connectivity failure, because the ebi endpoint really was down that day for unrelated
  reasons. Empty responses now carry a `hint` that states plainly the query ran and returned nothing,
  names any `organism`/`target_type` filter that may have removed a real match, and suggests the input
  forms that resolve deterministically. `match_mode` is `"none"` when both passes came up empty.

Additive only: `match_mode` and `hint` are new keys; no existing key changed meaning, and every input
that worked before returns at least what it returned before.

Checked and NOT changed: `search_chembl_molecule` shares the same synonym helper but is structurally
immune — every *named* small molecule carries its own `rdfs:label` among its `skos:altLabel` values
(verified: zero exceptions), so searching synonyms alone already reaches all of them. The other
`search_*` wrappers (UniProt, PDB, Reactome, Rhea, MeSH) do not share this code path at all; they are
REST wrappers over `_rest_get` and never touch SPARQL.

## [2.5.3] - 2026-08-12

An availability release, written during a live RDF Portal outage and verified against it. Nothing about
the tool surface changed; what changed is what happens when the endpoint on the other side stops
answering — previously a 90-second silence and a message naming the wrong cause, now a ~13-second
error naming the right one.

### Fixed

- **A SPARQL endpoint that is DOWN now fails in ~13s with a message that says so, instead of hanging
  the full 90s and blaming the query.** Observed during a total RDF Portal outage on 2026-08-12: TCP
  connect and the TLS handshake to `rdfportal.org/sib/sparql` both completed in 25ms, and then not one
  byte ever arrived. Nothing at the connect layer distinguishes that from a slow query, so
  `httpx.ReadTimeout` fired at 90s and the caller was handed the two-cause message — "your query is too
  heavy" or "the cache was cold" — when the truth was a third cause the message did not offer. Worse,
  the caller usually never read it: an MCP connector's own tool timeout expires well before 90s, so the
  user saw *no response at all*, and follow-up calls on that connector appeared dead too (the server
  itself stayed responsive throughout — verified in production, `get_MIE_file` returned in 0.24s
  immediately after a 90.97s SPARQL timeout on the same session, and again after a client-side abort).
  A read-level liveness probe now settles it: if a query is still running after 8s, `ASK {}` goes out on
  a **separate** httpx client with a 5s budget. No answer means the endpoint is dead, the query is
  cancelled, and the error explains that nothing about the query needs changing, names the affected
  endpoint, and points at the databases and REST tools that still work. Measured on the live outage:
  90.97s → 13.10s. The probe costs nothing on the fast path — a query that finishes inside 8s never
  triggers one — and when it *passes*, the existing two-cause message now says so explicitly, which
  keeps the cold-cache case (53.9–62.1s measured) on its full 90s budget.
- **One dead endpoint can no longer starve the healthy ones.** `_sparql_client` is a single
  `httpx.AsyncClient`, and httpx's default `Limits(max_connections=100)` is *global*, not per-host:
  with 110 queries parked on a dead endpoint, all 100 slots filled and a query to a different, healthy
  endpoint could not get a connection at all (measured). A 60s circuit breaker now refuses queries to an
  endpoint already found unresponsive — instantly, without opening a connection — and the pool-acquire
  wait is split out at 5s so exhaustion reports itself as this server's saturation rather than as a slow
  query. Connect timeouts (15s) are likewise reported as an unreachable host, not as a generic timeout.
- **An upstream outage no longer pollutes the MIE-trap statistics.** Every query issued during one used
  to log `sparql_status: "timeout"`, which `stats.py` counts in `TRAP_CLASSES` — so hours of failures no
  MIE edit could ever fix read as evidence that some MIE was wrong. Endpoint-level failures now log
  `endpoint_unresponsive` (classified `endpoint_down`) or `pool_exhausted` (its own class), and the
  probe verdict is recorded as `liveness_probe: passed|failed`.

Tool names, parameters and return shapes are unchanged; only failure timing and error text differ.

## [2.5.2] - 2026-08-08

No tool, parameter, or return shape changed — this is entirely MIE content plus one test. What makes
it worth a release is *how* the three MIE revisions were found, because two of the mechanisms are new
and neither is visible from inside a single file.

### Fixed

- **glycosmos, jpostdb: the FALDO glycosylation/phosphorylation-site route is now a worked example in
  both files.** Both described the chain in `schema_delta` prose only, and prose is what an agent has
  to re-derive under time pressure. Two separate live sessions did exactly that and got it wrong in two
  different ways. In glycosmos the reconstructed `PREFIX faldo:` lost its trailing `#`, which resolves
  `faldo:location` into a namespace that exists nowhere: the query parses, executes and returns **zero
  rows with no error** (116 rows with the `#`, 0 without). FALDO is shared vocabulary — `uniprot`,
  `ensembl`, `ddbj`, `hco` and `mogplus` all require the identical form, so this is not a per-database
  convention. In jpostdb the trap is arithmetic rather than syntax: there are **two** FALDO coordinate
  frames — a PeptideEvidence `faldo:begin` is protein-absolute, a Modification `faldo:position` is
  relative to its parent Peptide — and the two `ExactPosition` nodes are structurally identical,
  distinguishable *only* by what `faldo:reference` points at. Reading the modification position as
  absolute yields plausible small residue numbers that are simply wrong past the first peptide.
- **glycosmos: two examples had started returning zero rows, and three documented facts were false.**
  The `geneid` join node moved out of the `glycoprotein` graph into the `Rhea` graph, and `GO:0006486`
  was obsoleted upstream and vanished with no trace (re-anchored on `GO:0006487`). The `schema_delta`
  FALDO line was wrong on site IRI pattern, location IRI pattern, and both site figures. Saccharide
  inflation fell ×4.16 → ×1.52 because two `tmp/*` staging twins were dropped upstream, so the
  multiplier is now documented as reload-dependent rather than as a constant. The go.owl divergence
  recorded in 2026-07 has been **repaired** upstream and now agrees exactly with the native `go`
  database — kept as a dated observation, not deleted, because a snapshot that drifted once can drift
  again.
- **jpostdb: the `rdfs:label` trap covered only half the failure.** The file warned about empty-string
  labels, which a `FILTER` fixes. It did not warn that for the Unimod-typed population the predicate is
  **absent entirely**, which no `FILTER` can reach — a required (non-`OPTIONAL`) `rdfs:label` pattern
  silently zeroes the whole query. Measured across 12,518,574 modifications: 5,624,538 (44.9%) carry no
  label predicate, 5,206,460 (41.6%) carry `""`, 1,687,576 (13.5%) carry a real name. No Unimod-typed
  modification carries a label at all.
- **jpostdb: the "single-tenant, ZERO overlap" claim was true only for jPOST's own IRIs.** Re-probing
  found the endpoint now also carries ~40 `rdf.glycosmos.org/*` graphs, and the **hub** IRIs jPOST
  points at are re-declared: reading `rdfs:label` off a jPOST-referenced UniProt IRI returns ×2 rows
  (212 for 106 protein entries). Graph-pinning protects a database's own entities but not the join
  targets it follows outward — the pin has to go on every leg.

### Added

- **mogplus: `vep:symbol` and `vep:impact` are documented for the first time**, with two examples. This
  one came from the production tool-call log rather than a debugging session, and it is the first time
  that log has been read for *silent* failures instead of errors. Of 2,789 logged mogplus queries, 777
  (27.9%) returned zero rows — and every one entered through those two predicates, which the file did
  not mention once. The empties were deterministic per gene symbol (189 always empty, 720 always
  non-empty, zero overlap) and split into two causes a bare severity filter renders indistinguishable:
  the symbol is **absent** from VEP (532 queries, 117 symbols — mostly MGI QTL/locus names like `Aod4`
  and `Idd3` that have no transcript, so VEP never annotates them), or the symbol is **present with no
  HIGH/MODERATE variant** (245 queries, 72 symbols — a correct answer, not a failure; `Ebf1` carries
  50,916 annotations, all MODIFIER/LOW). The new `gene_symbol_impact` example returns the impact
  *distribution* so all three states are told apart in one query. Worse than the empties: the same
  template never pinned the release, so its ~2,000 **non-empty** results silently merged the disjoint
  v3/v2.1 cohorts (548 rows/21 variants unpinned vs 61/9 for v3), and never used `DISTINCT` against
  per-transcript fan-out (61 raw vs 26 distinct). Those results were not empty, they were wrong.
- **Drift guard for the Usage Guide's stale-tool-list row** (`tests/test_usage_guide_canaries.py`).
  That row names tools in two opposite roles and each can silently go wrong. Its **canaries**
  (`togovar_search_variant`, `search_chembl_id_lookup`) must exist — rename or remove one and it
  disappears from *every* client's tool list, so the row fires for everyone and tells healthy users to
  re-register, inside the document that is supposed to be authoritative. Its **phantom** examples
  (`find_databases`, `ncbi_ncbi_esearch`) must not exist — re-introduce one, say as a redirect stub,
  and the row cites a working call as evidence of breakage. Neither fails at build time today; the
  damage lands in someone else's chat session. Deliberately *not* asserted: that the canaries are the
  newest tools. A stale canary only under-detects (it catches caches older than itself and never
  misfires), so sensitivity stays a release-checklist judgement while correctness is enforced here.

## [2.5.1] - 2026-08-01

<!-- whatsnew: 2026-08-01 | <strong>ChatGPT users: refresh your connector.</strong> ChatGPT records TogoMCP's tool list when the connector is added and never refetches it, so tools added since then are invisible to it — re-run <em>Scan Tools</em>, or remove and re-add the connector. New databases are unaffected; those arrive through the live usage guide. -->

Documentation only — no tool, parameter, or return shape changed. What prompted it was reading the
production tool-call log: 28 calls in five days to tools that do not exist, **all** of them from
ChatGPT connectors (`openai-mcp`), and none from any other client family.

Both names were real once. `ncbi_ncbi_esearch` / `_esummary` / `_efetch` were valid until 2026-04-28,
when the redundant `ncbi_` prefix was dropped from the raw function names (mounted under `ncbi`, they
genuinely were `ncbi_ncbi_*`); `find_databases` was valid until the discovery trio was retired on
2026-07-24. The two caller populations share no IP, so these are two separate cache vintages — one of
them still in daily use three months after the rename. ChatGPT records the tool list at *Scan Tools*
time and does not refetch it.

The consequence worth acting on is the inverse of the errors: a client whose list is frozen also
cannot see tools added *after* it was cached, and there is no runtime channel that can fix that. New
**databases** are immune — the catalog is delivered by `TogoMCP_Usage_Guide` at query time, and
`database` is a free-form string validated server-side, so a stale schema neither hides nor blocks a
new database. New **tools** are not immune. Prefer a new database or a parameter on an existing tool
over a new tool where reach matters.

This also puts evidence behind the MAJOR-on-rename rule in [CLAUDE.md](CLAUDE.md): an agent cannot
recover from a rename because its *client* never refetches. Budget months of tail traffic on any name
that is removed or changed.

### Added

- **Usage Guide troubleshooting row for a stale client tool list.** Fires in both directions — a tool
  the guide names is missing from the model's tool list (canaries: `togovar_search_variant`,
  `search_chembl_id_lookup`), or a call returns "unknown tool". It instructs the model to tell the
  user to re-add the connector rather than retry the name or improvise a substitute, and states that
  databases are unaffected. The model is the only party that can see the discrepancy; the user is the
  only one who can fix it.
- **Connector-refresh note in the ChatGPT setup section of the intro page**, with the symptoms and the
  fix.
- **`TogoMCP_Usage_Guide` listed under Database &amp; Information on the intro page.** It had been
  missing since the tool shipped, despite being the third-most-called tool on the server.

## [2.5.0] - 2026-07-31

Two fixes found by using the KEGG tools rather than reading them: a seed form the
docstring itself advertised did not work, and a clean shutdown looked like a crash in
the client's log. MINOR rather than PATCH because the first adds two return fields.

### Fixed

- **A paralog-family member could not be used as a seed under its own name.**
  `kegg_pathway_neighborhood(pathway="hsa04151", seeds="AKT1")` returned `unresolved`, while
  `seeds="hsa:207"` — the same gene — resolved instantly and returned 33 downstream nodes. Box 17 of
  that map holds hsa:10000, hsa:207 and hsa:208 (AKT3/AKT1/AKT2), but KGML's `graphics/@name` carries
  only the DRAWN label, "AKT3" and *its* aliases, and seed resolution looked no further. So the
  paralog-family trap this tool advertises as solved was still open on the way IN, and
  `unresolved_note` compounded it by suggesting the gene might not be drawn on the map — it is drawn,
  under a sibling's name. Seeds and path endpoints that KGML cannot match are now looked up against
  KEGG's gene symbols and intersected with THAT MAP's members: one extra request per unmatched
  symbol, cached, and only on the path that would otherwise have returned nothing. `/find` is a
  substring search, so only rows carrying the symbol verbatim in their symbol list count — "AKT1"
  must not resolve through AKT1S1. When the fallback fires, `seed_resolution` /
  `endpoint_resolution` says which member matched and what the box is actually labelled, because
  every row of the answer then reads "AKT3" for a question asked about AKT1. `unresolved_note` now
  states that all three routes were tried and suggests retrying with a KEGG gene id.

- **A clean shutdown printed a 38-line traceback into the client's log.** The atexit hooks in
  `kegg.py` and `togoid.py` fell back to `asyncio.run(_client.aclose())` when no loop was running —
  which at interpreter shutdown is always — so a fresh loop reached into the already-closed loop that
  owned the sockets and raised `RuntimeError: Event loop is closed`. Harmless (exit code 0, stdout
  untouched, emitted after all work) but misleading: it is the first thing anyone debugging KEGG or
  TogoID would suspect. The hook now leaves the sockets to the OS, which reclaims them anyway. Fires
  only in a session that made at least one request through those clients.

## [2.4.1] - 2026-07-31

Four review rounds against the live KEGG API, all on `kegg_pathway_graph`'s response
reduction. Every fix below is a case where the tool returned something that looked like a
valid answer and was not: a graph whose edges pointed at absent nodes, a whole-metabolism map
with its `metabolic_gaps` silently gone, and a raised-cap call that returned less than the
defaults. Only the stdio + `TOGOMCP_ENABLE_KEGG=1` audience is affected; nothing here changes
the hosted tool surface.

### Fixed

- **Raising every `kegg_pathway_graph` cap returned a SMALLER graph than the defaults.** On hsa01100,
  `max_gaps=5000` let 1,555 metabolic gaps take 74% of the payload, so `nodes` fell to the 50-node
  floor — against the 191 nodes / 560 edges the same map returns at the defaults. No contract was
  broken (`max_*` are ceilings, not floors) but the tool did the opposite of what asking for more
  means, and `truncated.hint`'s advice to "raise max_nodes/max_edges/max_gaps" was actively wrong:
  the only move that bought graph was *lowering* `max_gaps`.
  The caps are ceilings on ONE shared response budget, and the supporting sections were reserving
  from it first. `nodes`+`edges` now take half the budget (`_GRAPH_BUDGET_SHARE`) before
  `metabolic_gaps`/`map_links` may spend any of it; the supporting sections are then count-capped as
  before and fitted into what remains, biggest-first. Same case now returns 138 nodes / 346 edges
  with 876 gaps. Default arguments are byte-for-byte unaffected (gaps are ~10% of the payload there,
  well inside the remainder), and a section cut for the reserve reports `capped_by: "size_budget"`
  rather than `"count"`, so the report never suggests raising a cap that is already maxed out. When
  the supporting sections hold enough budget to matter, `hint` now says to lower `max_gaps` and gives
  the byte split instead of the generic advice.
- **`kegg_pathway_graph` could return edges whose endpoints were not in `nodes`.** Under a raised
  `max_nodes` on a whole-metabolism map, 18 of 50 returned edges (and in a synthetic reproduction all
  50) referenced node ids that had been trimmed away, so the caller could not resolve a single
  endpoint — while 878 of 891 returned nodes appeared edgeless on a densely connected map. Both are
  wrong ANSWERS rather than small ones, and neither looks like an error: "this map is nearly
  disconnected" is a plausible reading of the second.
  The cause was reducing `nodes` and `edges` as two independent flat lists. The unit of reduction is
  now the NODE SET — a binary search finds the largest degree-ordered prefix whose INDUCED subgraph
  fits the budget, so every returned edge has both endpoints in `nodes` by construction, on every
  path (no cap, count cap, size cap). Verified across all six validation maps plus both capped cases.
- **`metabolic_gaps` and `map_links` vanished from every organism global map at default arguments.**
  The byte budget was computed against each section's UNREDUCED size, so `edges` at its full 8,124-row
  cost (~370 KB) made the budget look exhausted and the supporting sections were zeroed — even though
  the actual response was 222 KB against a 250 KB cap, and the 100 gaps cost 11.5 KB. The gaps are
  this tool's headline output, and they were invisible precisely where they mean most. The budget is
  now computed on what is actually being returned, with the (already count-capped, ~22 KB) supporting
  sections reserved BEFORE the graph is fitted into what remains.
- **`capped_by` mislabelled an induced edge count as a size-budget trim.** Edges follow the node set,
  so when the node prefix is bound by `max_nodes` the edges are too; reporting that as `size_budget`
  told the caller to narrow the question when raising `max_nodes` is what actually helps. Edges now
  inherit the node limit's reason unless their own count cap bound them first, and carry an explicit
  `note` that they are the induced subgraph.
- **`truncated.section_bytes_if_complete`** replaces the previous backstop-only diagnostic and is now
  emitted whenever the graph is reduced, reporting what each of the four sections would have cost
  unreduced. That is what answers "why are there so few edges?" — the section that drove the
  reduction is otherwise invisible, since a section that merely occupied the budget has
  `returned == total` and nothing flags it.

- **Raised count caps could starve `kegg_pathway_graph` of its edges.** With
  `max_nodes=5000, max_edges=20000, max_gaps=5000` on a whole-metabolism map, `metabolic_gaps`
  (186 KB, 84% of the payload) consumed the size budget and `edges` came back as **0** — a pathway
  graph with no graph in it, which reads as "these molecules are unconnected" and is more dangerous
  than an error because it does not look like one.
  This was the swing back from the previous fix: a "gaps first" drop order had thrown away all 25 of
  hsa00010's gaps to save 2 KB, and reversing it to "edges first" produced this. Neither fixed order
  is right, because the question is not which section is more precious. The backstop now works in two
  TIERS — supporting detail (`map_links`, `groups`, `metabolic_gaps`) is spent before the graph
  itself (`edges`, `nodes`), which additionally keeps a floor of 50 rows — and **within a tier the
  BIGGEST section goes first**, so the section that occupies the budget is the one that gives it back
  instead of a small section being zeroed for nothing.
- **The truncation report no longer hides the section that caused the truncation.** `truncated` now
  carries `reasons` (a list, so a count-cap trim and a size-backstop firing are distinguishable
  rather than collapsed into one string), `capped_by` per section (`"count"` / `"size_budget"` /
  `null`), and `section_bytes` when the size backstop fires. Previously the section that ate the
  budget was the only one absent from the report — it had `returned == total`, so nothing flagged it,
  and "why are there so few edges?" was unanswerable from the response.

- **`kegg_pathway_graph` could exceed the 1 MB MCP transport limit, so the caller got nothing.**
  `_bounded` only *labelled* an oversized dict — it set `payload["truncated"]` and then serialized
  everything anyway — so the size cap was decorative for all four dict-returning KEGG tools. A
  whole-metabolism map (`hsa01100`: 6,382 nodes, 8,124 edges, 2,073 metabolic gaps) blew past the
  transport limit, and because the rejection happens at the transport layer the caller received not
  even the truncation note meant to help it recover. The dict branch now really shrinks, dropping
  named sections in priority order and reporting `{returned, total}` PER SECTION while `stats` keeps
  describing the whole map.
- **The same fix exposed two bad calls of my own.** The first drop-order sacrificed `metabolic_gaps`
  first — throwing away all 25 of hsa00010's gaps to save 2 KB, i.e. the tool's unique answer to
  protect the bulk. And the 90 KB cap, inherited from a row-listing tool, was far too tight for a
  graph: it was firing on ORDINARY maps and cutting hsa05200 from 311 edges to 43. Graph payloads now
  get their own 250 KB cap (still ~60k tokens, well under the 1 MB transport limit) and drop
  bulkiest-and-tunable first, unique-and-cheap last. All six validation maps now return complete,
  untruncated graphs. New `max_gaps` caps gaps at the source, with the true count always in
  `stats.metabolic_gap_count`.
- **Two false statements in the KEGG docstrings**, both found by testing rather than review:
  global/overview maps like `01100` were said to have no KGML — they do, they are just enormous; and
  the glycolysis example claimed `C00031 → C00022` works at `max_length` 12, which was measured on
  `ko00010` and written up as "glycolysis". On `hsa00010`, C00031 (D-Glucose) is an ISOLATED node and
  returns nothing at any length; the chain starts at C00267 (alpha-D-Glucose). The example is now the
  measured one, and `kegg_pathway_paths` reports `isolated_endpoints` so a degree-0 endpoint is no
  longer indistinguishable from "just far away".
- **`kegg_pathway_paths` wasted its `max_paths` budget on enzyme detours** — a catalysis edge lets a
  route bypass the enzyme box over the identical reaction sequence, which is the same chemistry drawn
  differently. Routes repeating a reaction sequence are now collapsed and counted in
  `enzyme_detours_collapsed`; genuinely different reactions between the same pair stay distinct.
- **`kegg_find` now returns `entry_id`** (prefix-stripped) alongside the verbatim `entry`, matching
  `kegg_conv`. The identifier-form policy for all four ID-returning tools is stated once, in the
  module docstring, instead of being scattered and mutually inconsistent.

## [2.4.0] - 2026-07-31

### Added

- **KEGG, as an OPT-IN `stdio`-only tool group** (`kegg_find`, `kegg_get_entry`,
  `kegg_pathway_graph`, `kegg_pathway_neighborhood`, `kegg_pathway_paths`, `kegg_pathway_cycles`,
  `kegg_link`, `kegg_conv`). Requires BOTH the local stdio server AND `TOGOMCP_ENABLE_KEGG=1`;
  off by default so a non-academic user can install and run TogoMCP without being handed an API
  they may not be entitled to call — an AI assistant will use any tool it can see, and eligibility
  is the user's to assert. The two gates answer different questions and compose with AND:
  the transport gate (structural, not configurable) keeps the public host away from KEGG entirely,
  and the opt-in records eligibility. Mounted by `togo-mcp-local` and
  **structurally absent from the HTTP server** — the KEGG API is licensed to academic users at
  academic institutions, and serving it from a public host that cannot verify a caller's affiliation
  would need an academic service-provider license. The gate is a `setup(local=True)` argument, not an
  env flag, deliberately: `deploy.sh` forwards env vars by a fixed list, and a knob missing from that
  list is silently inert in production — that failure happened twice in one week (2026-07-29), both
  times with a green test suite. A licensing boundary must not be one forgotten list entry away from
  opening. `TOGOMCP_ENABLE_KEGG` does not weaken this: it is ANDed BEHIND the transport gate (so it
  has no effect on the HTTP path at all — `deploy.sh` never enters the picture) and it is
  **fail-closed**, since absent/empty/misspelled all mean OFF. The forwarding hazard is about a knob
  whose absence leaves a boundary OPEN; this one's absence closes it. It is deliberately NOT added to
  `compose.yaml`/`.env.example`/the `deploy.sh` lists, which would only imply it does something there.
- **KGML parsed into a signed directed graph** (`togo_mcp/kgml.py`, pure/stdlib-only, 39 tests, no
  network). This is the point of carrying KEGG at all: RDF Portal cannot answer "does A activate or
  inhibit B" in the form KGML states it. (Reactome RDF *does* carry signed regulation — 61,819 BioPAX
  `controlType` statements — but the sign is on a REACTION, so MDM2's repression of p53 is stored
  there as ACTIVATION of "MDM2 ubiquitinates TP53"; KGML states the between-molecule outcome
  directly.) Raw KGML is never
  returned — it is coordinate-heavy XML whose edges reference drawing-box ids, not genes.
  Eight distinct traps are resolved, six from the DTD and **two found only by running real maps**
  (both invisible in edge counts, visible only in connectivity): one entry box is a whole paralog
  family (a naive parse drops 23–76% of identifiers); complexes are indirection nodes; an `ECrel`
  edge's compound `@value` is an *entry id*, not an accession; cross-map pointers are not
  interactions; a `<reaction>`'s `@id` is its *enzyme's* box; rendering-only entries are not
  molecules; **the enzyme and compound layers are never joined by KGML** (so a metabolic map parses
  disconnected by construction — bridged with explicit `catalysis` edges); and **one molecule is
  drawn several times with different ids** (hsa05200: 54 duplicate drawings, 49 → 32 components once
  merged).
- **`metabolic_gaps` — the steps an organism cannot perform.** In an organism map KEGG keeps the
  reference layout and leaves the missing steps as bare `ortholog` boxes. These are a *result*, not a
  parse failure, and are reported as such. Confirmed arithmetically, twice, counting entry boxes:
  `ko00010` reactions 63 − `hsa00010` 34 = 29 = hsa00010's isolated ortholog boxes (and 63 − 35 = 28
  for `eco00010`). Under the default duplicate-merge these become 25 and 23 — the count of *distinct*
  missing steps rather than boxes, which is the biologically meaningful number.
- **Feedback-loop detection (`kegg_pathway_cycles`) and signed route enumeration
  (`kegg_pathway_paths`).** A directed cycle *is* a feedback loop, and the product of its edge signs
  says whether it is negative (self-limiting) or positive (self-reinforcing, switch-like) — a
  structural claim about a pathway that no keyword search surfaces and that RDF Portal cannot answer.
  Two traps are handled rather than left to the caller. `find_paths` returns an empty list both when
  an endpoint matched nothing and when the endpoints are fine but unconnected, so the tool resolves
  the endpoints itself and reports `unresolved` separately from `no_path_note`. And the
  `feedback` filter necessarily runs AFTER the `max_cycles` cap, so a filtered-empty result under a
  reached cap is not a real zero — `truncated` says so explicitly.
  On METABOLIC maps `max_length` must be raised: compounds are joined through their enzyme, so the
  hop count is about double the reaction count (glucose → pyruvate in glycolysis needs ~12, not the
  default 6).
- **Fixed: parallel reactions collapsed into identical path rows.** `find_paths` projected each edge
  without its reaction accession, so two genuinely different reactions joining the same pair of
  metabolites produced byte-identical output — a caller saw one path apparently repeated, and the
  duplicates consumed the `max_paths` budget. The accession is now on every path edge (verified on
  ko00010: R00200 vs R00199, two pyruvate-kinase routes that had been indistinguishable).
- **`kegg_conv` as the bridge to RDF Portal.** KEGG identifiers do not resolve in `run_sparql`, so
  the tool returns prefix-stripped `source_id`/`target_id` alongside the KEGG-namespaced forms:
  genes ↔ UniProt / NCBI Gene / NCBI Protein, chemicals ↔ ChEBI / PubChem. The Usage Guide's Database
  Catalog now states this explicitly, since an agent that skips it will put `hsa:10458` into a SPARQL
  query and get zero rows.

### Changed

- **`kegg_pathway_cycles` no longer oversells what it can find, and says so in the payload.**
  Measured across the six-map validation set it returns **zero signed cycles**: hsa04151 has no
  cycles at all despite being 98% signed, hsa04010 and hsa05200 have 4 and 3, every one `unsigned`.
  The reason is not a parser defect — a KEGG map is a DRAWING of one process, not a complete
  interaction model, so a canonical loop routinely has an arm that is simply absent. On hsa05200
  `MDM2 -| TP53` is drawn (sign -1) but `TP53 -> MDM2` is not: TP53's six outgoing edges all go to
  downstream effectors, and the induction arm lives on another map, so p53/MDM2 cannot close at any
  depth. (Duplicate layout entries are a third cause, and that one the parser does fix — merging
  takes hsa05200 from 0 cycles to 3.)
  So an empty result means "not drawn as a closed loop on THIS map", never "no feedback exists". The
  tool now ships an `interpretation` block saying exactly that, because empty is the NORMAL outcome
  and the obvious reading of it is wrong. **For any signed claim, `kegg_pathway_paths` is the robust
  primitive** — its `net_sign` needs only a path, so it returns the MDM2 -| TP53 inhibition the cycle
  search cannot see.
- **Reversible-reaction 2-cycles are classified and excluded by default.** A reversible reaction
  A↔B is emitted in both directions and so IS a 2-cycle by construction, with no feedback meaning
  (82 of ko00010's 102 two-cycles). `find_cycles` now marks them `artifact:
  "reversible_reaction"`; only the unambiguous length-2 same-reaction case is marked, since a longer
  cycle over reversible steps can be real biochemistry. This is a small cleanup and is documented as
  one — 69 of ko00010's 5,001 cycles at depth 6 — not a rescue: cycle enumeration on a metabolic map
  is meaningless regardless, because such a map has no signed edges at all.
- **The Usage Guide is now transport-aware.** The guide is served by both transports, so the KEGG
  material first shipped in full to HTTP clients that have no `kegg_*` tools — six tools' worth of
  operating instructions for things they cannot call, led by a sentence asserting KEGG "is reachable".
  It is now split: the catalog keeps a short, transport-neutral note (KEGG is not an RDF Portal
  database, `database="kegg"` is invalid, and if you see no `kegg_*` tool then KEGG is unavailable —
  use `reactome`/`rhea` and do not report it as an error), while the operating detail lives in
  `usage_guide_v6/local_only/kegg.md` and is appended only where the tools are actually mounted.
  The gate reads the LIVE tool registry rather than a flag, so the guide cannot disagree with what
  the server exposes, and the part files sit in a subdirectory that the guide's top-level `*.md`
  glob cannot reach by accident.
  The first attempt at that gate was wrong in a way worth recording: it assumed `mcp.get_tool()`
  RAISES for an unknown tool, when it returns `None`. The condition was therefore always true and
  every HTTP client still got the stdio-only section — the exact bug the change existed to prevent.
  Both halves are now pinned by tests that fail if the two transports stop differing.

### Notes

- Every `kegg_*` tool reports **how much of a map is actually signed**
  (`signal_quality.signed_edge_fraction`) next to any sign it returns. The fraction swings from 0.98
  (hsa04151) to 0.40 (hsa04010) to 0 (metabolic maps), because most KGML relations record a
  *mechanism* (`phosphorylation`, `binding/association`) without saying whether the effect activates
  or inhibits. A `net_sign` of 0 means UNKNOWN, never "no effect" — without that number an agent
  over-reads the graph.
- The 3 requests/second KEGG cap is enforced by a **process-wide** limiter, not a per-tool one, and
  KGML is memoized in-process; HTTP 403/429 is surfaced as a licence/rate signal and is never retried.
- No MIE file and no `endpoints.csv` row: KEGG has no SPARQL endpoint, and the MIE format describes a
  SPARQL schema. `database="kegg"` is invalid on `run_sparql`/`get_MIE_file` and stays that way.

## [2.3.0] - 2026-07-31

<!-- whatsnew: 2026-07-31 | New database: the <strong>NHGRI-EBI GWAS Catalog</strong> — 955,930 SNP–trait associations across 89,981 studies, with p-values, effect sizes, risk alleles and mapped genes, joinable to EFO trait terms. Ask things like "which variants are associated with QT interval, and how strong is the evidence?" -->

### Added

- **`gwascatalog` — the NHGRI-EBI GWAS Catalog, the 37th database.** Published genome-wide
  association results: 955,930 SNP–trait associations (801,096 at genome-wide significance) over
  444,106 SNPs, 89,981 studies and 11,017 EFO traits. It sits on the `ebi` endpoint we already talk
  to, so this is a registry row plus an MIE — no new infrastructure.
  Picked from the production tool-call log rather than by guesswork: with the ~94% of traffic that is
  a load-test harness and one automated pipeline filtered out, the largest remaining usage cluster is
  disease-variant work chaining `clinvar` → `togovar` → `medgen` → `mondo` → `hco` → `hgnc`, and
  trait association is the layer that thread was missing.
  The MIE ships 10 live-verified examples (4 basic, 3 intermediate, 2 aggregation, 1 cross_db) and
  documents three traps an agent cannot recover on its own. **The two vocabularies in the graph store
  string literals in opposite term forms** — `gwas:has_snp_reference_id` needs `^^xsd:string` while
  `m2r:snps` needs the plain form, and `DATATYPE()` reports `xsd:string` for both, so only an `ASK`
  tells them apart; getting it backwards returns 0 rows silently. **Two parallel association models**
  coexist: 955,930 med2rdf blank-node `Association`s carrying the flat row, versus 782,879
  IRI-addressable OBAN `TraitAssociation`s — different populations, and mixing them double-counts.
  And **`?s a gwas:Study` returns 224,583 across two disjoint IRI families**, of which only 89,981 are
  real GCST study records; the rest are EBI `Trackable/*` publication stubs.
  Trait labels live only in the co-hosted `ontology/efo` graph, so the `cross_db` example is the
  route to trait names, not a nicety.

### Changed

- Adding a database is now documented as touching **five** files, not one: `endpoints.csv`, the MIE,
  the regenerated `02b_database_catalog.md`, the **hand-written** endpoint table in
  `02_budgets_and_discovery.md` (no generator touches it — two `TestUsageGuideEndpointTable` tests
  are what catch a miss), and the intro page's database grid. The README's **Contributing** section
  now lists all five with the guarding test for each; it previously said two, which is how three of
  them got missed on the first pass of this very release. A *removal* really is just the registry row.

## [2.2.1] - 2026-07-30

### Added

- **`GET /stats/log` — download the raw JSONL tool-call log, linked from the top of `/stats`.** The
  dashboard's tables are lossy roll-ups, and the failures worth finding tend not to be the ones already
  tabulated: 2.2.0 came out of reading the raw log directly, where a 62% zero-row rate on one tool and a
  single repeated dead-end query shape were plainly visible while every pre-computed table showed them as
  unremarkable traffic. This makes that escape hatch a link instead of an SSH session.
  Serves the *same* files `compute_stats` aggregates — active plus every rotated sibling, concatenated
  oldest-first — so a download is verifiably the input the dashboard's numbers came from; serving only the
  active file would silently under-report against the tables above it. Streamed in chunks rather than read
  into memory (the log reaches ~550 MB across rotations), with `X-Log-Bytes`/`X-Log-Files` headers and no
  `Content-Length`, since rotation can change the real length mid-stream.
  Behind the **same HTTP Basic gate as `/stats`**: 503 when `TOGOMCP_STATS_USER`/`TOGOMCP_STATS_PASSWORD`
  are unset (never an unauthenticated fallback), 401 without valid credentials, 404 when no log exists.
  The served path comes from `TOGOMCP_QUERY_LOG` only — nothing is caller-supplied, so there is no
  traversal surface. Documented in `log_file_specs.md`.
  Still PATCH: the semver policy scopes the public contract to the *tool surface* (tool names, parameters,
  return shapes), and this adds no tool and changes no return shape.

### Fixed

- **A 60s SPARQL timeout sat inside the endpoints' cold-cache band, so valid queries failed by chance.**
  RDF Portal endpoints charge a large penalty on the *first* touch of an entity's index pages. Measured
  on the SIB endpoint across five never-queried UniProt accessions, a **minimal** single-protein lookup
  (one IRI, `LIMIT 5`) took **53.9–62.1s cold and 0.2s warm**. The client ceiling was exactly 60.0s —
  inside that spread — so whether a perfectly good query succeeded was a coin flip. Two such lookups
  timed out in production on 2026-07-27. Raised to **90s**, which clears the observed cold maximum with
  headroom while still cutting off genuinely runaway queries.
  Raising the ceiling is the fix precisely *because* retrying is not: an **aborted** query does not warm
  the cache (verified — abort at 20s, retry still 55.3s), so only a query allowed to *complete* pays the
  cost once on behalf of every query after it.
- **The timeout message diagnosed the wrong cause and forbade the one thing that would have worked.** It
  asserted "the query is likely too heavy", told the caller to add `LIMIT` and narrow with specific IRIs,
  and ended "Do not retry the same query without changes" — advice that is impossible to follow for a
  query that is *already* a single IRI with `LIMIT 5`. The logs show an agent obeying it faithfully:
  it simplified a 26-predicate query down to 8 predicates and timed out again 74 seconds later. The
  message now names both causes, says which is likelier, and permits exactly one retry rather than
  banning it outright — while keeping the narrow-it guidance, which remains correct for genuinely heavy
  queries (the same log's MassBank timeout is a 4-way `mb:has_peak` self-join, and that advice fits it).

## [2.2.0] - 2026-07-30

<!-- whatsnew: 2026-07-30 | Drug lookups in ChEMBL now find <strong>biologics</strong> — antibodies, therapeutic proteins, vaccines and cell therapies were silently missing, so names like <em>Rituxan</em> or <em>efalizumab</em> returned nothing. A new <code>mode='extract'</code> also resolves the drugs named inside a clinical-trial intervention string such as "Ropivacaine 10% + Clonidine". -->

Found by reading the production tool log rather than by a bug report: over three days,
531 of 854 `search_chembl_molecule` calls and 341 of 351 ClinVar `run_sparql` calls
returned zero rows. Two independent causes — one a real bug, one a documentation gap
that made an LLM reproduce the same bug in hand-written SPARQL.

### Added

- **`search_chembl_molecule(mode='extract')` — resolve drugs NAMED INSIDE a string.** Exact synonym
  matching cannot resolve a clinical-trial intervention string, a dosed/formulated product, or a
  multi-drug regimen, because none of those *is* a synonym: `"Ustekinumab 90 mg"`, `"Diclofenac SR"` and
  `"Ropivacaine 10% + Clonidine 1 µg/kg"` all return zero rows under exact matching. These were **420 of
  the 531** zero-row `search_chembl_molecule` calls in the 2026-07-27..29 logs. The new opt-in mode finds
  every substance named inside the string and recovers **239 of the 420** (measured end-to-end through the
  tool, 0 errors).
  Nested synonyms collapse to the longest match, so `"Sofpironium Bromide Gel"` yields SOFPIRONIUM BROMIDE
  and not also the bare counter-ion BROMIDE, while genuinely distinct components all survive
  (`"Cisplatin, Vinblastine, Temozolomide"` → all three). Each result carries `matched_span` and
  `match_type` (`exact` | `contained`) so a caller can tell a derived hit from a real one.
  **Exact remains the default and is byte-for-byte unchanged** — this is a retry path, not a relaxation of
  the existing contract. It is a text-extraction heuristic: measured false-positive rate ~1% (2 of 239, both
  a plausible component picked out of a compound name), and it resolves a regimen to its *components*, so
  it will never return "FOLFIRI" itself.
  The remaining **181 terms are a genuine floor** — placeholders (`"Treatment A"`), procedures
  (`"Sonoporation"`), sponsor codes ChEMBL does not carry (`BIIB023`, `VK-2019`), and vaccines
  (`Synflorix`). No string technique reaches them.
- **Zero-result returns now explain themselves.** An empty `search_chembl_molecule` result was
  indistinguishable from "not in ChEMBL". Both modes now attach a `note` naming the likely cause and the
  next step (exact → suggests `mode='extract'` for a decorated string; extract → names the regimen /
  procedure / placeholder / absent-sponsor-code cases).

### Fixed

- **ChEMBL name and structure lookups silently dropped every biologic.** `search_chembl_molecule` and the
  COMPOUND branch of `search_chembl_id_lookup` constrained matches to `?m a cco:SmallMolecule`. ChEMBL's
  substance tree roots at `cco:Substance` (`SmallMolecule` | `Biological` | `UndefinedSubstance`), so
  antibodies, therapeutic proteins, vaccines, oligos and cell therapies matched the synonym but failed the
  type check and returned zero rows — no error, just an empty result that reads as "not in ChEMBL".
  `efalizumab`, `Rituxan`→RITUXIMAB, `Nivolumab` and `filgrastim` were all unreachable by name; the
  InChI/InChIKey path was hit too, where ~940k substances carry a key but are typed `UnknownSubstance`,
  `ProteinMolecule`, `Oligonucleotide` or `Oligosaccharide` rather than `SmallMolecule`.
  All three sites now match any drug-substance type. Found in the 2026-07-27..29 production tool logs
  (531 of 854 `search_chembl_molecule` calls returned zero rows); replaying the distinct failing terms
  against the widened type set recovered **110 real drugs**. The remainder are clinical-trial intervention
  strings ("Modified FOLFOX6", "Ustekinumab 90 mg") that exact synonym matching is not meant to resolve.
  `cco:TargetComponent` stays excluded so protein targets don't leak into molecule results.

### Changed

- **ChEMBL MIE: the same `cco:SmallMolecule` trap was in the *guidance*, not just the code.** The
  `name_resolve` example's `traps_avoided` prescribed `?m a cco:SmallMolecule ; skos:altLabel ?alt` as the
  brand/synonym→molecule idiom — so an LLM following the MIE reproduced the bug the code fix removed, and
  there was no worked example for molecule name resolution at all. Added `molecule_name_resolve` (Rituxan,
  Humira, Keytruda, Lipitor → 3 antibodies + 2 small molecules in 0.15s) with the counterfactual recorded:
  pinning `cco:SmallMolecule` cuts the same query from 5 rows to 2. `xdb_chebi` carried the pin too and was
  under-answering its own "approved drugs" question by 56 substances; the pin is redundant there
  (`moleculeXref`/`highestDevelopmentPhase` are molecule-only) and is now gone. `entity_counts` gained
  `drug_substances: 2,878,135` — the file previously reported only `small_molecules: 1,920,603`, which
  reads as the size of ChEMBL and hides 33% of it.
- **ChEMBL MIE: `xdb_chebi`'s `verified` block was stale.** Its recorded `first_row` (ABACAVIR, dated
  2026-07-22) no longer reproduces — re-running the *original* query verbatim today returns
  2-MERCAPTOETHANESULFONIC ACID first, so this is upstream drift rather than a consequence of the type-pin
  removal. Re-verified and re-dated, with that distinction noted inline.
- **ClinVar MIE: new `sig_by_gene` example, and a warning off the `TypeAlleleDescr` dead end.** The
  per-gene significance breakdown — the composition of the gene pin and the classification walk — had no
  worked example, and the plausible-looking shortcut through `cvo:TypeAlleleDescr` +
  `cvo:clinical_significance` returns zero rows with no error for essentially every gene: of 26,161
  `TypeAlleleDescr` nodes only 280 carry `clinical_significance`, and those 280 cover **BRCA2 and BRCA1
  only**. That shape accounted for 340 of 341 zero-row ClinVar queries in the same production logs. The
  correct route (via `cvo:classified_record`) answers the EGFR case in ~0.3s and now ships as a verified
  example with the trap recorded in its `traps_avoided`.

## [2.1.3] - 2026-07-30

### Fixed

- **Claude setup guide: wrong settings path, and Team/Enterprise had no route at all.** Verified against
  Anthropic's custom-connectors article (which, unlike OpenAI's help centre, is fetchable and carries an
  "Updated" date). Three corrections: the path is **Settings → Customize → Connectors → "+" →
  "Add custom connector"**, not "Settings → Connectors" with a button "at the bottom of the page";
  **Team and Enterprise require an owner to add the connector organization-wide first**
  (Organization settings → Connectors → Add → Custom → Web) and members cannot self-add before that, so
  the omission stranded every Team/Enterprise user; and custom connectors are available on **all plans**
  including Free (capped at one) rather than paid-only as the heading implied — also on Cowork, not just
  Claude and Claude Desktop.
- **Method 2 reframed honestly.** The `claude_desktop_config.json` + `npx mcp-remote` recipe is a
  community bridge, not an Anthropic-documented path — the article states that file is for genuinely
  local MCP servers. It is now marked optional, with the note that Method 1 covers every plan, which
  removes its original "for people without a paid plan" rationale.

## [2.1.2] - 2026-07-29

### Fixed

- **Setup guide: the "Gemini CLI" tab documented a retired product with the wrong config key.** Google
  retired Gemini CLI on **2026-06-18** for the free tier, Google AI Pro, Ultra and Google One,
  replacing it with **Antigravity CLI**; it survives only for Gemini Code Assist Standard/Enterprise,
  Google Cloud access, and paid Gemini API keys. The page had carried the old instructions for six
  weeks. Worse, the two are not interchangeable and the mismatch fails *silently*: Antigravity reads
  `~/.gemini/config/mcp_config.json` and requires `serverUrl`, and its docs state that "legacy fields
  like `url` or `httpUrl` are not supported" — while the page showed `settings.json` with `httpUrl`.
  Anyone who followed it got a connector that never connected, with no error explaining why.
  The tab is now Antigravity-first with Gemini CLI as a footnote for the plans that still have it.
- **Setup guide links now point only at first-party docs.** The Gemini tab linked `geminicli.com`,
  one of several unofficial mirrors (`gemini-cli.xyz`, `geminicli.cloud`, `geminicli.work`). It returns
  200 and looks authoritative, which is precisely the hazard — it was still serving Gemini CLI
  instructions six weeks after the product was retired. Replaced with `antigravity.google/docs/mcp`
  and `google-gemini.github.io/gemini-cli/docs/`.

## [2.1.1] - 2026-07-29

### Fixed

- **ChatGPT setup guide: the plan tiers are now stated, and stated correctly.** 2.1.0 removed the tier
  claim on the grounds that sources disagreed irreconcilably. They didn't — the disagreement was between
  a dated, authoritative source and an undated stale one. OpenAI's help-center article (revised
  2026-07-28) is unambiguous: Business/Enterprise/Edu get full MCP and an admin must *publish* the app;
  **Pro is read/fetch only**; **Plus cannot use custom MCP connectors at all**. The
  `developers.openai.com` guide the page had been pointing at claims all five tiers get full read+write,
  and is wrong on both Plus and Pro; it carries no date or changelog, which is what made its staleness
  invisible. Note the help-center article is Cloudflare-blocked to WebFetch *and* to curl with a browser
  UA, so it can only be checked by a human in a browser — a 403 there is not a dead link.
  Stating the tiers matters: a Plus user following the old steps would simply fail with no explanation.
  Also corrected the menu path (**Settings → Apps**, not "Apps & Connectors"), added the Scan Tools and
  admin-publish steps, and noted that Developer Mode is web-only.

## [2.1.0] - 2026-07-29

<!-- whatsnew: 2026-07-29 | All tools now declare themselves <strong>read-only</strong> in the MCP protocol, so clients such as ChatGPT no longer treat every query as a write action needing confirmation. -->

### Added

- **All 29 tools now declare `readOnlyHint`** (plus `openWorldHint`) in their MCP annotations.
  TogoMCP has always been read-only — every tool is a query, search or ID conversion, and nothing
  writes to a database — but that was stated only in prose, and MCP's default for an *unannotated*
  tool is the unsafe one. OpenAI's ChatGPT developer-mode docs are explicit that "tools without this
  hint are treated as write actions", so an unannotated read-only server draws a confirmation prompt
  on **every** call and can be refused outright by a plan that only permits read/search connectors.
  Claude and other clients use the same hint to decide what may be auto-approved. `destructiveHint`
  and `idempotentHint` are deliberately left unset — the spec defines both as meaningful only when
  `readOnlyHint` is false. A test guard fails the build if a new tool omits the annotation, since the
  failure is otherwise invisible.

### Changed

- **ChatGPT setup guide no longer states a plan-tier list.** The page claimed Developer Mode was
  available to "Plus, Pro, Business, Enterprise, or Edu". Checking that against sources found three
  mutually inconsistent accounts — OpenAI's own developer guide says all those tiers with full
  read+write, secondary write-ups say Plus/Pro are read-only, and user reports exclude Plus
  entirely — with the authoritative help-center article Cloudflare-blocked to any automated check.
  Developer Mode is a staged-rollout beta, so the tier matrix is genuinely unstable. The page now
  links to OpenAI's guide for eligibility and states what settles it regardless: TogoMCP needs only
  read access, so a plan limited to read/search connectors runs it in full.

## [2.0.2] - 2026-07-29

### Fixed

- **The 2.0.1 proxy fix did not work in production — two reasons, both mine.** It shipped, deployed,
  and the `https://` → `http://` redirect downgrade persisted unchanged.
  1. **Wrong address range.** `forwarded_allow_ips` defaulted to `172.16.0.0/12`, derived from
     `compose.yaml`. But Compose is not the production path — `scripts/deploy.sh` is, and it runs
     **rootless podman with slirp4netns** on vs94, where the rootlesskit port handler SNATs every
     inbound connection to the container's own slirp address `10.0.2.100`. Not in the list, so
     uvicorn kept discarding `X-Forwarded-Proto`. The default now covers all three runtimes we
     deploy on: `10.0.2.0/24` (rootless podman), `10.88.0.0/16` (rootful podman), `172.16.0.0/12`
     (docker/compose).
  2. **The documented override could not reach the container.** `deploy.sh` forwards a fixed list of
     env vars and `TOGOMCP_FORWARDED_ALLOW_IPS` was not in it, so setting it in `.env` did nothing.
     Now forwarded, per-service, like every other knob.
  Both failures were silent — an untrusted `X-Forwarded-*` header is dropped, not rejected — and both
  came from treating `compose.yaml` as the deployment. Regression tests now assert the default trusts
  a slirp4netns peer and that `deploy.sh` forwards the override.
- **Corrected the rationale for not using `*`.** 2.0.1 argued a tight list protects the hashed peer
  IP in the tool-call log from forgery. On the rootless-slirp4netns path that field is *already*
  constant — every client arrives as `10.0.2.100` — so the tight list buys nothing there and the real
  protection is that only the proxy can reach the published port. The argument still holds on the
  rootful/compose paths, where the peer is the true client.

## [2.0.1] - 2026-07-29

<!-- whatsnew: 2026-07 | Published in <em>Database</em> — <a href="https://doi.org/10.1093/database/baag042" target="_blank" rel="noopener">2026:baag042</a>. -->

### Removed

- **`data/resources/structured_query_insight.md`** — a dead 2026-02 working note, referenced
  by no code and served by no tool, but shipped in every wheel and image via `package-data`.
  Its one idea (the specific IRI → `VALUES` → typed predicate → graph navigation →
  `bif:contains` → `FILTER(CONTAINS())` hierarchy) is already a line in the Usage Guide, and
  its "how to document this in an MIE" section still showed the pre-v3 `sparql_query_examples`
  skeleton. Removed because an unread file that contradicts the current format is a trap for
  whoever greps it next, not because of its size. Recoverable from git history.

### Fixed

- **Agent-facing docs now name the v3 MIE sections that actually exist.** The v3 release
  reshaped the MIE format but left the *instructions* pointing at v2 keys: the Usage Guide's
  "read in this order" list led with `critical_warnings` and included `shape_expressions`
  (ShEx was removed wholesale in v3), and `get_MIE_file`'s own description told the agent to
  check every predicate against `co_hosted_graphs`/`critical_warnings` — none of which appear
  in any of the 36 served files. Every session read that. Now points at `global_gotchas`,
  `graphs.co_hosted`, `examples` (+ per-example `traps_avoided`), `schema_delta` and
  `id_join_map`, and steers toward adapting a live-verified example over assembling a query
  from the schema. The trap-banner code was already format-agnostic, so served *behavior* was
  never wrong — only the guidance. Same fix applied to the disease-analysis, qa-generator and
  research-article-analysis skills.
- **UniProt MIE re-verified against the live endpoint (2026-07-29).** A UniProt release had landed
  since the file was authored, so every count it served was stale — reviewed Swiss-Prot 574,627 →
  575,503, and the `go_function`/`ec_class` example figures with it. Discovery also found six
  UniProt-owned graphs missing from the graph list (including `obsolete`, whose deleted entries the
  file's own gotchas already discussed) and a previously undocumented trap: `rdfportal.org/ontology/go`
  duplicates GO labels against UniProt's own `go` graph — the labels agree, so the duplicate reads as
  a legitimate multi-valued label and `DISTINCT` hides it, while the `subClassOf` sets differ. All 12
  examples re-executed live. Doubles as the TIER_C acceptance run for the v3 authoring tooling.
- **UniProt MIE: GO labels come from EIGHT graphs, not two.** The `go_label_duplication` trap added
  earlier in this cycle understated itself ×2 because it was derived from a single GO term. Measured
  across a real protein's annotations, an unpinned `?goTerm rdfs:label ?l` returns 238 rows for 70
  terms (~3.4x) — and two of the eight sources are UniProt's *own* `keywords` and `locations` graphs,
  so pinning "UniProt's graphs" does not fix it. Corrected, and now demonstrated by a new verified
  `go_label_pin` example rather than described in prose.
- **`get_sparql_endpoints` no longer advertises a nonexistent tool for MeSH.** The
  `keyword_search_api` column in `endpoints.csv` named `search_mesh_entity`; the tool is
  `search_mesh_descriptor`. All 36 rows were audited — this was the only bad value.
- **HTTPS scheme is no longer lost behind the reverse proxy.** uvicorn parses `X-Forwarded-*`
  by default but trusts only `127.0.0.1`, and the container is published as a host port — so the
  proxy arrives via the Docker bridge gateway and `X-Forwarded-Proto` was being discarded. The app
  therefore saw `scheme=http` and emitted absolute redirects that downgraded `https://` to `http://`
  (visible on the `/mcp/` → `/mcp` trailing-slash 307). `forwarded_allow_ips` is now passed through
  to uvicorn, defaulting to loopback + the Docker bridge range (`172.16.0.0/12`, since Compose
  allocates project networks unpredictably across it) and overridable via
  `TOGOMCP_FORWARDED_ALLOW_IPS` for a proxy on another subnet. Deliberately **not** `*`: the peer
  address is recorded (hashed) in the tool-call log, so blanket trust would let anyone able to reach
  port 8000 directly forge the logged IP. This is only half the fix — the proxy must also *send*
  `X-Forwarded-Proto` (dbcls/togomcp#175).

## [2.0.0] - 2026-07-24

<!-- whatsnew: 2026-07-24 | The database knowledge files (MIE) were rewritten to a leaner format — about half the size, with faster and more reliable query construction. The three database-discovery tools (<code>list_databases</code>, <code>find_databases</code>, <code>list_categories</code>) were consolidated into the built-in Usage Guide, which now carries a catalog of all 36 databases. -->

The MIE-format redesign (**v3**). A ground-up rewrite of every MIE around verified, executable
worked examples — the load-bearing query-construction content the 2026-07 ablations isolated —
collapsing the v2 format's 4× restatement (schema list + ShEx shape + worked query + sample triple)
into one atomic unit. All 36 served MIEs were rebuilt; the corpus is **50.9% smaller**
(1.57 MB → 770 KB). Validated as an equivalence gate over the full 100-question benchmark (×3, API
answering + judging): judge score flat within the declared ±0.5 margin (paired Δ **+0.29/20**, 95%
CI [−0.09, +0.68]), factoid correctness **up** (+1.0 on factoid questions), and measured runtime
**−15% input tokens / −15% cost / −6% latency**. Durable record:
`benchmark/studies/redesign/release/FINDINGS.md`.

MAJOR because the discovery trio is removed from the tool surface.

### Removed

- **`find_databases`, `list_databases`, `list_categories`** — the discovery trio. The full
  `database=` roster is already always on the `run_sparql` / `get_MIE_file` schema, and the
  descriptions/keywords/categories they served moved to a static, generated **Database Catalog**
  section of the Usage Guide. Removing them retires a whole class of "which tool tells me what
  exists" round-trips (agents can pick a database by reading the guide).

### Added

- **Database Catalog in the Usage Guide** — a build-time section listing all 36 databases (title,
  one-line description, keywords) grouped by category, generated from the MIE `discovery:` blocks by
  `scripts/generate_usage_guide_catalog.py` (`--check` / `--list-categories` modes), with a
  `test_catalog_in_sync` drift guard and a CI job (`catalog.yml`).

### Changed

- **Served MIE corpus flipped to the v3 format** (`togo_mcp/data/mie/*`) — same databases, new
  structure (`discovery` / header / `examples` / `schema_delta` / `id_join_map`), 29–65% smaller per
  file. No server-code change: the reader already handled both formats (`discovery`-or-`schema_info`,
  `global_gotchas`-or-`critical_warnings`).
- **Workflow STEP 0 is now a no-tool catalog scan** (was `find_databases(...)`) — updated in the
  `TogoMCP_Usage_Guide` docstring and guide parts 01/02/03.
- **Empirical budgets + tool tiers refreshed** from the v3 100-question run (optimal total tool
  calls 6–15 → 4–10; consecutive-SPARQL penalty 1.26 → ~1.1; `find_databases` removed from the tiers).

## [1.7.1] - 2026-07-18

Follow-up to the 1.7.0 co-tenancy sweep: the sweep verified `co_hosted_graphs` and
`critical_warnings` but not the example queries agents copy. An audit of all 36 MIEs
found — and this release fixes — templates that silently returned 0 rows or contradicted
their own file. No tool-surface change; the served MIE/guide content is corrected.

### Fixed

- **11 broken example queries across 10 MIEs, each verified live.** Nine `anti_patterns.correct_sparql`
  / example blocks that returned 0 rows against the endpoint: `oma` (impossible class + no
  organism→taxon edge; rewritten as a HOG-family GROUP BY → 8,763), `supercon` (fictitious
  namespace/class → real `Schema:OxideAndMetallic` Tc scaffold → 4,707), `ddbj` (Gene `bfo:0000050`
  points at the Sequence, not the Entry → 3,244,894), `pubchem` (CID string mistaken for SMILES +
  unpinned descriptor graph → 1,231), `pubtator` (threshold above the IRI's max), `jpostdb`
  (non-existent `jpost:isDetectedIn` → PeptideEvidence bnode path → 242), `bacdive` (`^^rr:Literal`
  GramStain + boolean SporeFormation), `taxonomy` (Superkingdom example missing the graph pin and the
  `131567` exclusion, and mis-describing the bare-namespace rank), `nando` (anti-pattern taught
  `STRSTARTS` as corrective when it is a no-op — real fix is pin + `COUNT(DISTINCT)`); plus `pubmed`'s
  cross-DB join (`rdfs:seeAlso`→`fabio:hasSubjectTerm` for a disease topic).
- **Secondary-section doc drift in 6 MIEs**: `chebi` (a `data_integration` bullet prescribing a
  dead `skos:exactMatch`→ChEBI join), `pubmed` (`mesh/2025` pointer that resolves 0), `chembl`
  (34.0/36.0 version mismatch — counts re-confirmed on 36.0), `glycosmos` (~60 vs measured 148 graphs),
  `go` ("EIGHT" vs ten graphs), `mediadive` (missing the shared-DSMZ-namespace `schema:` prefix warning).
- **`amrportal`** two-stage cross-DB example split into two independently-runnable examples (was one
  un-runnable concatenated block).
- **`uniprot`** OMA warning extended to row-returning `SELECT`s (was framed as counts-only).
- **Benchmark**: 12 questions graph-pinned against co-tenant inflation (no recorded answer changed).

### Added

- **`scripts/check_mie_examples.py`** — runs every MIE's `sparql`/`correct_sparql` block against the
  live endpoint and gates on zero-row/error (with an `expect_empty` allowlist). Wired into the
  mie-generator skill's Phase 5b, which required this check but only in prose.
- **`benchmark/scripts/check_answer_drift.py`** — re-runs every stored benchmark query against its
  recorded `result_count`, the gap `verify_questions.py` (structure-only) can't cover.
- **Usage guide**: CO-TENANCY point 1 now says pin the graph *set* a database owns (UniProt is ~16
  graphs) — a single-graph pin returns empty for a leg whose data lives in a sibling.

## [1.7.0] - 2026-07-17

<!-- whatsnew: 2026-07-17 | Query results are more trustworthy: <code>get_MIE_file</code> now leads with each database's "traps" (mandatory filters, namespace pitfalls, and shared-graph count inflation), and all 36 databases document cross-graph co-tenancy so counts aren't silently inflated. -->

### Added

- **`co_hosted_graphs` on `mondo` and `taxonomy`**, both probe-verified: `ontology/efo`
  re-declares 16,423 of MONDO's 33,840 classes (×4 join multiplier — 83,035 rows vs 33,766
  pinned), and `dataset/microbedbjp` re-declares 2,153,834 NCBI taxon IRIs at an *older
  nomenclature vintage* (40,252 taxa carry a conflicting `scientificName` — taxid 1224 is
  "Pseudomonadota" authoritatively but "Proteobacteria" there). `dataset/gtdb` was probed
  and recorded as clean — it uses its own IRIs, zero overlap.
- **`mondo.yaml`: EFO's label copy can hide obsolescence.** Where the two graphs disagree
  (5 classes), EFO holds a stale label omitting MONDO's `obsolete ` prefix — so
  `FILTER(!STRSTARTS(?label, "obsolete"))` over the union keeps a retired class.
- **`rhea.yaml`: never name a participant via the ChEBI IRI.** `rh:chebi` points at an OBO
  class carrying no `rh:id` (0 of 13,530) and `rdfs:label` on only 428 (3.2%) — so that join
  silently drops ~96.8% of participants as a *partial* result. Names live on Rhea's own
  compound node (`rh:name`, 100% coverage). Includes an anti-pattern pair.
- **`bacdive.yaml`: `schema:` is not schema.org.** It means `https://purl.dsmz.de/schema/`;
  the endpoint auto-declares it, so the conventional `PREFIX schema: <http://schema.org/>`
  makes every pattern return 0 rows silently. Also: phylum names are stored unmerged across
  two nomenclature vintages (Firmicutes 13,862 + Bacillota 1,944, etc.), so filtering on the
  current name alone returns a small minority.
- **`get_MIE_file` now prepends a trap banner** headlining that database's critical warnings
  and co-hosted graphs above the YAML body, with a per-predicate check instruction. The
  banner is `#`-commented, so banner + body still parses as YAML.
- **Every one of the 36 databases now declares `co_hosted_graphs`** — 20 with probe-confirmed
  traps, 16 recorded probed-clean or exempt. Previously 3 did. Each entry names the sibling graph,
  the re-declared predicate, a **measured** multiplier, the trap kind and the fix; each clean note
  says which legs were probed. Highlights, all verified twice (agent + independent re-run):
  `glycosmos` ×4.16 with undocumented `tmp/*` staging graphs that duplicate real ones exactly
  (254,097 IRIs, 100% overlap); `go` ×3.27 (a *glycosmos* graph is co-hosted on `primary` and
  re-declares 19,255 GO classes); `chebi` up to ×12 on water — a product of 4 type-graphs × 3
  label-graphs; `ensembl` ×3 human / ×2 mouse; `bgee`/`oma` share 908,030 gene IRIs, and OMA's
  unpinned form does not inflate — it times out; `mogplus` **×701.6** (43,501 unpinned vs 62 — 99.86%
  foreign). `supercon` is the only genuine single-graph exemption.
- **`ddbj`: the same taxon IRI is labelled `"9606"` in one of its graphs and `"Homo sapiens"` in
  another — and both are in ddbj's own `graphs:` list.** An inward trap, invisible to any rule keyed
  on databases-per-endpoint; a naive label read returns the bare taxid ~half the time.
- **`nbrc`: pinning the NBRC graph is not enough.** Its canonical taxon link lands on
  `identifiers.org/taxonomy/<taxid>`, which co-hosted `microbedbjp` re-declares at an older
  nomenclature vintage — so the strain→taxon→name join is ×1.94 (42,416 rows / 21,869 strains vs
  21,858 pinned) with 1,211 taxa carrying conflicting names. The trap is on the **name leg**, in a
  graph the reader never asked for. Recorded with its cost: pinning drops 11 strains whose only name
  lives in the legacy graph.
- **`pdb`: BMRB owns the only `rdfs:label` on 29,544 PDB entry IRIs** (its internal `"info:pdb/1ATP"`);
  `dataset/pdb` puts none on entries, so an unpinned title query answers with another database's URI.
- **`amrportal`: ARO *is* loaded in-graph** (8,564 labelled classes; `ARO_0000073` → "meropenem").
  The file previously claimed no ARO ontology was loaded — safe for joins, but it denied a real
  capability by sending readers to OLS4 for labels that resolve locally.

### Changed

- **Usage guide v5 → v6: the endpoint table was wrong exactly where it mattered most.**
  It listed `sib` as "UniProt · Rhea" — OMA has been mounted there since 2026-04-28, and
  OMA is the graph that silently supplies `dcterms:identifier` and produced the one
  materially wrong benchmark answer (Q076: 248, truth 249). The guide was actively
  *reassuring* an agent that no co-tenant could corrupt a UniProt query. `primary` was
  listed with 5 databases; it hosts **16**. `ebi` was missing AMR Portal, and six
  endpoints (pubchem, pdb, ddbj, glycosmos, nims, togovar) were absent entirely — the
  table covered 15 of 36 databases. Now generated from and **regression-tested against**
  `endpoints.csv` (`TestUsageGuideEndpointTable`), because this table drifts silently and
  a stale copy is worse than none. Entries are now the exact `database=` keys, since a
  display name ("MoG+", "AMR Portal") does not resolve.
- **Usage guide gained the defensive-SPARQL rules it never had.** A grep of all four v5
  part files for `GRAPH`/`FROM <`/pin/`DISTINCT`/`xsd:string` returned **zero** hits: every
  rule ratified by the 2026-07-17 audit lived only in `qa-generator` (Hard Rules 4/5,
  C28/C29) or the MIE spec — i.e. on the *authoring* path. The usage guide is what a **live
  agent** reads, and it carried none of them. Added: CRITICAL RULE 3 (pin every graph), a
  🕸️ CO-TENANCY section, and three silent-failure traps (literal-form polymorphism →
  `STR(?label)`; hollow `VALUES` blocks, which are valid SPARQL returning a plausible wrong
  number; release-pinned IRIs → stable-ID anchoring with mandatory `^^xsd:string`).
  Co-tenancy is framed as a property of **graphs, not databases**, so single-tenant
  endpoints (TogoVar: 2.9M variant IRIs re-typed across its own two graphs) are not
  mistaken for safe.
- **The pin is not ground truth, and the guide says so.** Pinning can drop *legitimate*
  rows — `dataset/microbedbjp` re-declares NCBI Taxonomy at an older nomenclature vintage,
  and "Superkingdom Bacteria" survives only there. A pinned/unpinned disagreement is
  documented as a finding to explain, not a number to adopt; trusting the pin blindly would
  have turned two correct benchmark answers into wrong ones.
- **`get_MIE_file` reading order now surfaces `co_hosted_graphs`** (rank 2, required as of
  spec v2.3), with the per-predicate re-consultation rule and "the MIE describes; the
  endpoint decides" — the lesson of the uniprot prescription below.

- **MIE spec v2.2 → v2.3.** `co_hosted_graphs` promoted OPTIONAL → **REQUIRED whenever the
  endpoint hosts >1 named graph**, and the trigger corrected from *databases-per-endpoint* to
  *graphs-per-endpoint*. The old wording exempted exactly the wrong files: `togovar` sits
  alone on its endpoint and re-types 2.9M variant IRIs across its own graphs, and
  `glycosmos`/`pubchem`/`pdb`/`ddbj` host 43–150 graphs each while being "single-database".
  A clean probe must now be recorded explicitly (`"2g probe run … — no re-declaration
  found"`); only a genuinely single-graph endpoint (`supercon`) is exempt.
- **`data_version` given a provenance rule.** It was REQUIRED but derived from nothing,
  ranging from real (`ChEMBL 34.0`) to placeholder (`Current`, `2025+`) to wrong
  (`uniprot: "Release 2024_06"` against data modified 2026-01-28). It must now be a verified
  date or an endpoint-derived release citing its source, and be re-checked whenever
  `mie_updated` is bumped.
- **`mie-generator`**: 2g probe gated on `get_graph_list()` > 1 graph (was
  `get_sparql_endpoints()` > 1 database); missing `co_hosted_graphs` is now a Phase-5 review
  failure; new 5i-2 verifies `data_version` provenance.
- **`qa-generator`**: new **C29 MIE contradiction (named-check)** — every predicate must be
  checked against the MIE's `co_hosted_graphs`/`critical_warnings` *as it is written*, not
  recalled from a Phase-1 read. Q076 called `get_MIE_file('uniprot')` and still used
  `dcterms:identifier`, which that file already documented as OMA-supplied. C27's trigger
  corrected likewise, and it now notes that `COUNT(DISTINCT)` is not a universal fix.
- **The co-tenancy trap taxonomy has THREE kinds, not two — zero IRI overlap does NOT mean safe.**
  The rule shipped earlier in this release said it did; two independent probes disproved it, and it
  had already produced a wrong entry of our own (`gtdb` was recorded "clean" on zero overlap; it is
  really ×1.33). (1) same IRI + same predicate → **row duplication** (DISTINCT masks, pin fixes);
  (2) same IRI + conflicting value → **wrong answer** (DISTINCT cannot help); (3) same class +
  *disjoint* IRIs → **scope bleed**: foreign entities silently added, every row unique and
  well-formed, so **only the pin helps** (`?e a dsmz:Enzyme` returns 627,832 of which 8.7% are
  BRENDA's, ×11.47; MediaDive's culture media ×15.5). A ×2 duplicate is conspicuous; a ×15 union of
  plausible foreign rows is not. Propagated to the spec, `mie-generator` and `qa-generator` C27.
- **`mie-generator`: the 2g probe must keep `?p` unbound.** The recipe always specified a reverse
  probe, but nothing said *why*, so a caller could and did substitute a type-first probe — which
  produces false cleans: `ensembl_grch37` types genes as `obo:SO_0001217`, not `terms:EnsemblGene`,
  while re-declaring `rdfs:label` on the same IRIs (×3, invisible to a type probe); and
  `glycovid_pubchem` declares MeSH *descriptor* IRIs as `meshv:Concept` (same-class overlap 0,
  cross-class 768). Also: inflation is a **product of legs**, and a clean probe must record *which
  legs* it checked — a bare "clean" leaves a narrow probe indistinguishable from a thorough one.

### Fixed

- **`TogoMCP_Usage_Guide` advertised "the v4 Usage Guide"** while serving v5 — two versions
  stale. The docstring is the tool description an LLM reads, so it now names v6 and carries
  the co-tenancy warning at point-of-call (`Returns:` sections are dropped by FastMCP; this
  text sits above it).
- **`uniprot.yaml` prescribed including 14,432 deleted entries, and called the correct
  exclusion an anti-fix.** The MIE told readers that `COUNT(DISTINCT ?p)` → 589,059 was
  the right protein count and that `FROM <sparql.uniprot.org/uniprot>` "silently drops"
  data. Verified live: the 589,059 includes 14,432 entries that all carry `up:obsolete 1`
  — deletions, not data. Two *independent* corrections were conflated: `COUNT(DISTINCT)`
  defeats the co-hosted OMA graph's 337,813 re-typings (same IRIs, so they collapse),
  while the obsolete entries are *different* IRIs and survive DISTINCT. Current Swiss-Prot
  is **574,627** (`FROM <uniprot>` and `FILTER NOT EXISTS { ?p up:obsolete 1 }` agree
  exactly). The retracted advice appeared in six places, including an `anti_patterns` block
  teaching it as a rule; all six now agree.
- **`uniprot.yaml`'s "93.4% of reviewed proteins have gene names" was wrong three ways.**
  The figure counted `up:encodedBy` presence (gene *nodes*, 549,969), not gene *symbols*
  (`skos:prefLabel`, **503,655** — 46,314 gene nodes are unnamed), and divided by the
  inclusive-of-deleted 589,059. Both figures are now recorded separately, and `<GeneShape>`
  warns that an inner join on `skos:prefLabel` silently drops those 46,314 proteins.
- **`mie_revised` was invisible to `stats.py`.** Six MIEs used `mie_revised`; the spec and
  `load_mie_dates()` use `mie_updated`, so those files silently fell back to `mie_created`
  and reported revision dates ~2.5 months stale (uniprot/clinvar/medgen/ncbigene/pubtator
  all read as 2026-04-29). That skewed failure triage, which treats a failure as actionable
  only if it postdates the MIE date. All six normalized to `mie_updated`.
- **`taxonomy.yaml` understated the `tax:Superkingdom` trap.** It documented "returns 0 rows
  with no error" — true only when pinned. Unpinned it returns 173,618 taxa, every one from
  the co-hosted `microbedbjp` graph: a plausible answer built entirely on legacy nomenclature.
- Stale figures corrected in `mondo.yaml` (33,840 classes / 3,974 deprecated / 29,866 active,
  and four coverage percentages re-measured) and `bacdive.yaml`.
- **Four `data_version` claims were false, all caught by the new provenance rule.** `chembl` said
  `34.0` — the endpoint carries `pav:version "36.0"` (`dcterms:modified 2025-07-28`), two releases
  stale. `ncbigene` said `Release 2026.04` on data whose newest `dct:modified` is **2024-11-21**.
  `nando` said "Current release"; it is a **2023-11-28** snapshot (~2.5 years stale) while claiming
  quarterly updates. `mesh 2024` is unverifiable — its `void:dataDump` lists years statically, a menu
  not a receipt. Now endpoint-derived and cited where derivable: pubchem 2026-05-06, go 2026-05-19,
  chebi 250, mco 2024-09-13, hco 2020-07-15, reactome 95, ensembl 115, chembl 36.0.
- **`pubmed.yaml`'s `graphs:` list sent readers to a graph that answers nothing.** It advertised
  `id.nlm.nih.gov/mesh/2025`, which shares **zero** IRIs with the unversioned MeSH that PubMed's
  `fabio:hasSubjectTerm` actually points at (the year graphs namespace IRIs by year). Following the
  MIE's own graph list returned 0 rows; verified 0 vs 14 labels on PMID 31978945. Replaced.
- **`pubtator.yaml` had a duplicate `mie_updated` key** — YAML silently kept the last, so the file
  reported older than it was. Four MIEs (`hco`, `hgnc`, `jpostdb`, `massbank`) were missing
  `mie_updated` entirely; added.

## [1.6.2] - 2026-07-17

### Added
- **The release process is now enforced, not remembered.** `CLAUDE.md` states a
  release as four required steps (bump + `uv.lock`, CHANGELOG section, PR to
  `main`, tag the *merge* commit), and
  [`.github/workflows/changelog.yml`](.github/workflows/changelog.yml) fails a
  `dev → main` PR that changes `pyproject`'s version without a matching
  `## [x.y.z] - YYYY-MM-DD` heading. The check fires only on a real version
  change and asks only for the heading.

### Fixed
- **This changelog.** It documented through 1.0.1 while `pyproject` had reached
  1.6.1 — eight undocumented releases, 303 commits — and its `[Unreleased]`
  section described the FastMCP 421 / `deploy.sh` / reproducible-build work that
  had already shipped. That section *was* 1.1.0 and is now dated as such;
  1.2.0–1.6.1 are reconstructed from git history. Tagging had also stopped after
  `v1.0.1`; `v1.1.0`–`v1.6.1` now exist, on the merge commits, matching the
  existing convention.
- `ontology` MIE (v2.2 → v2.3): `IAO_0000233` was documented as an `xsd:anyURI`
  literal "(a LITERAL, not IRI)" — backwards for the very graph its count came
  from. The predicate is polymorphic *by graph*: all IRI in `hp` (1,461), all
  `xsd:anyURI` literals in `go` (20,249), `xsd:string` in `cl`, mixed in
  `mondo`/`uberon`. Also compressed 979 → 901 lines (duplication only; every
  verified fact retained), and repaired an anti-pattern whose `wrong_sparql`
  errored instead of returning its documented 5 rows.

### Changed
- `mie-generator` skill: the literal-form probe no longer enumerates a closed
  list of string-like forms. `xsd:anyURI` is an `xsd:` type *and* string-like, so
  the previous "watch for non-`xsd:` datatypes" rule missed it. The rule is now
  to ASK for **every** datatype the survey reports, whatever its namespace.

## [1.6.1] - 2026-07-16

### Fixed
- Ran **every** `anti_patterns.correct_sparql` in the collection against its live
  endpoint: 105 runnable blocks, 5 genuinely broken. All five fixed.
  - `bgee` (v2.2): the circular-reasoning anti-pattern was broken five ways and
    had never been executed — undeclared `oba:` prefix, a nonexistent graph
    (`dataset/bgee` vs the real `http://bgee.org`), the wrong predicate
    (`RO_0002206`; Bgee uses `genex:hasSequenceUnit`), Ensembl-namespaced gene
    IRIs Bgee does not have, and `VALUES` before `SELECT`.
  - `ensembl` (v2.7): the same shared template, plus an undeclared `terms:`
    prefix. Its biotype table was also a silent top-30 of 39 — it summed to
    87,654 against a stated 87,693, the 9 omitted biotypes holding exactly those
    39 genes. Now complete, and every opaque `SO_*`/`ENSGLOSSARY_*` code carries
    a verified label.
  - `bacdive` (v2.3): `schema:hasGramStain` is `^^rr:Literal` (an R2RML
    artifact), so `hasGramStain "positive"` returned **0 rows silently**.
    `CellMotilityShape` was wrong throughout (`xsd:boolean`, not `xsd:integer`).
  - `ddbj` (v2.2): `correct_sparql` packed two queries into one block behind a
    `<...Division#PHG>` placeholder.
  - `pubtator` (v2.5): `VALUES` before `SELECT` — a syntax error, not a query.
- `ontology` MIE (v2.1): its own advice was wrong — "prefer the `<ontology/go>`
  copy" returns 0 rows for any RO_/BFO_ term GO does not itself use. Coverage is
  per-*term*, not per-graph.

### Changed
- `mie-generator` skill, two root causes so the generator stops reproducing them:
  `DATATYPE()` cannot determine a literal's match form (RDF 1.1 makes a plain and
  an `xsd:string`-typed literal the same *value*, so it reports identically for
  graphs whose required form is **opposite** — the form is now settled by a
  per-form `ASK`); and the `ontology/go` fallback above.

## [1.6.0] - 2026-07-16

### Added
- **`ontology` database** — a cross-ontology term-resolution and
  hierarchy-expansion surface over the 37 ontology graphs on the RDF Portal
  primary endpoint (785,551 `owl:Class`): HP, UBERON, CL, SO, ECO, EFO, PRO,
  FMA, CLO, EDAM, SIO and ~14 others that have no MIE of their own. Resolves
  opaque IRIs to labels and expands subtrees for joins against co-located data —
  the one thing OLS4 cannot do. Listed on the intro page and README.

### Fixed
- `ontology` MIE (v2.0): v1.0 assumed a single obo namespace, so batch
  resolution returned **0 rows, silently**, for EFO/SIO/EDAM/MEO/FMA. Adds
  per-ontology IRI namespaces, a per-ontology predicate map (FMA has no
  `skos:notation`/`oboInOwl:*`/`IAO_0000115` at all), the `part_of` partonomy
  (UBERON brain: `subClassOf*` returns 5 taxon variants and **zero** body parts
  vs 72 real parts), and `COUNT(DISTINCT)` over DAG expansions (PubCaseFinder:
  111,591 reported vs 75,562 true — which also reordered the ranking).
- `chembl` MIE (v3.4): the typing warning was **inverted**, telling callers to
  append `^^xsd:string` — the one form that returns 0 rows. ChEMBL stores plain
  literals.
- `nando` MIE (v2.2): the `skos:closeMatch` "other targets" category did not
  exist; 2,150 was a distinct-disease count mislabelled as a triple count.
- `glycosmos` MIE (v4.2): verified lectin-name grounding layer.

## [1.5.0] - 2026-07-15

### Added
- `togovar_search_variant` surfaces per-transcript VEP consequences,
  genotype/QC counts and MedGen CUIs (C2–C7).

### Fixed
- TogoVar MIE (v1.3): multi-valued ClinVar gene, `tgv_id` gating, REST paging
  cap; corrected a stale REST/SPARQL ratio and the whole-database facet comment.

## [1.4.0] - 2026-07-14

### Fixed
- TogoVar `search_*` tools (T1–T8): output bloat, opaque codes and loose
  matching — bounded SV alleles, real labels, `tgv_id`/IRI exposure, `match_type`
  ranking.
- TogoVar MIE (v1.1, v1.2): corrected the ClinVar join key; documented that stat
  facets are scoped rather than whole-database.
- `mie-generator` skill: Rule 2 extended to verify *results*, not merely that a
  query executed.

## [1.3.1] - 2026-07-14

### Fixed
- `search_rhea_entity`: projection must not change the row set — the fetch is now
  anchored on the rhea-id.

### Added
- Versioning policy documented in `CLAUDE.md`.

## [1.3.0] - 2026-07-14

### Added
- `search_rhea_entity` gains a validated `columns` parameter for enriched
  reaction fields (13 column IDs, enumerated in the tool description).

### Fixed
- Return/error contracts restored across 10 tools. FastMCP drops the `Returns:`
  docstring section, so the contract never reached the client; it now lives in
  the description body. Guarded by a test that every tool exposes one.

## [1.2.0] - 2026-07-14

### Added
- **TogoVar** as a mounted sub-server (`togovar_search_gene|disease|variant`) —
  human genome variation: gnomAD/ToMMo/JGA/BBJ frequencies, ClinVar+MGeND
  significance.
- **HCO** (Human Chromosome Ontology) and **MCO** (Mouse Chromosome Ontology)
  databases.
- ChEMBL: `id_lookup` broadened to cell_line/tissue/assay; InChIKey/InChI
  resolved via SPARQL with REST reserved for SMILES.

### Changed
- `serverInfo.version` reports TogoMCP's own version rather than FastMCP's —
  making a stale deployment visible.
- ChEMBL tools extracted into `chembl.py`; ChEMBL retry plumbing shared across
  all REST wrappers.

### Fixed
- Reactome silently dropped zero-yield `species`/`types` filters (returning 1,058
  rows for a bogus species). Filters are now honored client-side, with a real
  limit cap and an enriched return envelope.

## [1.1.0] - 2026-07-06

### Changed
- **⚠️ Breaking (deployment): upgraded FastMCP 3.0 → 3.4.3.** FastMCP 3.4.3
  ("The Fast and the Secure-ious") adds Host/Origin validation to Streamable HTTP
  for DNS-rebinding protection. Its default allow-list is localhost only, so a
  `0.0.0.0`-bound server behind a reverse proxy now returns
  `421 Misdirected Request` for any request whose `Host` is a public vhost.
  `main.py` allow-lists the public vhosts (`togomcp.rdfportal.org`,
  `test-togomcp.rdfportal.org`); add internal names via `TOGOMCP_ALLOWED_HOSTS`.
  (#115)

### Added
- `scripts/deploy.sh` — Podman deploy helper that enforces test-before-prod
  promotion: prod only promotes the exact image already tested on the test
  container, refuses unless the test container answers `200`, requires typing the
  production hostname (fail-closed), and saves a rollback pointer. (#114)
- `TOGOMCP_ALLOWED_HOSTS` / `TOGOMCP_ALLOWED_HOSTS_TEST` env vars, wired through
  `compose.yaml` and documented in `.env.example`, to add hostnames to the
  FastMCP Host allow-list without a rebuild. (#115)

### Fixed
- Reproducible Docker images. `uv.lock` is now shipped into the build context
  (it had been excluded by `.dockerignore`) and installs use `uv sync --frozen`
  / `uv run --frozen`. Previously each build re-resolved dependencies from PyPI,
  silently floating the deployed FastMCP version — which is what let an unpinned
  build pick up FastMCP 3.4.3 the day it shipped and cause a production 421.
  (#112, #113)
- `pyproject` version had been stuck at `0.1.0` while git tags moved to `1.0.x`;
  reconciled to 1.1.0 and `uv.lock` regenerated so `--frozen` builds stay
  consistent.

## [1.0.1] - 2026-05-07

### Changed
- REST-wrapper and catalog tools return graceful error payloads instead of
  raising on bad input / upstream HTTP failures.
- `find_databases` made the canonical, required database-discovery tool.

### Added
- jPOST database onboarding; `get_graph_list` extended with endpoint arguments.
- MIE spec v2.1 (shape_expressions discipline, pre-publication audit phases) and
  a corresponding MIE-file sweep.
- Benchmark result batches (Opus 4.7) with prior runs archived.

## [1.0.0] - 2026-03-07

- First tagged release. FastMCP server exposing RDF Portal SPARQL plus selected
  REST APIs (NCBI E-utilities, UniProt, ChEMBL, PDB, PubChem, Reactome, Rhea,
  MeSH, TogoID), the bundled MIE files, and the SPARQL endpoint registry.

_MIE database onboarding and revisions land continuously and are summarised per
release above; see git history for the full detail._

[Unreleased]: https://github.com/dbcls/togomcp/compare/v2.41.1...HEAD
[2.41.1]: https://github.com/dbcls/togomcp/compare/v2.41.0...v2.41.1
[2.41.0]: https://github.com/dbcls/togomcp/compare/v2.40.0...v2.41.0
[2.40.0]: https://github.com/dbcls/togomcp/compare/v2.39.0...v2.40.0
[2.39.0]: https://github.com/dbcls/togomcp/compare/v2.38.1...v2.39.0
[2.38.1]: https://github.com/dbcls/togomcp/compare/v2.38.0...v2.38.1
[2.38.0]: https://github.com/dbcls/togomcp/compare/v2.37.1...v2.38.0
[2.37.1]: https://github.com/dbcls/togomcp/compare/v2.37.0...v2.37.1
[2.37.0]: https://github.com/dbcls/togomcp/compare/v2.36.4...v2.37.0
[2.36.4]: https://github.com/dbcls/togomcp/compare/v2.36.3...v2.36.4
[2.36.3]: https://github.com/dbcls/togomcp/compare/v2.36.2...v2.36.3
[2.36.2]: https://github.com/dbcls/togomcp/compare/v2.36.1...v2.36.2
[2.36.1]: https://github.com/dbcls/togomcp/compare/v2.36.0...v2.36.1
[2.36.0]: https://github.com/dbcls/togomcp/compare/v2.35.3...v2.36.0
[2.35.3]: https://github.com/dbcls/togomcp/compare/v2.35.2...v2.35.3
[2.35.2]: https://github.com/dbcls/togomcp/compare/v2.35.1...v2.35.2
[2.35.1]: https://github.com/dbcls/togomcp/compare/v2.35.0...v2.35.1
[2.35.0]: https://github.com/dbcls/togomcp/compare/v2.34.2...v2.35.0
[2.34.2]: https://github.com/dbcls/togomcp/compare/v2.34.1...v2.34.2
[2.34.1]: https://github.com/dbcls/togomcp/compare/v2.34.0...v2.34.1
[2.34.0]: https://github.com/dbcls/togomcp/compare/v2.33.0...v2.34.0
[2.33.0]: https://github.com/dbcls/togomcp/compare/v2.32.1...v2.33.0
[2.32.1]: https://github.com/dbcls/togomcp/compare/v2.32.0...v2.32.1
[2.32.0]: https://github.com/dbcls/togomcp/compare/v2.31.0...v2.32.0
[2.31.0]: https://github.com/dbcls/togomcp/compare/v2.30.0...v2.31.0
[2.30.0]: https://github.com/dbcls/togomcp/compare/v2.29.4...v2.30.0
[2.29.4]: https://github.com/dbcls/togomcp/compare/v2.29.3...v2.29.4
[2.29.3]: https://github.com/dbcls/togomcp/compare/v2.29.2...v2.29.3
[2.29.2]: https://github.com/dbcls/togomcp/compare/v2.29.1...v2.29.2
[2.29.1]: https://github.com/dbcls/togomcp/compare/v2.29.0...v2.29.1
[2.29.0]: https://github.com/dbcls/togomcp/compare/v2.28.1...v2.29.0
[2.28.1]: https://github.com/dbcls/togomcp/compare/v2.28.0...v2.28.1
[2.28.0]: https://github.com/dbcls/togomcp/compare/v2.27.4...v2.28.0
[2.27.4]: https://github.com/dbcls/togomcp/compare/v2.27.3...v2.27.4
[2.27.3]: https://github.com/dbcls/togomcp/compare/v2.27.2...v2.27.3
[2.27.2]: https://github.com/dbcls/togomcp/compare/v2.27.1...v2.27.2
[2.27.1]: https://github.com/dbcls/togomcp/compare/v2.27.0...v2.27.1
[2.27.0]: https://github.com/dbcls/togomcp/compare/v2.26.2...v2.27.0
[2.26.2]: https://github.com/dbcls/togomcp/compare/v2.26.1...v2.26.2
[2.26.1]: https://github.com/dbcls/togomcp/compare/v2.26.0...v2.26.1
[2.26.0]: https://github.com/dbcls/togomcp/compare/v2.25.2...v2.26.0
[2.25.2]: https://github.com/dbcls/togomcp/compare/v2.25.1...v2.25.2
[2.25.1]: https://github.com/dbcls/togomcp/compare/v2.25.0...v2.25.1
[2.25.0]: https://github.com/dbcls/togomcp/compare/v2.24.0...v2.25.0
[2.24.0]: https://github.com/dbcls/togomcp/compare/v2.23.3...v2.24.0
[2.23.3]: https://github.com/dbcls/togomcp/compare/v2.23.2...v2.23.3
[2.23.2]: https://github.com/dbcls/togomcp/compare/v2.23.1...v2.23.2
[2.23.1]: https://github.com/dbcls/togomcp/compare/v2.23.0...v2.23.1
[2.23.0]: https://github.com/dbcls/togomcp/compare/v2.22.0...v2.23.0
[2.22.0]: https://github.com/dbcls/togomcp/compare/v2.21.1...v2.22.0
[2.21.1]: https://github.com/dbcls/togomcp/compare/v2.21.0...v2.21.1
[2.21.0]: https://github.com/dbcls/togomcp/compare/v2.20.1...v2.21.0
[2.20.1]: https://github.com/dbcls/togomcp/compare/v2.20.0...v2.20.1
[2.20.0]: https://github.com/dbcls/togomcp/compare/v2.19.0...v2.20.0
[2.19.0]: https://github.com/dbcls/togomcp/compare/v2.18.0...v2.19.0
[2.18.0]: https://github.com/dbcls/togomcp/compare/v2.17.0...v2.18.0
[2.17.0]: https://github.com/dbcls/togomcp/compare/v2.16.2...v2.17.0
[2.16.2]: https://github.com/dbcls/togomcp/compare/v2.16.1...v2.16.2
[2.16.1]: https://github.com/dbcls/togomcp/compare/v2.16.0...v2.16.1
[2.16.0]: https://github.com/dbcls/togomcp/compare/v2.15.0...v2.16.0
[2.15.0]: https://github.com/dbcls/togomcp/compare/v2.14.0...v2.15.0
[2.14.0]: https://github.com/dbcls/togomcp/compare/v2.13.0...v2.14.0
[2.13.0]: https://github.com/dbcls/togomcp/compare/v2.12.2...v2.13.0
[2.12.2]: https://github.com/dbcls/togomcp/compare/v2.12.1...v2.12.2
[2.12.1]: https://github.com/dbcls/togomcp/compare/v2.12.0...v2.12.1
[2.12.0]: https://github.com/dbcls/togomcp/compare/v2.11.0...v2.12.0
[2.11.0]: https://github.com/dbcls/togomcp/compare/v2.10.0...v2.11.0
[2.10.0]: https://github.com/dbcls/togomcp/compare/v2.9.1...v2.10.0
[2.9.1]: https://github.com/dbcls/togomcp/compare/v2.9.0...v2.9.1
[2.9.0]: https://github.com/dbcls/togomcp/compare/v2.8.0...v2.9.0
[2.8.0]: https://github.com/dbcls/togomcp/compare/v2.7.8...v2.8.0
[2.7.8]: https://github.com/dbcls/togomcp/compare/v2.7.7...v2.7.8
[2.7.7]: https://github.com/dbcls/togomcp/compare/v2.7.6...v2.7.7
[2.7.6]: https://github.com/dbcls/togomcp/compare/v2.7.5...v2.7.6
[2.7.5]: https://github.com/dbcls/togomcp/compare/v2.7.4...v2.7.5
[2.7.4]: https://github.com/dbcls/togomcp/compare/v2.7.3...v2.7.4
[2.7.3]: https://github.com/dbcls/togomcp/compare/v2.7.2...v2.7.3
[2.7.2]: https://github.com/dbcls/togomcp/compare/v2.7.1...v2.7.2
[2.7.1]: https://github.com/dbcls/togomcp/compare/v2.7.0...v2.7.1
[2.7.0]: https://github.com/dbcls/togomcp/compare/v2.6.0...v2.7.0
[2.6.0]: https://github.com/dbcls/togomcp/compare/v2.5.3...v2.6.0
[2.5.3]: https://github.com/dbcls/togomcp/compare/v2.5.2...v2.5.3
[2.5.2]: https://github.com/dbcls/togomcp/compare/v2.5.1...v2.5.2
[2.5.1]: https://github.com/dbcls/togomcp/compare/v2.5.0...v2.5.1
[2.5.0]: https://github.com/dbcls/togomcp/compare/v2.4.1...v2.5.0
[2.4.1]: https://github.com/dbcls/togomcp/compare/v2.4.0...v2.4.1
[2.4.0]: https://github.com/dbcls/togomcp/compare/v2.3.0...v2.4.0
[2.3.0]: https://github.com/dbcls/togomcp/compare/v2.2.1...v2.3.0
[2.2.1]: https://github.com/dbcls/togomcp/compare/v2.2.0...v2.2.1
[2.2.0]: https://github.com/dbcls/togomcp/compare/v2.1.3...v2.2.0
[2.1.3]: https://github.com/dbcls/togomcp/compare/v2.1.2...v2.1.3
[2.1.2]: https://github.com/dbcls/togomcp/compare/v2.1.1...v2.1.2
[2.1.1]: https://github.com/dbcls/togomcp/compare/v2.1.0...v2.1.1
[2.1.0]: https://github.com/dbcls/togomcp/compare/v2.0.2...v2.1.0
[2.0.2]: https://github.com/dbcls/togomcp/compare/v2.0.1...v2.0.2
[2.0.1]: https://github.com/dbcls/togomcp/compare/v2.0.0...v2.0.1
[2.0.0]: https://github.com/dbcls/togomcp/compare/v1.7.1...v2.0.0
[1.7.1]: https://github.com/dbcls/togomcp/compare/v1.7.0...v1.7.1
[1.7.0]: https://github.com/dbcls/togomcp/compare/v1.6.2...v1.7.0
[1.6.2]: https://github.com/dbcls/togomcp/compare/v1.6.1...v1.6.2
[1.6.1]: https://github.com/dbcls/togomcp/compare/v1.6.0...v1.6.1
[1.6.0]: https://github.com/dbcls/togomcp/compare/v1.5.0...v1.6.0
[1.5.0]: https://github.com/dbcls/togomcp/compare/v1.4.0...v1.5.0
[1.4.0]: https://github.com/dbcls/togomcp/compare/v1.3.1...v1.4.0
[1.3.1]: https://github.com/dbcls/togomcp/compare/v1.3.0...v1.3.1
[1.3.0]: https://github.com/dbcls/togomcp/compare/v1.2.0...v1.3.0
[1.2.0]: https://github.com/dbcls/togomcp/compare/v1.1.0...v1.2.0
[1.1.0]: https://github.com/dbcls/togomcp/compare/v1.0.1...v1.1.0
[1.0.1]: https://github.com/dbcls/togomcp/compare/v1.0.0...v1.0.1
[1.0.0]: https://github.com/dbcls/togomcp/releases/tag/v1.0.0
