# 01. セットアップ

3 つの経路があります。<!-- workshop-only -->**講習会では経路 A だけを使います。** B と C は必要な人が後で読んでください。<!-- /workshop-only --><!-- public-only -->**まずは経路 A を試してください。** インストール不要で 3 分です。B と C は必要になったときに読めば十分です。<!-- /public-only -->

| 経路 | 対象 | 所要 | インストール |
|---|---|---|---|
| **A. Claude のカスタムコネクタ** | ほぼ全員 | 3 分 | **不要** |
| B. Claude Code (CLI) | コマンドラインで作業する人 | 5 分 | Claude Code のみ |
| C. ローカル stdio | 開発者・KEGG を使う人 | 15 分 | Python, uv, git |

いずれの経路でも、TogoMCP 側のアカウント登録や API キーは要りません（NCBI ツールを使う場合のみ NCBI の API キーが要ります → 付録）。

---

## 経路 A：Claude のカスタムコネクタ（推奨）

Claude（Web / デスクトップ / Cowork / モバイル）の**全プラン**で使えます。Free プランはカスタムコネクタを 1 つまで、有料プランは上限なしです。Web で追加したコネクタは、同じアカウントのデスクトップアプリや Claude Code にもそのまま現れます。

### 手順

1. Claude を開き、**設定 → プラグイン** へ
2. ページの下にある **「その他のプラグインを検索して追加」** のリンクをクリック → **「追加」** ボタン → **「カスタムコネクタを追加」**

   見つけにくいので注意してください。画面が古い版で、サイドバーに **「カスタマイズ」** がある場合は、**カスタマイズ → コネクタ → 「+ 追加」→「カスタムコネクタを追加」** です
3. MCP サーバの URL を入力して **「続行」（Continue）**：

   ```
   https://togomcp.rdfportal.org/mcp
   ```

4. 名前を確認し、**サインイン方法（Sign-in method）は「サインインなし」（No sign-in）** を選ぶ（TogoMCP にアカウントはありません）
5. **「追加」（Add）**。一覧に **「接続」（Connect）** と出たら、それも押す
6. 会話の入力欄左下の **「+」**（または「/」を入力）→ **プラグイン**（旧画面では **コネクタ**）で TogoMCP をオンにする

> 設定 → 機能（Capabilities）の **「新しいチャットでのコネクタ」（Connectors in new chats）** が既定の「必要なときだけ」だと、ツールは問いに応じて読み込まれます。

### Team / Enterprise プランの場合

**先に組織のオーナーが 1 手順を踏む必要があります。** メンバーが個人で追加することはできません。

1. オーナーが **組織設定 → コネクタ → 追加** で、**カスタム** にホバーして **Web** を選び、URL を入れて **続行** → サインイン方法を選んで **追加** する（組織全体に追加される）
2. その後、各メンバーが **設定 → プラグイン**（旧画面ではカスタマイズ → コネクタ）で「カスタム」と表示された TogoMCP の **接続** を押す

<!-- workshop-only -->> 💡 **講習会の主催者へ:** 参加者が Team/Enterprise アカウントの場合、これを**当日までに済ませておかないと全員が接続できません**。事前案内に必ず入れてください。<!-- /workshop-only --><!-- public-only -->> 💡 所属組織が Team/Enterprise プランの場合、**自分では追加できません。** 管理者に依頼してください。<!-- /public-only -->

### スキル一覧を確かめる（Claude の Web・デスクトップ）

接続したら、入力欄で「/」を打つか、スキルの一覧を開いて、`togomcp:prism` のような TogoMCP のスキルが並んでいるか見てください。**並んでいれば準備完了です。** 並んでいない場合（Free プラン、組織でスキルが無効、など）は、TogoMCP の案内が最初のメッセージからはモデルに届かず、生命科学の質問を TogoMCP なしで答えることがあります。そのときは入口スキル **`togomcp-start`** をアップロードしてください（数分）。手順と理由は[第 5 章](05-skills-workflows.md)にあります。

### カスタムコネクタが使えない環境の場合

カスタムコネクタは全プランで使えるので、ふつうはここを読む必要はありません。どうしても使えない場合の最後の手段として、`mcp-remote` というローカルブリッジを経由する方法があります。コミュニティ製のツールで、Anthropic が案内している手順ではありません（Anthropic の現在のヘルプでは、リモートの MCP サーバはカスタムコネクタで繋ぐことになっています）。Node.js が必要です。

`claude_desktop_config.json` に以下を追加：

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

## 経路 B：Claude Code (CLI)

**ターミナルで**（Claude のセッションに入る前に）以下を実行します。

```bash
claude mcp add --scope user --transport http togomcp https://togomcp.rdfportal.org/mcp
```

`--scope user` を付けると**すべてのプロジェクトで使える**ようになります。付けないと、そのディレクトリでしか有効になりません。

