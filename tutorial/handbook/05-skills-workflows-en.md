# 05. Workflows with Skills

## MCP and skills are not the same thing

The MCP we have dealt with so far is **"capability"** — what can be done. Look something up in UniProt, send a SPARQL query, convert an ID.

**A skill** is **"methodology"** — by what procedure, in what order.

Two people can hold the same tools, and the quality of what they get out still depends on whether there is a written procedure. We saw exactly this in [Chapter 4](04-advanced-queries-en.md). Using the same set of tools, the vague question answered in 12 seconds without touching a database, while the specified question found its own error. **A skill is that difference, packaged so it can be reproduced.**

```
MCP  = the toolbox (what can be done)
Skill = the written procedure (how to use it, in what order, what to verify)
```

Think of a skill as what saves you from writing out by hand, every single time, the things Chapters 6 and 7 of this tutorial ask of you.

---

## The four skills

The TogoMCP server provides the following skills (it calls them *workflows*).

> **Where to get them:** nowhere — they come with the connection. Any client connected to TogoMCP (Claude, ChatGPT, Gemini, …) can use them with no installation. The copy on the server is always the current one, so a fix reaches you without doing anything. How they reach the model depends on the client (see "How skills reach your client" later in this chapter). **Only Claude users whose skill list does not show them need one step.**

### research-article-analysis — test the premises a paper's conclusion rests on

**What it does:** hand it a paper, and it first reconstructs the argument (observation → inference → conclusion), picks the **3 to 7 premises the conclusion depends on most**, and checks them against databases one by one.

Databases cannot confirm a paper's **new observations**: they are not in there yet. What can be checked is the **already-known premises** that carry the argument from observation to conclusion: "this enzyme catalyses this reaction", "this variant is classified as pathogenic", "this drug inhibits this target".

**The procedure depends on the type of claim**, because the databases to look in, the criterion for a match or a mismatch, and the easy mistakes all differ by type.

| Type of claim | Example | Main databases |
|---|---|---|
| **Biochemistry** | Enzyme E converts compound A to B; protein P acts in pathway W | ChEBI, Rhea, UniProt, GO, Reactome |
| **Gene or variant and disease** | Mutations in gene G cause disease D; this variant is pathogenic / rare | ClinVar, UniProt, PubCaseFinder, TogoVar, GWAS Catalog, MONDO, NANDO |
| **Drug and target** | Drug M inhibits target T, with potency X | ChEMBL, PubChem, ChEBI |
| **Anything else** | Expression, 3D structure, orthology, microbial traits, glycans, … | One to three, chosen by a general procedure |

**Why it works:** because it always takes these three steps.

1. **The criterion is written before the query that decides it.** What result would support the premise, what would contradict it, and how to read no result at all are fixed first. A criterion written after seeing the result tends to fit the result
2. **"Not found" is not counted as a refutation.** A missing record is not a mark against the paper. The skill works through the possible reasons in order: a faulty query, a fact that belongs in another database, curation lag, and so on
3. **It asks where a supporting record came from.** If the database record was **curated from the very paper you are checking**, it confirms nothing

Each premise gets one of these verdicts. **The paper as a whole gets no score.**

| Verdict | Meaning |
|---|---|
| **SUPPORTED** | The result meets the "supported" criterion written beforehand |
| **PARTIAL** | It supports a weaker or more general statement |
| **CONTRADICTED** | It meets the "contradicted" criterion, and a false mismatch has been ruled out |
| **SILENT** | A correct query found no record either way |
| **NOT CHECKABLE** | No database here holds this kind of fact, the level of detail does not match, or the source was unreachable |

> **An example of a false mismatch:** look up "cholic acid" (CHEBI:16359) in Rhea and you find no reactions at all. Rhea records compounds in the form that dominates at pH 7.3, so the reactions are attached to "cholate" (CHEBI:29747). **That is a difference of name and form, not an error in the paper.** The procedure for each type collects cases like this one.

**When to use it:** peer review, background work before attempting a replication, checking a paper you are about to cite, fact-checking your own manuscript.

```
Check the premises this paper's conclusion depends on against the databases.
(attach the PDF, or give the DOI / PMID)
```

**Attach the full-text PDF if you can.** With only a DOI or PMID, the model may be able to read just the abstract, and many premises appear only in the body (if it worked from the abstract alone, the report says so).

**What it does not look at:** methods, statistics and controls are outside this check. "Supported" means that the premise agrees with existing knowledge, **not that the experiment was done well.**

### disease-analysis — map a disease across scales

**What it does:** takes a single disease and describes it at each level — **molecule → pathway → cell → tissue → clinical → treatment**. It combines TogoID, OLS4 and PubMed on top of TogoMCP.

**Why it works:** information about a disease is scattered across a different database at every level. Molecular defects in UniProt, pathways in Reactome, phenotypes in HP, disease concepts in MONDO/MeSH, treatments in ChEMBL. Joining them by hand is **half a day's work**.

