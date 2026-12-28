# 01. Setup

There are three routes. <!-- workshop-only -->**In the workshop we use route A only.** Read B and C later if you need them.<!-- /workshop-only --><!-- public-only -->**Start with route A.** No installation, three minutes. B and C can wait until you need them.<!-- /public-only -->

| Route | For | Time | Installation |
|---|---|---|---|
| **A. Claude custom connector** | almost everyone | 3 min | **none** |
| B. Claude Code (CLI) | people who work on the command line | 5 min | Claude Code only |
| C. Local stdio | developers, and anyone using KEGG | 15 min | Python, uv, git |

None of the routes require a TogoMCP account or an API key (only if you use the NCBI tools do you need an NCBI API key → appendix).

---

## Route A: Claude custom connector (recommended)

Works on **every plan** of Claude (Web / desktop / Cowork / mobile). The Free plan allows one custom connector; paid plans have no limit. A connector added on the web also appears in the desktop app and in Claude Code under the same account.

### Steps

1. Open Claude and go to **Settings → Plugins**
2. At the bottom of that page, click the link to **find and add more plugins** → the **Add** button → **Add custom connector**

   It is easy to miss. In the older layout, with **Customize** in the sidebar, it is **Customize → Connectors → "+ Add" → "Add custom connector"**
3. Enter the MCP server URL and click **Continue**:

   ```
   https://togomcp.rdfportal.org/mcp
   ```

4. Check the name, and under **Sign-in method** choose **No sign-in** (TogoMCP has no accounts)
5. Click **Add**. If the list then shows **Connect**, click that too
6. In a conversation, click **"+"** at the lower left of the message box (or type "/"), go to **Plugins** (older layout: **Connectors**), and turn TogoMCP on

> With **Settings → Capabilities → Connectors in new chats** at its default, "Only when a chat needs them", the tools are loaded as a question needs them.

### On a Team / Enterprise plan

**An organization owner has to take one step first.** Individual members cannot add it themselves.

1. The owner goes to **Organization settings → Connectors → Add**, hovers over **Custom**, chooses **Web**, enters the URL, clicks **Continue**, picks the sign-in method and clicks **Add** (this adds it for the whole organization)
2. After that, each member finds TogoMCP, marked "Custom", under **Settings → Plugins** (older layout: Customize → Connectors) and clicks **Connect**

<!-- workshop-only -->> 💡 **For workshop organizers:** if your participants are on Team/Enterprise accounts, **nobody will be able to connect unless this is done before the day.** Put it in the advance instructions without fail.<!-- /workshop-only --><!-- public-only -->> 💡 If your organization is on a Team/Enterprise plan, **you cannot add it yourself.** Ask your administrator.<!-- /public-only -->

### Check the skill list (Claude on the web and desktop)

Once connected, type "/" in the message box or open your skill list, and look for TogoMCP's skills, named like `togomcp:prism`. **If they are there, you are set.** If not (Free plan, skills turned off by your organization, …), TogoMCP's guidance does not reach the model from the first message, and a life-science question may be answered without TogoMCP. In that case upload the entry skill **`togomcp-start`** (a few minutes). Steps and reasons are in [Chapter 5](05-skills-workflows-en.md).

### If custom connectors are unavailable in your environment

