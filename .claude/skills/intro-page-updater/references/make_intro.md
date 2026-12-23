# Create an introductory HTML page for TogoMCP
TogoMCP is a comprehensive Model Context Protocol (MCP) server that provides LLM agents with access to a vast ecosystem of life sciences databases through SPARQL queries, RDF data exploration, and ID conversion services. It integrates over 50 major biological and biomedical databases, offering researchers a powerful toolkit for cross-database queries, data integration, and knowledge discovery.

The TogoMCP endpoint is available at https://togomcp.rdfportal.org/mcp.
It is developed by DBCLS.

## Goal
Create an HTML page for researchers in biology and medicine who are not necessarily familiar with bioinformatics, explaining what TogoMCP is and how it can help their research. It should contain the following.
- Summary of TogoMCP
- What's new
- Publications
- Usage examples
- Setup guide
- List of available databases
- List of available tools
- Other MCP Servers
- Related Resources
- Source code

## Summary

## What's new
A short, curated list of the most recent **user-facing** updates (new databases, new/changed tools, capability changes) — the newest ~5, each one line with a date, newest first. A light section immediately after Summary, with a "What's New" menu-tab entry after Summary.

- **GENERATED, not hand-edited.** The `<li>` items live between `<!-- WHATSNEW:START -->` / `<!-- WHATSNEW:END -->` sentinels and are rendered by `scripts/generate_whatsnew.py` from markers in `CHANGELOG.md`. Do not edit the items by hand.
- **Source of truth: `CHANGELOG.md` markers.** Add one HTML-comment marker where the change is recorded (under its release heading, or `[Unreleased]` for non-release news):
  `<!-- whatsnew: 2026-07-24 | one user-facing sentence (may use <code>/<em>/<a>) -->`
  Include only what a *user* would notice; skip internal refactors/tests. Then run `python scripts/generate_whatsnew.py` (it writes the same block into the Japanese entry page, `togomcp-intro-ja.html`). The `whatsnew.yml` CI + `tests/test_whatsnew_in_sync.py` fail if the page is stale.
- End with a "Full changelog →" link to `https://github.com/dbcls/togomcp/blob/main/CHANGELOG.md`.

## Publications
Cite the papers using the references from the top-level `README.md`. The **system paper** comes first — it is the one to cite for TogoMCP itself:

> Kinjo, A. R., Yamamoto, Y., Bustamante-Larriet, S., Labra-Gayo, J.-E., & Fujisawa, T. (2026). TogoMCP: Natural Language Querying of Life-Science Knowledge Graphs via Schema-Guided LLMs and the Model Context Protocol. *Database* **2026**:baag042. https://doi.org/10.1093/database/baag042

The **MIE v3 report** follows, with a short plain-prose note on what it measured (the ablation result behind the MIE format this server now serves):

> Kinjo, A. R., & Yamamoto, Y. (2026). Measure before you rewrite: ablation-driven redesign of LLM-facing RDF schema documentation in TogoMCP. *BioHackrXiv*. https://doi.org/10.37044/osf.io/6v5ra_v1

Link every DOI. Include the authors, year, and journal as shown.

## Style
- Use https://togomcp.rdfportal.org/ as a template.
- Follow the style of DBCLS's default CSS at https://dbcls.rois.ac.jp/style/default.css.
- However, make it readable both on PC and smartphone.
- Put the DBCLS Logo with the link at the page top.
- Mind the contrast! 
- The hero section should show the MCP endpoint URL.
- The hero actions are: **Get Started** (→ `#setup`), **Read the Tutorial** (→ `/tutorial`), **View on GitHub**.

## Tutorial
The tutorial is a self-study handbook served by the server itself, not a third-party page:
`/tutorial` (English) and `/tutorial/ja` (Japanese), routed in `togo_mcp/server.py` from
`togo_mcp/data/docs/tutorial/tutorial-{en,ja}.html`. Because it is same-origin, link it with a
**root-relative** href and **no** `target="_blank"`.

Link it from four places, in decreasing prominence:
- the hero actions (English only — the tutorial itself carries a language toggle);
- the sticky menu tab, after Setup;
- a `.tutorial-cta` banner at the **end** of the Setup section (outside the `.setup-panel` tabs), with
  both languages — this is the highest-value placement, since it catches the reader at the moment they
  have just connected and do not yet know what to do next;
- the footer links row.

Describe it by what the reader gains, not by its table of contents. Do not duplicate the chapter list on
the landing page; the tutorial has its own sidebar.

## Study TogoMCP
Explore the TogoMCP tools to study how they work and the available databases.

## Usage examples
Read the following files that contain example conversations. 
Give the prompt of each session, followed by a summary of the response.
Include the description of the TogoMCP tools used.