**When to use it:** getting a grip on an unfamiliar disease quickly, early scoping for a research plan, understanding the field a collaborator works in.

```
Analyze the pathophysiology of Fabry disease across scales, from the molecular level to the clinical symptoms.
```

### PRISM — take the intersection of several conditions

**What it does:** finds entities that are "both A and B". The name is the initials of **P**redicate-defined, **R**eproducible, **I**dentifier-bridged, **S**et-intersection **M**ining.

- "targets associated with disease X that are also druggable"
- "genes involved in pathway P that are also modulated by an existing drug"
- "compounds associated with phenotype Q that are also substrates of enzyme A"

**Why it works, and the most important point:** PRISM **forces each condition (each axis) to be defined as a reproducible predicate**. It expands along the ontology hierarchy, triangulates across multiple sources of evidence, takes the intersection on stable IDs, and **leaves behind a provenance ledger**.

This is the machinery for doing the four verification steps of [Chapter 7](07-verification-en.md) automatically, with nothing missed.

> The skill's own description contains a line like this —
> **"If you catch yourself about to list candidate genes from memory, stop and use PRISM."**
>
> That is the failure demo of [Chapter 4](04-advanced-queries-en.md), precisely.

**When to use it:** drug repositioning, drug-target identification, any question of the form "what do these two sets have in common?"

```
Use PRISM to find genes associated with [DISEASE] that are also modulated by an existing approved drug.
```

Applications with a track record include lipid transport in age-related macular degeneration, and the analysis of Pompe disease.

### query-provenance — record the queries behind your conclusions, packaged for a paper

**What it does:** for each conclusion of an investigation, it records the tool calls that support it (SPARQL, `search_*`, TogoID, NCBI, TogoVar) **exactly as they were sent**, runs them again to confirm they return the same results, and packages everything as three files for a paper.

```
ledger.yaml     the query ledger: calls and their arguments, what was observed, the re-run check
PROVENANCE.md   the version for people: per claim, the full text of the supporting queries,
                the check result, and how to re-run them
METHODS.md      a draft Methods paragraph; every number in it comes from the ledger
```

**Why it works:** **a prompt is not a record.** Ask the same question twice and an LLM does not take the same path ([Chapter 7](07-verification-en.md)). What can be reproduced is the **tool call itself**, arguments included. This skill copies those calls without summarizing or rewriting them. The check re-runs each call **with the arguments copied from the ledger**, not from the original call in the conversation, so a copying slip is caught there too. It also does not make up what it cannot see (the server version, result hashes): it leaves those blank, and the re-run script below fills them in.

**When to use it:** whenever results go into a paper, a report or a talk. It is the machinery for doing "keep the query" and "record the date and the endpoint" from [Chapter 7](07-verification-en.md) without the manual work.

**Say it at the start.** Announce it at the **beginning** of the investigation and each call is written into the ledger as it is made. Asking afterwards also works, but in a long conversation the full text of the early queries may already have dropped out of the context; those are then recorded as "unrecoverable".

```
I will use the results of this investigation in a paper, so record the queries as you go.
(then ask your question as usual)
```

Choosing **Record this investigation for a paper** (`record_for_paper`) from your client's prompt menu does the same (in Claude Code: `/togomcp:record_for_paper`). Where TogoMCP's skills are not in the skill list, the server's guidance does not reach the model at first, so **this skill does not start unless you ask**: add the sentence above, or use the prompt. If the prompt is not in the menu, disconnect and reconnect TogoMCP (clients keep the prompt list from when they first connected).

**Readers can re-run the ledger themselves.** The re-run script sends the SPARQL straight to the endpoints, not through TogoMCP, so it keeps working if TogoMCP changes or goes away.

```bash
uv run https://raw.githubusercontent.com/dbcls/togomcp/v2.29.0/scripts/togomcp_reproduce.py ledger.yaml
```

If your client loaded this skill through the skills extension (below), it may ask you to confirm before running the script. That is expected: the skill includes code and suggests running it, and clients are asked to put such skills behind an approval step.

> This is not PRISM's "provenance ledger". PRISM's is a per-member evidence table for one intersection. **The two combine**: "Use PRISM to find …, and record the queries with query-provenance."

---

## How skills reach your client

The four skills are **the same files** on every route. What differs is when the model learns they exist.

| Route | Clients | When the model learns about the skills |
|---|---|---|
| **The `get_workflow` tool** | Everything that connects to TogoMCP | When it reads the Usage Guide (the guide lists them) |
| **MCP's skills extension** | Clients that support it (Claude Code, Claude on Pro and above, …) | On connection; they appear in the skill list as e.g. `togomcp:prism` |
| **A skill you upload yourself** | Claude, where the extension route is not available | From the first message |

The **skills extension** is how an MCP server hands out skills separately from its tools (supported since TogoMCP 2.34.0, November 2026). In a client that supports it, the four skills appear in its own skill list and start on their own when a question fits. In Claude Code, as of 2026-12, connecting to TogoMCP is enough for them to appear there; a local copy is no longer needed.

