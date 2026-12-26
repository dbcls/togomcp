# Claim types

Each type gives: what counts as a claim of this type, where to look, how to write the
criterion, how to trace the source, and the false mismatches that look like
contradictions.

`mie:<database>/<example>` names an example in that database's MIE file. Get it with
`get_MIE_file(database="<database>")` and find the `examples` entry with that `id`.

Types: [1. Biochemistry](#1-biochemistry) · [2. Gene or variant and disease](#2-gene-or-variant-and-disease) · [3. Drug and target](#3-drug-and-target) · [General procedure for everything else](#general-procedure-for-everything-else)

---

## 1. Biochemistry

**Claims:** compound X has this structure; enzyme E converts A to B; protein P has
function F; P acts in pathway W; P activates or inhibits a step.

| Premise | Look in | Start from |
|---|---|---|
| Compound identity, formula, mass | `chebi` | `mie:chebi/entity_properties` |
| Compound has a role or belongs to a class | `chebi` | `mie:chebi/enum_has_role`, `mie:chebi/enum_subclass_hierarchy` |
| Reaction A → B exists | `rhea` | `mie:rhea/compound_participant`, `mie:rhea/reaction_lookup` |
| Enzyme E catalyses that reaction | `rhea` + `uniprot` | `mie:rhea/xdb_uniprot_direct`, then by EC: `mie:rhea/xdb_uniprot` |
| Protein function | `uniprot` | `mie:uniprot/function_text`, `mie:uniprot/go_label_pin` |
| What a GO term means | `go` | `mie:go/term_by_iri`, `mie:go/term_parents` |
| Protein is in a pathway | `reactome` | `mie:reactome/protein_pathway_list` |
| Protein activates or inhibits a step | `reactome` | `mie:reactome/signed_regulation` |

**Criterion.** Name both the compounds and the enzyme. "Rhea has a reaction with B"
is weaker than "a reaction with A on one side and B on the other is annotated to E".
A GO term supports the function that its definition states, not the one its label
suggests to you.

- *Supported if:* an Approved Rhea reaction has A and B on opposite sides and a
  reviewed UniProt entry for E, in the right species, is annotated with it.
- *Contradicted if:* E is annotated with a different reaction on the same substrate,
  or the structure or formula differs once charge is accounted for.
- *Silent if:* the reaction exists with no link to E, or is absent.

**Source.** Rhea: `rhea:citation`. Reactome: `bp:PublicationXref`. UniProt: function
text cites PMIDs inline; other annotations need the statement path [below](#tracing-a-uniprot-annotation).
Rhea, UniProt and Reactome share curation: UniProt records catalytic activity *as*
Rhea reactions, so those two agreeing is one source, not two.

**False mismatches**

- **One name is not the class.** Checking a few named compounds does not show that a
  group is absent. ChEBI has 17 tetrahydroxy cholanic acids and related entries that a
  search for the usual bile acid names misses. Search the class or the label pattern.
- **Charge form.** Rhea uses the form that dominates at pH 7.3. Papers name the
  neutral acid. Cholic acid (CHEBI:16359) is in 0 Rhea reactions; cholate
  (CHEBI:29747) is in 28. Convert first with `mie:chebi/conjugate_acid_base`. The
  formula then differs by H, which is not a contradiction.
- **Direction.** A Rhea master reaction has no direction. The order of the sides is not
  evidence about which way it runs in the cell.
- **Do not reach a protein's reaction through its GO term.** A GO molecular-function term
  carries a Rhea cross-reference, but it is the reaction of the *class*, not of your
  protein. `GO:0015385` sodium:proton antiporter activity points at RHEA:29251, which is
  1 Na⁺ : 2 H⁺; the reaction UniProt actually assigns to NHE1 (P19634, P26431) is the
  electroneutral RHEA:29419, 1:1. Both are real reactions and neither query errors, so a
  paper whose argument turns on the stoichiometry can be "confirmed" with the wrong one.
  Go protein → `up:catalyticActivity` → `up:catalyzedReaction` instead
  (`mie:rhea/xdb_uniprot_direct`), and read the coefficients off the reaction you land on.
- **No Rhea link on an enzyme.** Enzymes acting on polymers or on broad substrate
  classes may carry only an EC number. Human GAA (P10253) has EC 3.2.1.20 and no Rhea
  reaction. Joining Rhea on that missing value returned 74,232 unrelated rows.
- **"Activation" in Reactome** is of a *reaction*. A protein that activates the
  ubiquitination of a target lowers that target's level.
- **Slow UniProt query.** With a known accession, do not add `up:reviewed` as a plain
  triple; the MIE's `reviewed_filter` note gives the safe form.

---

## 2. Gene or variant and disease

**Claims:** gene G causes or is associated with disease D; variant V is pathogenic; V
is rare or common in a population; a locus is associated with a trait.

Decide first which statement the paper makes. They need different evidence:

| Premise | Look in | Start from |
|---|---|---|
| G is an established cause of D (Mendelian) | `uniprot`, `pubcasefinder` | `mie:uniprot/disease_variants`, `mie:pubcasefinder/gene_to_diseases` |
| V has this clinical significance | `clinvar` | `mie:clinvar/rs_lookup`, `mie:clinvar/variant_lookup` |
| V is somatic / oncogenic | `clinvar` | `mie:clinvar/oncogenicity_kras` |
| Pathogenic variants are found in G | `clinvar` | `mie:clinvar/sig_by_gene` |
| V lowers or abolishes protein activity | `uniprot` | `mie:uniprot/disease_variants`, adding `rdfs:comment` |
| V1 and V2 are on the same chromosome | `jogo` | `mie:jogo/variant_carriers_by_population` |
| V has this effect on the transcript | `togovar` | `mie:togovar/rsid_consequence`, `mie:togovar/variant_hgvsc` |
| V is rare / common in population P | TogoVar REST | `togovar_search_variant` |
| Locus is associated with a common trait | `gwascatalog` | `mie:gwascatalog/snp_associations_by_rsid`, `mie:gwascatalog/enum_traits_for_gene` |
| Which disease is meant | `mondo`, `nando` (Japanese designated diseases) | `mie:mondo/disease_lookup`, `mie:nando/xdb_mondo` |

**Criterion.** Fix three things before the query: the **allele** (HGVS, not only an rs
number), the **disease** (a MONDO ID, and whether subtypes count), and the **strength**
(association, risk factor, cause).

- *Supported if:* the ClinVar record for *this allele* gives the claimed significance
  for *this disease*. Report `cvo:review_status` with it. "Reviewed by expert panel"
  and "criteria provided, single submitter" are not the same evidence. The examples
  return the variant's overall classification. When the disease matters,
  `togovar_search_variant` gives the classification per condition. The RDF copy can lag
  behind ClinVar itself: if the two differ, report both, with dates.
- *Contradicted if:* the same allele is classified Benign / Likely benign for the same
  disease, or its population frequency is too high for the claimed inheritance.
- *PARTIAL, not contradicted:* "Conflicting classifications" and "Uncertain
  significance". Neither says the variant is harmless.

A GWAS association supports "associated with", never "causes", and it names a mapped
gene, not a proven one.

**Source.** UniProt variants: the statement path [below](#tracing-a-uniprot-annotation).
ClinVar: `cvo:germline_classification` → `dct:references` → a node with
`dct:source "PubMed"` and the PMID in `dct:identifier`. PubCaseFinder: `dcterms:source` names the
input file (Orphanet, GenCC, OMIM). GWAS Catalog: the study's publication
(`mie:gwascatalog/study_by_accession`). TogoVar embeds a copy of ClinVar, so the two
agreeing is one source.

**False mismatches**

- **One rs number, several alleles.** rs386834236 matches two ClinVar records in *GAA*:
  c.-32-13T>G is Pathogenic (expert panel) and c.-32-13T>C is Uncertain significance.
  Match on the HGVS name in the label.
- **Disease granularity.** UniProt links *GAA* to infantile-onset and late-onset Pompe
  disease separately; MONDO has "glycogen storage disease II" (MONDO:0009290); NANDO
  has three entries for it, one of them only a close match. A subtype supports a claim
  about the parent, but a record for the parent does not settle a claim about a subtype.
- **Protein numbering.** Older papers may count residues from the mature protein or
  use another transcript. Compare HGVS on a named transcript.
- **One empty database.** MedGen has no gene link for Pompe disease, although UniProt,
  ClinVar and PubCaseFinder all connect it to *GAA*. Absence in one source is SILENT;
  try a second before you write a verdict.

---

## 3. Drug and target

**Claims:** drug M inhibits target T; with potency X; selectively over T2; is approved
or tested for disease D.

| Premise | Look in | Start from |
|---|---|---|
| Which molecule / target is meant | `chembl` | `mie:chembl/molecule_name_resolve`, `mie:chembl/name_resolve` |
| M acts on T by mechanism K | `chembl` | `mie:chembl/moa_target_types` |
| Potency of M on T | `chembl` | `mie:chembl/target_activities` |
| M is used or tested for D | `chembl` | `mie:chembl/disease_drugs` |
| M's structure | `chembl`, `chebi` | `mie:chembl/molecule_structure`, `mie:chebi/entity_properties` |
| Assay data outside ChEMBL | `pubchem` | `mie:pubchem/compound_targets` |

**Criterion.** Fix the target's species: most assays use the human protein, so they
support a mouse argument only by analogy (PARTIAL). A curated mechanism and a measured
activity are different claims. "M is
a T inhibitor" needs a mechanism record, or several activities in a range you name in
advance. For a potency claim, set the tolerance first: values for one pair often
differ tenfold between assays.

- *Supported if:* a mechanism record links M (or its salt) to T with the claimed
  action; for potency, comparable assays fall within the stated range.
- *Contradicted if:* the recorded action is the opposite, or comparable assays
  (same measure, same form of the target) consistently fall outside the range.
- *Silent if:* there is no mechanism and no activity for the pair. "Not tested" is not
  "inactive".

A selectivity claim needs data on **both** targets, ideally from the same assay series.

**Source.** ChEMBL activities link to a document with `bibo:pmid`
(`cco:hasDocument`). Compare it with the paper's own PMID, since ChEMBL extracts data
from the papers people check. Most PubChem bioassays come from ChEMBL. If the assay has
an `rdfs:seeAlso` link to a ChEMBL assay, it is the same source, not a second one.

**False mismatches**

- **Salt and parent.** Imatinib (CHEMBL941) is recorded at phase 3 for chronic myeloid
  leukemia; imatinib mesylate (CHEMBL1642) at phase 4. Check the parent and its child
  forms before calling a drug unapproved.
- **Several target entities for one protein.** Mechanisms for ABL1 are split between
  "Tyrosine-protein kinase ABL1" and "Bcr/Abl fusion protein". Go through the UniProt
  accession and accept every target type.
- **Pooled assays.** Imatinib–ABL1 has 91 IC50 values from 19.9 nM to 100 µM, because
  the target entry pools mutants (about half of them), phosphorylation states and
  constructs. Read the
  assay descriptions and compare like with like. Never quote the minimum or the mean of
  a pooled set.
- **Units and censoring.** Filter on units, and keep the relation: ">10000 nM" is a
  limit, not a value.
- **IC50 is not Kd or Ki.** They do not have to agree.

---

## Tracing a UniProt annotation

The attribution is not on the annotation. It is on a statement *about* it, and asking the
annotation directly returns nothing, without an error. The path is: `?st rdf:object
?annot ; up:attribution/up:source ?citation`, then `?citation skos:exactMatch ?pubmed` in
the graph `http://sparql.uniprot.org/citations`. For a catalysed reaction, use the node
that `up:catalyticActivity` points to in place of `?annot`. Function text has no such
statement; read the PMIDs in the text. This path returns only annotations with a citation.
Read `up:evidence` on the attribution too: ECO:0000250 means "by similarity", inferred from
another protein, usually in another species.

---

## General procedure for everything else

For expression, structure, orthology, microbial traits, glycans, or any claim the types
above do not cover:

1. **State the claim as subject, relation, object, conditions** (species, tissue,
   strain, method). If a condition is missing in the paper, that is a finding.
2. **Pick one to three databases** from the catalog in `TogoMCP_Usage_Guide`, by the
   kind of fact and not by the entity's name. Starting points, which have not been
   worked through like the types above:

   | Claim about | Consider |
   |---|---|
   | Expression in a tissue | `bgee`, `tismed` — [worked below](#expression-in-a-tissue) |
   | 3D structure, bound ligand | `pdb`, `bmrb` |
   | Orthology, conservation | `oma`, `mbgd` (microbes) |
   | Microbial traits, culture conditions | `bacdive`, `mediadive`, `nbrc`, `jcm` |
   | Glycans, glycoproteins | `glycosmos` |
   | Lipids | `swisslipids`, `lipidmaps` |
   | Cell line identity | `cellosaurus` |
   | Antimicrobial resistance | `amrportal` |

3. **Read the MIE** and check that the database holds this kind of fact at the needed
   detail. If it does not, the verdict is NOT CHECKABLE, not SILENT.
4. **Write the criterion** (step 3 of the workflow). State what the database would show
   if the claim were false. Many databases record only positives, so they can support a
   claim but not refute it.
5. **List what could differ without a real conflict**: species, isoform, strain name,
   ID version, threshold, method. Check these before writing CONTRADICTED.
6. **Bridge IDs on stable accessions.** If the databases are on different endpoints, use
   `togoid_convertId`, and check whether one input ID maps to several.
7. **Trace the source** if the MIE shows a citation or evidence field.

In the report, say that the premise was checked with the general procedure.

### Expression in a tissue

The commonest claim to reach this procedure, and the one whose false mismatches have
actually fired, so it is written out here.

A paper's expression premise is usually about a **cell type** and often about
**protein** ("SGLT2 is not expressed in cardiomyocytes"). Bgee answers a different
question: a **presence or absence call per organ**, from transcripts. Both halves of the
gap matter, and together they make a Bgee result almost never decisive for such a premise.

- **Presence calls are liberal.** Human *SLC5A2*, a kidney-restricted transporter, carries
  21 presence calls in `heart` against 19 in `kidney`. Worse, all nine *SLC9A* paralogs
  have heart presence calls, *SLC9A4* included, whose expression is essentially
  stomach-restricted. Run that paralog or negative-control check before reading anything
  into a presence call: if a gene you know is absent is also "present", the call set
  cannot carry your premise.
- **Whole organ includes the vasculature.** A heart call covers endothelium and blood
  vessels — frequently the very compartment a cardiomyocyte claim excludes.
- **Absence calls are a separate class**, `genex:AbsenceExpression`, and a query for
  expression silently omits them. Count both, and report both.
- **`genex:hasExpressionLevel` is not comparable across genes.** It is a rank, and
  *SLC5A2*'s heart rank came out "stronger" than its kidney rank. Do not grade a call
  set by it. If you had planned to and then dropped it, report the discarded measure
  rather than quietly judging on something else.

So: a Bgee presence call where the paper says "absent" is an apparent conflict, not a
contradiction — the NOT CHECKABLE case in step 5. What would settle such a premise is a
cell-type-resolved or protein-level source, which these databases do not hold; say that
instead of forcing a verdict.

**Source.** Bgee calls carry a confidence level (a CIO IRI) and are aggregated from many
experiments; there is no per-call citation to trace. Mark them *not traceable*.