| スコープ | 保存先 | 有効範囲 |
|---|---|---|
| `--scope local`（既定） | `~/.claude.json` のプロジェクト別エントリ | そのプロジェクトのみ・自分だけ |
| `--scope project` | プロジェクト直下の `.mcp.json` | リポジトリを clone した全員 |
| `--scope user` | `~/.claude.json` のトップレベル | **自分の全プロジェクト** ← 推奨 |

### 接続の確認

```bash
claude mcp list
```

`togomcp` の横に **`✔ Connected`** と出れば成功です。

| 表示 | 意味 |
|---|---|
| `✔ Connected` | 成功 |
| `✘ Failed to connect` | URL に届いていない。末尾の `/mcp` を確認 |
| `! Connected · tools fetch failed` | 接続はしたがツール一覧が取れていない |
| `! Needs authentication` | 認証待ち（TogoMCP では出ないはず） |
| `⏸ Pending approval` | プロジェクトの `.mcp.json` のサーバで、利用の承認待ち |
| `⊘ Disabled for this project` | このプロジェクトで無効にされている。`/mcp` で有効に戻す |

Claude のセッション内では `/mcp` と打つと同じ状態が見られます。

### スキルとプロンプト

Claude Code（v2.1.332 以降）は、TogoMCP が配るスキルを自動で取り込みます。「/」を打つか `/skills` で、`togomcp:prism` のような名前が並んでいれば使えます（初めて読み込むときに承認を求められます）。Team/Enterprise では管理者が有効にするまで使えません（2027-01-21 から既定で有効）。論文用の記録を始めるプロンプトは `/togomcp:record_for_paper` で呼べます（第 5 章）。

> claude.ai でカスタムコネクタとして TogoMCP を追加してある場合、同じアカウントで使う Claude Code にもそれが読み込まれます。`claude mcp add` でも入れると、TogoMCP が 2 つ並ぶことがあります。どちらか片方で十分です。

### 削除・確認

```bash
claude mcp list              # 一覧
claude mcp remove togomcp    # 削除
claude mcp remove togomcp --scope user   # スコープを指定して削除
```

### よくある間違い

1. **`claude mcp add` を Claude のセッション内で打ってしまう。** これは**ターミナルで**打つコマンドです。`claude` と入力してセッションに入ったあとでは動きません。
2. **URL の末尾の `/mcp` を落とす。** 404 になります。
3. **スコープを忘れる。** 既定の `local` は、そのディレクトリでしか効きません。「昨日は動いたのに」の大半はこれです。
4. **設定ファイルの場所を間違える。** `claude mcp add` で入れたサーバの設定は `~/.claude.json` と、プロジェクト直下の `.mcp.json` に書かれます。`~/.claude/.mcp.json` などは読まれません。
5. **古い Claude Code が先に見つかる。** 別の方法で入れた古い版が残っていると、そちらが起動してスキルが出てきません。`which -a claude` で複数出てきたら、`claude --version` で確かめて古い方を外してください。

> 上記は Claude Code v2.1.332 以降で確認（2026-12）。`claude --version` で自分のバージョンを確認できます。

---

## 経路 C：ローカル stdio

開発者向け、および **KEGG ツールを使いたい場合の唯一の経路**です。手順は [付録](99-appendix-local-install.md) にまとめました。

---

## 接続できたかの確認（全経路共通）

Claude にこう聞いてください。

```
TogoMCP からどんなデータベースが使えるの？
```

**期待される反応:** 10〜20 秒ほどで、UniProt・PDB・ChEMBL・TogoVar などを含む 57 データベース（2026-12-21 時点）の一覧が、分野ごとに整理されて返ってきます。

**うまくいかない場合:**

| 症状 | 確認すること |
|---|---|
| TogoMCP の話を一切せず一般論を答える | コネクタがその会話で**有効化**されているか（経路 A では会話ごとに「+」から選ぶ必要があります）。スキル一覧に TogoMCP のスキルが出ていなければ `togomcp-start` をアップロードしたか（上記） |
| 「ツールが使えない」と言われる | URL、`claude mcp list` の状態 |
| ツールを呼ぼうとして失敗する | ネットワーク。社内プロキシ・VPN の可能性 |

詳しくは [08. トラブルシュート](08-troubleshooting.md) へ。

### どのモデルで使うか

**本番の作業には Sonnet 以上をお勧めします。** Haiku でも動き、返ってくる値もおおむね正しいのですが、2026-10-20 の測定では、本来データベースから引くべき対象のリストを**記憶から作った**回（ライソゾーム酵素の 38 件）と、TogoMCP と無関係なツール（予定の登録）を**誤って呼んだ**回がありました。所要時間も、複雑な問いでは Sonnet の 2 倍以上かかりました。手軽に試すだけなら Haiku で構いませんが、結果を使うなら第 7 章の検証を必ず通してください。

---