The list also has one more, small skill: **`togomcp-start`**. It holds no analysis. It only says: use TogoMCP for life-science questions, and read the Usage Guide first.

> 📖 **About skill approval:** a client that supports the skills extension remembers which version of a skill you approved by a fingerprint (digest) computed from its contents. When TogoMCP fixes a skill, the fingerprint changes, so **you may be asked to approve the skill again.** That is expected.

### Claude (web, desktop): upload `togomcp-start` if the skills are not listed

Claude on the web, desktop and mobile now loads skills served by a connector too (Pro and above, per Anthropic's docs). There are conditions: they are **not** loaded on the Free plan, in the layout where the message box offers a choice between Chat and Cowork, in Team/Enterprise organizations that have skills turned off, or with most "Auto" model selections. A new skill can also take up to a day to appear.

**How to check:** type "/" in the message box, or open your skill list, and look for names like `togomcp:prism`.

- **They are there** → nothing to do
- **They are not** → upload `togomcp-start` as below. Where the skills are not listed, the server's guidance does not reach the model until a TogoMCP tool has been loaded once, so **a life-science question may be answered without TogoMCP at all** (seen on Claude Desktop in 2026-11). A skill you upload yourself has its description reach the model from the first message

**To upload:**

1. First, turn on **Create and edit files (code execution)** under Settings → Capabilities (skills need it; on Team/Enterprise an organization admin turns it on)
2. Open https://github.com/dbcls/togomcp/releases/latest and download the attached **`togomcp-start.skill`** (it is a zip file)
3. Upload it. Where depends on the layout
   - Newer layout, with **Plugins** in the sidebar: **Plugins → Add → Upload plugin**
   - Layout with **Customize** in the sidebar: **Customize → Skills → "+" → Create skill → Upload a skill**
   - If `.skill` is not accepted, rename the file to `.zip` and upload that

From then on, life-science questions go to TogoMCP and the Usage Guide is read first. The four workflows still come from the server, so they stay current. An uploaded skill belongs to your account, so it also appears in Claude Code under the same account.

> The same page also has `.skill` files for the four workflows. **`togomcp-start` alone is usually enough** (the workflows are fetched from the server). Uploading the workflows too makes them more likely to start on their own when a question fits, but an uploaded copy is frozen and fixes made on the server no longer reach it; re-upload them after each TogoMCP update if you do.

### A note on ChatGPT

As of 2026-12 ChatGPT does not support MCP's skills extension, so the skills are used through `get_workflow`. ChatGPT keeps the tool list it saw when the connector was added. If `get_workflow` is missing from it, use **Refresh** on the plugin to fetch it again (see Chapter 1).

---

<!-- workshop-only -->## How skills are handled in the workshop

**Skills are introduced only, in this workshop.** We will not install them on the spot.

- Live, we will **run exactly one of them to completion** (`research-article-analysis` is recommended — the input is a single paper, which is easy to follow, and the output is a verdict per premise, which is easy to read)
- For the rest, **complete outputs produced in advance** are handed out as materials
- Anyone who wants to try them can just ask the connected TogoMCP (Claude users whose skill list does not show them: upload `togomcp-start` first)<!-- /workshop-only --><!-- public-only -->## To try them

You do not need to install anything: just ask, naming the skill if you want to be sure it is used (for example, "Use the research-article-analysis workflow to …"). `disease-analysis` also uses the OLS4 and PubMed MCP servers (Chapter 1), so connect those for it. **If you are trying one first, we recommend `research-article-analysis`** — the input is a single paper, which is easy to follow, and the output is a verdict per premise, which makes it easy to read what happened.

Hand it a paper from your own field, and see **how far the premises behind its conclusion can be backed up by databases**. You will see the verification discipline of Chapter 7 automated as it stands.<!-- /public-only -->

---

## Deciding whether to use a skill

| Situation | Recommendation |
|---|---|
| A one-off, simple query | No skill needed. The templates in Chapter 6 are enough |
| The same kind of work, repeated | **Use a skill.** The variation in procedure disappears |
| Results going into a paper | **Use query-provenance.** The queries are recorded, re-run to confirm, and a draft Methods paragraph comes out |
| You want to share or review the procedure itself | **Use a skill.** The procedure exists as a file |
| Exploring, feeling your way | A skill can get in the way. Ask plainly |

The essential value of a skill is that **the same procedure is followed even when you are tired, even when you are in a hurry**. As the failure demo in Chapter 4 showed, skipping the procedure gets you an answer in 12 seconds. And nothing on the screen tells you that anything was skipped.

---

## Writing your own skill

A skill is a Markdown file. In `SKILL.md` you write when to use it (`description`), and by what procedure the work is to be done.

If your lab has procedures of its own — "in our analyses we always hit these three DBs and tabulate them in this format" — you can make that a skill. The existing skills in the TogoMCP repository serve as worked examples.

---

Next → [06. How to Ask a Good Question](06-good-questions-en.md)