- example1.md   (alongside this spec, in the skill's references/)
- example2.md
- example3.md

Each example should be presented in the following form:
```
Example 1.
Prompt: (The prompt provided by the user)
Response: 
(The summary of the process of finding the results)
Tools Used: 
(the list of TogoMCP tools used along the way)
Key Results:
(The summary of findings)
```

## Setup guide
Read the following webpages carefully and write a concise, accurate setup guide for each.
- **Claude** ([custom connectors article](https://support.claude.com/en/articles/11175166-getting-started-with-custom-connectors-using-remote-mcp), [skills article](https://support.claude.com/en/articles/12512180-use-skills-in-claude), [Claude Code MCP](https://code.claude.com/docs/en/mcp)) — `support.claude.com` **is** fetchable (200), but its pages show only "Updated this week"-style dates and **lag the app's menus**. As of 2026-12-22 (menus confirmed by the user on Claude Desktop):
  * Custom connectors work on web, Desktop, Cowork and mobile, on **ALL plans** — Free, Pro, Max, Ultra, Team, Enterprise. Free is capped at one connector. A connector added once reaches every Claude app on the account, Claude Code included.
  * **Method 1 path (new layout): Settings → Plugins → the link at the bottom of the page to find and add more plugins → Add → Add custom connector.** The user called it hard to find, so the page says so. Older layout: Customize (sidebar) → Connectors → + Add → Add custom connector. (The July spec said "not a button at the bottom of the page"; the UI has since moved — always re-check menus with a human.) Then URL → **Continue** → sign-in method **No sign-in** → **Add** (→ **Connect** if shown). Per chat: "+" or "/" → Plugins (older: Connectors).
  * **Team/Enterprise need an owner to add it org-wide FIRST** (Organization settings → Connectors → Add → hover Custom → Web); members then click Connect on the "Custom" entry. Omitting this strands every Team/Enterprise user.
  * **Skill check:** connector-served skills (SEP-2640) load on Pro and above, except in the Chat/Cowork-choice layout, orgs with skills off, and most "Auto" model selections. Tell users to type "/" and look for `togomcp:…`; only if absent, upload `togomcp-start.skill` (needs Settings → Capabilities → Create and edit files; new layout Plugins → Add → Upload plugin, older Customize → Skills → + → Upload a skill; the docs mention only ZIP, so say "rename to .zip if .skill is refused"). Do not tell every Desktop user to upload it.
  * **Claude Code** is Method 2 (`claude mcp add --scope user --transport http …`; skills from v2.1.332; prompt `/togomcp:record_for_paper`).
  * `claude_desktop_config.json` + `npx mcp-remote` is a **community bridge, not an Anthropic-documented path** (Anthropic's help routes remote servers through custom connectors; Settings → Developer now shows only status/logs, so give the file path, not "Edit Config"). Keep it last, as a last resort.
- [ChatGPT](https://help.openai.com/en/articles/12584461-connecting-custom-mcp-servers-in-chatgpt) — **this help-center article is the canonical source for plan eligibility**. It was Cloudflare-blocked (403) in 2026-07 but fetched fine with a browser User-Agent on 2026-12-22; if it 403s, a human opens it — never switch to a fetchable-but-wrong source. As of 2026-12-22 (article "Updated 5 days ago"):
  * Route: **Plugins (chatgpt.com/plugins) → + → Add custom MCP server** → name, URL under Connection, **No authentication** → tick the risk warning → **Create as a plugin** → review tools → **Install**. **Developer mode no longer needs enabling first.** Use in chat with `@`. Web only, no mobile.
  * Eligibility: the article names only **Business and Enterprise/Edu**. Plus/Pro availability is not stated and appears to vary by account — say so and tell users to check for "Add custom MCP server". The old "Pro read/fetch only", "Plus none" and "Pro sign-ups paused" statements are gone (Pro reopened 2026-09-29).
  * Stale tool list: a **Refresh** button now exists (chatgpt.com/plugins → TogoMCP → Refresh); legacy Enterprise/Edu apps: Admin Console → Plugins → Manage Legacy Apps → Enabled → ••• → **Tool control** → Refresh. "Delete and recreate" is no longer needed.
  * ChatGPT respects `readOnlyHint`; all 33 TogoMCP tools declare it (re-count on tool changes). No SEP-2640 skills support found; skills arrive via `get_workflow`.
  * `developers.openai.com/api/docs/guides/developer-mode` (now "Add custom MCP server") carries no plan list — do not use it for eligibility.
- **Antigravity CLI** ([config docs](https://antigravity.google/docs/mcp)) — the tab formerly labelled "Gemini CLI". **Gemini CLI was retired 2026-06-18** for the free tier, Google AI Pro, Ultra and Google One, replaced by Antigravity CLI (official announcement: [Google Developers Blog](https://developers.googleblog.com/an-important-update-transitioning-gemini-cli-to-antigravity-cli/), [repo discussion #27274](https://github.com/google-gemini/gemini-cli/discussions/27274)). Gemini CLI survives only for Gemini Code Assist Standard/Enterprise, Google Cloud access, and paid Gemini API keys — so the Antigravity config is the primary one and Gemini CLI is the footnote, not the reverse.

  The two are **not** interchangeable, and getting it wrong fails silently:

  | | Antigravity | Gemini CLI (legacy) |
  |---|---|---|
  | file | `~/.gemini/config/mcp_config.json` (or `.agents/mcp_config.json` per project) | `~/.gemini/settings.json` |
  | key | `serverUrl` | `httpUrl` |

  Antigravity's docs said in 2026-07 that "legacy fields like `url` or `httpUrl` are not supported"; a 2026-12 reading suggested `url` is accepted again. Unverified, so the page names only `serverUrl`. Either way TogoMCP is **Streamable HTTP, not SSE** (`url` means SSE in Gemini CLI). Since 2026-12 the CLI also has `agy mcp add --type http togomcp <url>`, which the page offers as the simplest route.

  **Link only to first-party docs**: `antigravity.google/docs/mcp` and `google-gemini.github.io/gemini-cli/docs/`. The page previously linked `geminicli.com`, which is one of several unofficial mirrors (`gemini-cli.xyz`, `geminicli.cloud`, `geminicli.work`) — they return 200 and look official, which is exactly the hazard. A mirror kept serving Gemini CLI instructions six weeks after the product was retired.

- **Muse (Meta)** ([How Muse works with Connectors](https://www.meta.com/help/artificial-intelligence/1687253048996149/), fetchable 200) — added 2026-12-22. Meta's help documents only **asking Muse in a chat** to create a custom connector for a service not in the Connector list; built-in connectors are under menu (≡) → Connectors. **The user confirmed on 2026-12-22 (Muse desktop app, Japanese UI) that Settings → Connectors (Available / Linked tabs) has no URL field** — third-party guides (anythingmcp, crosswalk, sprites) that describe one are wrong, so the page shows the chat prompt only. Muse is available in Japan (same check). The chat route connected to TogoMCP on 2026-12-22, and the resulting custom connector does NOT appear under the Linked tab — the page says so, so users do not rebuild it. Keep: Meta does not review custom connectors; no credentials are needed for TogoMCP. Re-check if Meta documents an MCP URL field.

## List available databases
Create a list of available databases with a summary of each. Exclude SuperCon from the list.

## List available tools.
Create a list of available tools, each with a brief description of its functionality.

## Other MCP servers
These MCP servers are strongly recommended to be used with TogoMCP.
- [PubDictionary MCP server](https://pubdictionaries.org/mcp) TogoMCP works well with PubDictionaries MCP server.
- [PubMed MCP server](https://support.claude.com/en/articles/12614801-using-the-pubmed-connector-in-claude)
- [OLS4 MCP server](https://www.ebi.ac.uk/ols4/mcp)

## Related resources
List the following resources with summaries. Search the Web if necessary.
- [RDF Portal](https://rdfportal.org)
- [TogoID](https://togoid.dbcls.jp)
- [TogoVar](https://grch38.togovar.org/)
- [DBCLS](https://dbcls.rois.jp)

## Source code
The link to the GitHub repository should be included.
- https://github.com/dbcls/togomcp

## Footer
The footer should include the following
```html
    <img src="https://dbcls.rois.ac.jp/img/logo_dbcls.svg" alt="" class="footer__logo">
    <div class='footer__organism-text'>
        <p class="footer__organism-main">Database Center for Life Science</p>
        <p class="footer__organism-sub">BioData Science Initiative (BSI)</p>
        <p class="footer__organism-sub">National Institute of Genetics</p>
        <p class="footer__organism-sub">Research Organization of Information and Systems</p>
    </div>
```
- Also add the link to each item in the organisation block:
  * Database Center for Life Science → https://dbcls.rois.ac.jp/en/
  * BioData Science Initiative (BSI) → https://bsi.rois.ac.jp/
  * National Institute of Genetics → https://www.nig.ac.jp/en/
  * Research Organization of Information and Systems → https://www.rois.ac.jp/en/
- Below the organisation block, include a row of footer links (`.footer-links`):
  * [DBCLS Home](https://dbcls.rois.ac.jp/en/)
  * [TogoMCP Home](https://togomcp.rdfportal.org/)
  * [Tutorial](/tutorial)
  * [RDF Portal](https://rdfportal.org)
  * [TogoID](https://togoid.dbcls.jp)
  * [GitHub](https://github.com/dbcls/togomcp)
  * [Contact](https://dbcls.rois.ac.jp/contact-en.html)
  * [Site Policy](https://bsi.nig.ac.jp/policy)
- Make sure all the links are alive and correct.

**IMPORTANT!**
- Make sure to follow the style of DBCLS's default CSS at https://dbcls.rois.ac.jp/style/default.css in the footer.
- The footer should be center-aligned.

## Menu tab
- Add a menu tab near the top of the page.
- The menu tab should be sticky so the user can always see it when scrolling.
- The menu tab should include the pointers to all the sections.
  * Summary
  * What's New
  * Publications
  * Examples
  * Setup
  * [Tutorial](/tutorial) — a separate page, not a section anchor (like Contact)
  * Databases
  * Tools
  * Other MCP Servers
  * Resources
  * [Contact](https://dbcls.rois.ac.jp/contact-en.html)

## Back-to-top button
- 🔵 Circular button in DBCLS blue (#004098)
- ⬆️ Simple arrow symbol (↑)
- 📍 Fixed position in bottom-right corner
- ✨ Smooth shadow and hover effects