## 補足：ChatGPT / Antigravity / Muse から使う場合

TogoMCP は Claude 専用ではありません。ただしホスト側の事情で癖があります。

- **ChatGPT:** Web のみ（モバイル不可）。サイドバーの **Plugins**（https://chatgpt.com/plugins ）→ **+** → **Add custom MCP server** → 名前に `TogoMCP`、**Connection** に `https://togomcp.rdfportal.org/mcp`、認証は **No authentication** → リスクの警告で **I understand and want to continue** にチェック → **Create as a plugin** → 見つかったツールを確認して **Install**。会話では入力欄で **`@`** を打って TogoMCP を選びます（選択はそのメッセージだけに効くので、新しいデータが要る質問では選び直してください）。以前必要だった Developer mode の有効化は、この経路では要りません。
  公式ヘルプ（2026-12）が利用可能と明記しているのは **Business・Enterprise/Edu** です。**Plus・Pro はアカウントによって違う**ようなので、Plugins の「+」に **Add custom MCP server** が出るかで確かめてください。Business・Enterprise/Edu では、作成には「Create plugins with MCPs」の権限が要ります。TogoMCP のツールはすべて読み取り専用を宣言しているので、書き込みの確認は出ません。
  ⚠️ **ChatGPT はプラグインを作ったときのツール一覧を使い続けます。** 後から追加されたツールは見えないままです。「あるはずのツールが無い」と言われたら、https://chatgpt.com/plugins で TogoMCP を開いて **Refresh** を押してください（作り直しは不要になりました）。以前の「アプリ」として登録した Enterprise/Edu では、管理者が **Admin Console → Plugins → Manage Legacy Apps → Enabled → ••• → Tool control → Refresh** で更新します。なお**データベースの追加は影響しません**（データベース目録は問い合わせ時に配信されるため常に最新です）。
- **Antigravity（旧 Gemini CLI）:** 端末で `agy mcp add --type http togomcp https://togomcp.rdfportal.org/mcp` を実行するのがいちばん簡単です。手で書く場合は `~/.gemini/config/mcp_config.json` に `"serverUrl"` として指定します（`httpUrl` は不可。キーを間違えると、エラーも出ずに接続されません）。Antigravity IDE ではエージェントのサイドパネル上部の **…** → **MCP Servers** から。有料・企業向けの経路で Gemini CLI を使い続けている場合は、`~/.gemini/settings.json` に `"httpUrl"` で指定します。TogoMCP は **Streamable HTTP であって SSE ではない**点に注意。
- **Muse（Meta）:** 設定 → **コネクター**の画面（「利用可能」「リンク済み」）には Meta が用意したコネクタが並ぶだけで、**URL を入れる欄はありません**（2026-12-22 確認）。TogoMCP は、チャットで**頼んで**カスタムコネクタを作ってもらいます（Meta のヘルプが案内している方法です）。新しいチャットで、次のように頼みます。

  ```
  MCP サーバ https://togomcp.rdfportal.org/mcp に繋ぐカスタムコネクタを作って。Streamable HTTP で、認証は不要。今後のチャットでも使えるように保存して。
  ```

  確認の画面が出たら内容を見て進めます。認証情報を聞かれても、TogoMCP には不要です（API キーなどをチャットに貼らないでください）。スキルとして保存するか聞かれたら「はい」を選ぶと、次のチャットからも使えます。Muse は Meta のクラウドで動くので、公開されている TogoMCP にはそのまま届きます（2026-12-22、この方法で接続できることを確認）。作ったカスタムコネクタは、設定 → コネクターの「リンク済み」には**表示されません**。消えたわけではないので、作り直さないでください。**Meta はカスタムコネクタを審査しません。**最初の質問では「まず TogoMCP_Usage_Guide を読んでから」と添えると確実です。

---

## 一緒に使うと強い MCP サーバ

TogoMCP 単体でも動きますが、以下と併用すると扱える範囲が広がります。第 5 章のスキルはこれらを前提にしているものがあります。

| サーバ | URL | 役割 |
|---|---|---|
| **PubMed** | [Claude 公式コネクタ](https://support.claude.com/en/articles/12614801-using-the-pubmed-connector-in-claude) | 文献検索・全文取得 |
| **OLS4** (EMBL-EBI) | `https://www.ebi.ac.uk/ols4/mcp` | オントロジー用語の探索・階層関係 |
| **PubDictionaries** | `https://pubdictionaries.org/mcp` | 自然言語のラベル → オントロジー ID |

主なオントロジーの用語 ID は、TogoMCP だけでも調べられます（`search_ontology_term`、第 3 章）。それ以外のオントロジーでは「OLS4 で正規の用語 ID を確定 → TogoMCP でその ID を使って照会」という連携が役立ちます。第 6 章で、なぜこの順序が効くのかが分かります。

---

次 → [02. 最初のデモ](02-first-demo.md)