Custom connectors work on every plan, so you will rarely need this. As a last resort, there is a way through a local bridge called `mcp-remote`. It is a community tool, not a procedure Anthropic documents (Anthropic's current help connects remote MCP servers as custom connectors). It needs Node.js.

Add the following to `claude_desktop_config.json`:

```json
{
  "mcpServers": {
    "togomcp": {
      "command": "npx",
      "args": ["-y", "mcp-remote", "https://togomcp.rdfportal.org/mcp"]
    }
  }
}
```

---

## Route B: Claude Code (CLI)

Run the following **in the terminal** (before you enter a Claude session).

```bash
claude mcp add --scope user --transport http togomcp https://togomcp.rdfportal.org/mcp
```

Adding `--scope user` makes it **available in every project**. Without it, it is only active in that one directory.

| Scope | Stored in | Applies to |
|---|---|---|
| `--scope local` (default) | the per-project entry in `~/.claude.json` | that project only, and only you |
| `--scope project` | `.mcp.json` at the project root | everyone who clones the repository |
| `--scope user` | the top level of `~/.claude.json` | **all of your projects** ← recommended |

### Checking the connection

```bash
claude mcp list
```

If **`✔ Connected`** appears next to `togomcp`, you are done.

| Display | Meaning |
|---|---|
| `✔ Connected` | success |
| `✘ Failed to connect` | the URL is not being reached. Check the trailing `/mcp` |
| `! Connected · tools fetch failed` | connected, but the tool list did not come back |
| `! Needs authentication` | waiting on authentication (should not happen with TogoMCP) |
| `⏸ Pending approval` | a server from a project's `.mcp.json` waiting for your approval |
| `⊘ Disabled for this project` | turned off for this project; re-enable it with `/mcp` |

Inside a Claude session, typing `/mcp` shows you the same state.

### Skills and prompts

Claude Code (v2.1.332 and later) picks up the skills TogoMCP serves. Type "/" or `/skills`; if names like `togomcp:prism` are listed, you can use them (you are asked to approve one the first time it loads). On Team/Enterprise they stay off until an admin turns them on (on by default from 2027-01-21). The prompt that starts recording for a paper is `/togomcp:record_for_paper` (Chapter 5).

> If you added TogoMCP as a custom connector on claude.ai, Claude Code loads it too under the same account. Add it with `claude mcp add` as well and you may see TogoMCP twice. Either one is enough.

### Removing and inspecting

```bash
claude mcp list              # list
claude mcp remove togomcp    # remove
claude mcp remove togomcp --scope user   # remove within a specified scope
```

### Common mistakes

1. **Typing `claude mcp add` inside a Claude session.** This is a command you type **in the terminal**. It will not work once you have typed `claude` and entered the session.
2. **Dropping the trailing `/mcp` from the URL.** You get a 404.
3. **Forgetting the scope.** The default `local` only works in that one directory. Most cases of "but it worked yesterday" are this.
4. **Putting the config file in the wrong place.** A server added with `claude mcp add` is written to `~/.claude.json` and to `.mcp.json` at the project root. Files like `~/.claude/.mcp.json` are not read.
5. **An old Claude Code is found first.** If an old copy installed another way is still around, that one starts and the skills do not appear. If `which -a claude` lists more than one, check each with `claude --version` and remove the old one.

> The above was confirmed on Claude Code v2.1.332 and later (2026-12). `claude --version` tells you which version you have.

---

## Route C: Local stdio

For developers, and **the only route if you want to use the KEGG tools**. The steps are collected in the [appendix](99-appendix-local-install-en.md).

---

## Checking that you are connected (all routes)

Ask Claude this.

```
What databases can you use from TogoMCP?
```

**What you should see:** in about 10–20 seconds, a list of 57 databases (as of 2026-12-21) including UniProt, PDB, ChEMBL and TogoVar, organized by field.

**If it does not work:**

| Symptom | What to check |
|---|---|
| It never mentions TogoMCP and answers in generalities | whether the connector is **enabled** for that conversation (on route A you have to select it from "+" in each conversation); if TogoMCP's skills are not in your skill list, whether you uploaded `togomcp-start` (above) |
| It tells you it has no tools available | the URL, and the state shown by `claude mcp list` |
| It tries to call a tool and fails | the network. Possibly a corporate proxy or VPN |

For details, go to [08. Troubleshooting](08-troubleshooting-en.md).

### Which model to use

**For real work, use Sonnet or above.** Haiku works, and the values it returns are mostly right, but in the 2026-10-20 measurement it once **built from memory** a list of targets it should have pulled from a database (38 lysosomal enzymes), and once **called a tool unrelated to TogoMCP by mistake** (scheduling a task). On complex questions it also took more than twice as long as Sonnet. Haiku is fine for a quick try; if you will use the result, put it through the checks in Chapter 7.

---

## Note: using it from ChatGPT / Antigravity / Muse

TogoMCP is not Claude-only. But each host has its quirks.

- **ChatGPT:** web only (no mobile). In the sidebar, **Plugins** (https://chatgpt.com/plugins) → **+** → **Add custom MCP server** → name it `TogoMCP`, put `https://togomcp.rdfportal.org/mcp` under **Connection**, choose **No authentication** → tick **I understand and want to continue** under the risk warning → **Create as a plugin** → review the discovered tools and click **Install**. In a chat, type **`@`** in the message box and choose TogoMCP (the choice applies to that message only, so choose it again when a follow-up needs new data). This route no longer needs Developer mode turned on first.
  OpenAI's help (2026-12) states availability for **Business and Enterprise/Edu**. **On Plus and Pro it appears to vary by account**: check whether **Add custom MCP server** appears under Plugins → "+". On Business and Enterprise/Edu, creating one needs the "Create plugins with MCPs" permission. Every TogoMCP tool declares itself read-only, so you will not be asked to confirm write actions.
  ⚠️ **ChatGPT keeps the tool list it saw when the plugin was created.** Tools added later stay invisible. If you are told a tool that should exist is missing, open TogoMCP at https://chatgpt.com/plugins and click **Refresh** (recreating it is no longer needed). On Enterprise/Edu workspaces that registered it as a legacy app, an admin refreshes it under **Admin Console → Plugins → Manage Legacy Apps → Enabled → ••• → Tool control → Refresh**. **Adding databases has no effect** on this (the database catalog is delivered at query time, so it is always current).
- **Antigravity (formerly Gemini CLI):** the simplest is to run `agy mcp add --type http togomcp https://togomcp.rdfportal.org/mcp` in a terminal. By hand, put it in `~/.gemini/config/mcp_config.json` as `"serverUrl"` (not `httpUrl`; with the wrong key it silently fails to connect). In the Antigravity IDE, use **…** at the top of the agent side panel → **MCP Servers**. If you still use Gemini CLI through a paid or enterprise route, it goes in `~/.gemini/settings.json` as `"httpUrl"`. Note that TogoMCP is **Streamable HTTP, not SSE**.
- **Muse (Meta):** the **Connectors** screen in Settings ("Available" / "Linked") lists only the connectors Meta provides and **has no field for a URL** (checked 2026-12-22). For TogoMCP, **ask** Muse in a chat to build a custom connector (the method Meta's help describes). In a new chat, ask:

  ```
  Create a custom connector to the MCP server https://togomcp.rdfportal.org/mcp. It is Streamable HTTP and needs no authentication. Save it so I can use it in future chats.
  ```

  Review the confirmation it shows and continue. If it asks for credentials, TogoMCP needs none (do not paste API keys into the chat). If it offers to save the connector as a skill, say yes so it is available in later chats. Muse runs in Meta's cloud, so it reaches the public TogoMCP server directly (connection confirmed this way on 2026-12-22). The custom connector it builds does **not** appear under "Linked" in Settings → Connectors; it has not gone missing, so do not build it again. **Meta does not review custom connectors.** On your first question, adding "read TogoMCP_Usage_Guide first" makes sure it starts right.

---

## MCP servers that are strong alongside it

TogoMCP works on its own, but using it together with the following widens what you can handle. Some of the skills in Chapter 5 assume them.

| Server | URL | Role |
|---|---|---|
| **PubMed** | [official Claude connector](https://support.claude.com/en/articles/12614801-using-the-pubmed-connector-in-claude) | literature search and full-text retrieval |
| **OLS4** (EMBL-EBI) | `https://www.ebi.ac.uk/ols4/mcp` | exploring ontology terms and hierarchies |
| **PubDictionaries** | `https://pubdictionaries.org/mcp` | natural-language labels → ontology IDs |

For the main ontologies TogoMCP can look up term IDs itself (`search_ontology_term`, Chapter 3). OLS4 helps with the many others: "settle the canonical term ID in OLS4 → query with that ID in TogoMCP." Chapter 6 shows why that order works.

---

Next → [02. The First Demo](02-first-demo-en.md)
