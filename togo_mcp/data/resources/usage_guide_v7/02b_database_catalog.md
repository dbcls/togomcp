## 📚 DATABASE CATALOG

All 58 RDF databases. Pick by the KIND of data you need (not by entity name): find 1–3 candidates in the category index, check what each holds in the list below, then `get_MIE_file(database)` before any `run_sparql` — the MIE describes the database in full. The exact `database=` key is **bold**.

Quick hints: "MANE" → `ensembl` · "drug targets" → `chembl` · "clinical variants" → `clinvar` · "pathways" → `reactome` · "gnomAD" / "variants" → `togovar` · "orthologs" → `oma` · "expression" → `bgee` · "glycobiology" → `glycosmos` · "superconductor" → `supercon`.

**By category** (a database may appear under several):

- **annotation** — `bh26microbes` `marpolbase` `pubtator` `uniprot`
- **antimicrobial** — `amrportal`
- **biological resource** — `rikenbrc_cell` `rikenbrc_dnabank` `rikenbrc_jcm` `rikenbrc_mouse` `rikenbrc_plant`
- **compound** — `bmrb` `chebi` `chembl` `idsm` `lipidmaps` `lotus` `massbank` `pubchem` `riken_pmm` `swisslipids` `wikipathways`
- **disease** — `cellosaurus` `clinvar` `glycosmos` `gwascatalog` `medgen` `mesh` `mondo` `nando` `pubcasefinder` `rikenbrc_cell` `togovar`
- **drug_target** — `chembl` `idsm`
- **enzymology** — `brenda`
- **gene** — `bgee` `ensembl` `fantabio` `glycosmos` `hgnc` `marpolbase` `medgen` `ncbigene` `pubcasefinder` `rikenbrc_dnabank` `tismed` `wikipathways`
- **genomics** — `bh26microbes` `fantabio` `gwascatalog` `hco` `hgnc` `jogo` `marpolbase` `mbgd` `mco` `mogplus` `oma` `togovar`
- **glycan** — `glycosmos`
- **literature** — `lotus` `pubmed` `pubtator`
- **materials** — `supercon`
- **microbe** — `amrportal` `bacdive` `bh26microbes` `jcm` `mbgd` `mediadive` `nbrc` `rikenbrc_jcm`
- **model organism** — `rikenbrc_mouse` `rikenbrc_plant`
- **ontology** — `chebi` `go` `hco` `lipidmaps` `mco` `mesh` `mondo` `nando` `ontology` `swisslipids`
- **pathway** — `reactome` `wikipathways`
- **physics** — `supercon`
- **protein** — `bmrb` `brenda` `glycosmos` `jpostdb` `oma` `pdb` `tismed` `uniprot`
- **reaction** — `brenda` `rhea`
- **sequence** — `ddbj` `ensembl`
- **structure** — `bmrb` `pdb`
- **taxonomy** — `bgee` `lotus` `taxonomy`
- **variant** — `cellosaurus` `clinvar` `gwascatalog` `jogo` `mogplus` `togovar`

**What each holds** (alphabetical):

- **amrportal** — bacterial antimicrobial-resistance surveillance
- **bacdive** — bacterial/archaeal strain metadata
- **bgee** — gene expression across animal tissues
- **bh26microbes** — KEGG Orthology assignments for microbial genomes (experimental)
- **bmrb** — biomolecular NMR data
- **brenda** — enzyme data by EC number
- **cellosaurus** — cell lines across species: lineage, STR, mutations, misidentification
- **chebi** — chemical entity ontology: classes, formulas, roles
- **chembl** — bioactive molecules, bioactivities (IC50/Ki), targets, mechanisms
- **clinvar** — clinical significance of human variants
- **ddbj** — nucleotide sequence records (INSDC)
- **ensembl** — genome annotation: genes, transcripts, proteins
- **fantabio** — human/mouse promoters and enhancers
- **glycosmos** — glycans, glycoproteins, glycogenes
- **go** — Gene Ontology terms
- **gwascatalog** — GWAS SNP-trait associations
- **hco** — human chromosome bands
- **hgnc** — approved human gene symbols, cross-references
- **idsm** — chemical structure search (substructure, similarity)
- **jcm** — JCM microbial strain catalogue (RDF Portal copy)
- **jogo** — phased human gene haplotypes
- **jpostdb** — mass-spectrometry proteomics datasets
- **lipidmaps** — LIPID MAPS lipid structures, 8-category classification
- **lotus** — natural products and their source organisms
- **marpolbase** — Marchantia polymorpha genome annotation
- **massbank** — reference MS/MS spectra of small molecules
- **mbgd** — microbial genome orthologs
- **mco** — mouse chromosomes
- **medgen** — clinical concepts with disease-gene links
- **mediadive** — microbial growth-media recipes
- **mesh** — MeSH thesaurus: descriptor tree, supplementary chemicals
- **mogplus** — mouse strain genome variants
- **mondo** — disease ontology with cross-references
- **nando** — Japanese intractable-disease ontology
- **nbrc** — NITE microbial strain catalogue
- **ncbigene** — gene records for all organisms
- **oma** — orthologs and orthologous groups
- **ontology** — other ontologies (HP, UBERON, CL, SO, EFO, ...)
- **pdb** — 3D macromolecular structures
- **pubcasefinder** — rare diseases linked to HPO phenotypes
- **pubchem** — chemical compounds, descriptors, bioassay results, drug roles
- **pubmed** — biomedical literature citations, MeSH indexing
- **pubtator** — text-mined gene/disease/variant mentions in PubMed
- **reactome** — curated pathways and reactions
- **rhea** — biochemical reactions with ChEBI participants, EC
- **riken_pmm** — plant metabolomics study metadata
- **rikenbrc_cell** — RIKEN BRC cell line catalogue
- **rikenbrc_dnabank** — RIKEN BRC DNA material catalogue
- **rikenbrc_jcm** — JCM microbial strain catalogue (current, at RIKEN BRC)
- **rikenbrc_mouse** — RIKEN BRC mouse strain catalogue
- **rikenbrc_plant** — RIKEN BRC plant resource catalogue
- **supercon** — superconducting materials (not biology)
- **swisslipids** — curated lipids, 6-level hierarchy, fatty-acid sn-positions
- **taxonomy** — NCBI taxonomy tree
- **tismed** — tissue-specific human genes and proteins
- **togovar** — human genome variants, frequencies, consequences
- **uniprot** — proteins: sequence, function, GO, variants, disease
- **wikipathways** — community-curated pathway diagrams

**Not an RDF Portal database — KEGG.** `database="kegg"` is invalid on `run_sparql` and `get_MIE_file`: KEGG has no SPARQL endpoint and no MIE. The `kegg_*` tools exist only on a local stdio server whose operator enabled them. **If no `kegg_*` tool is listed, KEGG is unavailable in this session**; `reactome` and `rhea` cover pathways over SPARQL. The absence is a licensing decision of the deployment, not an error, and nothing the user does in this session changes it. When the tools ARE present, this guide carries a KEGG section with the details.

