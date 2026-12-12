---
name: oteny-knowledge-sync
description: "One-way sync of .claude/skills/ markdown into Odoo Articles (oteny.article). Covers sync rules, exclusions, cross-root link rewriting, image/mermaid rendering, and manual XML-RPC calls. Use when editing sync code or debugging missing/stale articles."
---
# Knowledge Skill Sync

> One-way sync of markdown skill files from `.claude/skills/` to Odoo Articles (`oteny.article`, module `oteny_article`).

## Overview

`oteny_knowledge_sync` publishes markdown skill documentation to Odoo's Community **Articles** app (`oteny_article`). Internal users read the synced articles directly inside Odoo while the markdown files in git remain the single source of truth.

## Key Features

| Feature | Description |
|---------|-------------|
| **One-way sync** | Markdown files → `oteny.article` records (git files are the source of truth) |
| **Hierarchy preservation** | Folder structure becomes article parent-child relationships |
| **Configurable sorting** | Articles sort A–Z within each parent by default, or chronologically (`knowledge_children_sort: date_desc` / `date_asc` on a parent) |
| **Internal link conversion** | `.md` links become `/odoo/action-oteny_article.action_oteny_article/<id>` URLs; links to excluded or out-of-tree `.md` files unwrap to plain text |
| **Auto-cleanup** | Deleted or opted-out markdown files remove their synced `oteny.article` records |
| **Default directory opt-out** | Files under `plans/` or `review-meetings/` stay out of Articles unless frontmatter explicitly sets `sync_to_knowledge: true` |
| **Frontmatter opt-out & cascade** | `sync_to_knowledge: false` keeps a file agent-only; setting it on a folder's `SKILL.md` excludes that entire subtree |
| **Image embedding** | Local images such as `![alt](img/example.png)` upload as `ir.attachment` records served via `/web/image/<id>` |

## Publishing Rules

1. **Publish skills and their linked technical references by default:** Every `SKILL.md` and `references/*.md` outside excluded folders syncs to Odoo Articles (`oteny.article`) so internal cross-links stay clickable in the Articles UI. Do not mark a technical reference `sync_to_knowledge: false` when synced articles link to it as documentation readers should open.
2. **Exclude internal-only, planning, and tooling content:**
   - **Automatic directory exclusions:** Files under `plans/` or `review-meetings/` stay out of Articles unless frontmatter explicitly sets `sync_to_knowledge: true`.
   - **Explicit `sync_to_knowledge: false`:** Use this on backlog/tracking files (`roadmap.md`, `import-roadmap.md`), image catalogs (`img/README.md`), internal operational notes, and internal dev/infrastructure/bot-tooling skill roots (setting it on a skill's `SKILL.md` excludes the entire subtree).
   - **YAML safety:** Always quote frontmatter `description:` values containing a colon (`:`) so PyYAML never fails silently and drops `sync_to_knowledge: false`.
3. **Never leave dead links in Articles:**
   - Never link from a synced article to `plans/` or `review-meetings/` (use plain backticked repo paths instead).
   - Links from synced articles to intentionally excluded files (`sync_to_knowledge: false`, such as `references/roadmap.md`) or out-of-tree `.md` files (such as `.claude/commands/`) are unwrapped from `<a href="...md">label</a>` into plain non-clickable text during sync with no warning.
   - Links to non-existent in-tree `.md` files still log `WARNING: Could not resolve link`.

## How It Works

### Sync Process

1. **Discovery**: Walks `.claude/skills/` under every configured root (`_skill_roots()`).
2. **Parsing**: Converts markdown to HTML with `mistune` and extracts YAML frontmatter (`markdown_utils.parse_skill_file`).
3. **Default Exclusions and Cascade**:
   - The repository root index (`.claude/skills/SKILL.MD`) always syncs (logs at `INFO` if flagged `false`).
   - Files under `plans/` or `review-meetings/` (`_DEFAULT_EXCLUDED_DIRS` in `_is_default_excluded_path()`) are excluded by default, even when YAML frontmatter is missing or fails to parse. They publish only when frontmatter explicitly sets `sync_to_knowledge: true` (`sync_to_knowledge_explicit=True`).
   - Any other file with `sync_to_knowledge: false` is skipped. When a folder's `SKILL.md` sets `sync_to_knowledge: false`, `_exclude_subtree()` excludes every markdown file below that folder so child references never detach onto the root.
   - Excluded files are recorded in `excluded_paths` (not `processed_paths`), so previously published articles are deleted on the next sync, and in-tree links pointing to them stay silent without warnings.
4. **Title Extraction**: Uses the first `# heading` from the markdown body as the article name (falling back to frontmatter `name`/`title` or filename).
5. **Article Creation**: Creates or updates `oteny.article` records with:
   - `x_skill_is_managed = True`
   - `x_skill_file_path` (path relative to `.claude/`, e.g. `skills/riverflow/SKILL.md`)
   - `x_skill_root` (label of the configured root; one tree per root)
   - `is_locked = True` (read-only in the Articles UI)
6. **Hierarchy and Sorting**: A folder's `SKILL.md` becomes the parent article for its sibling `.md` files and subdirectories. Sequence numbers keep children sorted alphabetically by default. A parent markdown file can set `knowledge_children_sort: date_desc` (newest first) or `date_asc` (oldest first) in YAML frontmatter to sort its children chronologically using frontmatter `date` (`YYYY-MM-DD`, `YYYY-MM`, `YYYY-QN`, `Month YYYY`, or `YYYY`) or a date/period embedded in the filename or title (`markdown_utils.parse_sort_date`), placing undated siblings last alphabetically.
7. **Link Rewriting**: `.md` hrefs (with optional `#fragment` anchors) convert inline while each article body is written, using a path-to-article-id map across every configured root (the article's own root wins any collision). After all roots publish, `_rewrite_internal_links` resolves forward references and cross-root sibling names (for example `../riverflow/SKILL.md` from a business repository). `OdooHTMLRenderer.heading()` emits GitHub-style slug `id` attributes (`-1`, `-2` on duplicates) so `#anchor` links work.

### Performance

Because the sync runs on every upgrade of a module under a configured root, no-change upgrades stay fast (~2 s for ~150 articles):

- **Up-front query**: Loads all managed `oteny.article` records once (`existing_by_path` and `link_map`) instead of searching per file.
- **Single-pass stable bodies**: Inline link and image rewriting produces byte-identical HTML across runs.
- **Skip-unchanged writes (`_write_managed`)**: Compares the candidate body against Odoo's sanitized form (`field.convert_to_cache`) and skips `write()` when nothing differs.
- **Single disk read per file**: `parse_skill_file` extracts frontmatter, heading title, and body HTML in one pass.

> **Known issue**: The link-rewriting regex matches HTML `href` attributes pointing to `.md` files even inside fenced HTML code blocks, because `html_sanitize` unescapes `&quot;` in code text. Avoid writing literal `.md` `href` attributes inside fenced HTML examples until the regex skips `<pre>`/`<code>` blocks.

### Trigger

`oteny_knowledge_sync/models/ir_module_module.py` overrides `_register_hook()` to run `oteny.knowledge.sync.sync_skills_to_knowledge()` after an upgrade of any module under a configured root (checked against `registry.updated_modules`). A plain server restart syncs nothing, and sync is skipped when `config["test_enable"]` is `True`.

```bash
odoo-bin -u <module> -d <database>
odoo-bin -u oteny_knowledge_sync -d <database>
```

### Manual Call from `odoo-bin shell`

`odoo-bin shell` does not commit automatically, and `sync_skills_to_knowledge()` does not commit either. Always call `env.cr.commit()` or the run rolls back on exit:

```bash
printf "r = env['oteny.knowledge.sync'].sync_skills_to_knowledge()\nenv.cr.commit()\nprint(r)\n" \
  | python3 odoo-bin shell --addons-path=... --no-http -d <database> -r <user> -w <user>
```

Verify stored timestamps directly in PostgreSQL:

```sql
SELECT x_skill_file_path, write_date FROM oteny_article
 WHERE x_skill_file_path = 'skills/<skill>/<file>.md';
```

### Manual Admin Call (XML-RPC)

`oteny.knowledge.sync.sync_skills_to_knowledge()` always returns a dict (`{"articles_synced": N, "roots": {...}}` or a skip reason) because Odoo 19 XML-RPC serializes with `allow_none=False`. Regression test: `oteny_knowledge_sync/tests/test_return.py`.

### File Path Mapping

| Source Path | Articles Location |
|-------------|-------------------|
| `.claude/skills/SKILL.MD` | Root article for that repository (`x_skill_root` key; `#` heading sets the display title, fallback `<label> Skills`) |
| `.claude/skills/<skill>/SKILL.md` | Child of root |
| `.claude/skills/<skill>/references/<file>.md` | Child of `<skill>` |
| `.claude/skills/<skill>/plans/<file>.md` | Excluded by default unless `sync_to_knowledge: true` |
| `.claude/skills/<skill>/references/review-meetings/<file>.md` | Excluded by default unless `sync_to_knowledge: true` |

### Link Conversion

`_article_url(article_id)` produces `/odoo/action-oteny_article.action_oteny_article/<id>` (plus any `#fragment` anchor). Relative markdown links such as `[Odoo Dev](odoo-development/SKILL.md)` rewrite to anchor tags targeting that Articles action URL so navigation stays inside the Odoo web client.

### Mermaid Diagram Rendering

- **Server side (`oteny_knowledge_sync`)**: `OdooHTMLRenderer.block_code()` in `markdown_utils.py` emits `<pre class="mermaid">` when the fenced code language is `mermaid`.
- **Client side (consuming app)**: Consuming applications (such as `crewradar`'s `mermaid_viewer_patch.js`) patch `HtmlViewer.processReadonlyContent` to lazy-load mermaid.js from CDN and render `pre.mermaid` elements.
- **Sequence diagram syntax**: Avoid semicolons (`;`) and arrow tokens (`->`) inside `sequenceDiagram` message labels because Mermaid splits statements on `;`.

### Table Rendering (No `<thead>` on `.o_table`)

Markdown pipe tables render as `<table class="table table-bordered o_table">` with every row—including the header row—inside a single `<tbody>`, using `<th class="o_table_header">` for header cells. Odoo's `.o_table` CSS sets `display: block` on the table and `display: table; table-layout: fixed` on `tbody` only, so emitting a `<thead>` causes misaligned headers in the read-only `HtmlViewer`. Bare `<br>`, `<br/>`, and `<br />` tags inside tables and prose render as `<br/>`; all other raw HTML remains escaped.

### Image Embedding

Local markdown image paths (for example `![alt](img/example.png)`) are handled inline by `_embed_body_images`:

- `OdooHTMLRenderer.image()` adds `class="img-fluid o_we_custom_image"`.
- `_embed_body_images` resolves the path within the skills tree, finds or creates an `ir.attachment` with `res_model="oteny.article"`, and rewrites `src` to `/web/image/<id>`.
- **Deduplication marker**: Odoo re-encodes uploaded images, so `ir.attachment.checksum` differs from the source file SHA-1. Sync therefore deduplicates via `description = "skill-img:<sha1 of source bytes>"` searched with `sudo()`.
- Image catalog files (`references/img/README.md`) set `sync_to_knowledge: false`.

## Technical Implementation

### Key Files

| File | Purpose |
|------|---------|
| `oteny_knowledge_sync/models/ir_module_module.py` | `_register_hook()` triggering sync after module upgrades |
| `oteny_knowledge_sync/models/knowledge_sync.py` | Main sync service (`oteny.knowledge.sync`), root discovery, exclusions, link and image rewriting |
| `oteny_knowledge_sync/models/oteny_article.py` | Extends `oteny.article` with `x_skill_file_path`, `x_skill_is_managed`, and `x_skill_root` |
| `oteny_knowledge_sync/tools/markdown_utils.py` | YAML frontmatter parsing, GitHub-style heading slug IDs, and `OdooHTMLRenderer` |

### Dependencies

In `oteny_knowledge_sync/__manifest__.py` (version `19.0.2.208`):

```python
"depends": ["base", "mail", "oteny_article"],
"external_dependencies": {"python": ["mistune", "pyyaml"]},
```

## Configuration

### Skills Directory Roots

Roots come from `ir.config_parameter` `oteny_knowledge_sync.roots` (one `Label=path` line per root). When unset, every `addons_path` entry whose parent directory holds `.claude/skills` becomes a root.

Add `knowledge_root: <name>` to `.claude/skills/SKILL.MD` frontmatter so the root key (`x_skill_root`) stays identical across Odoo.sh (`user`) and local developer checkouts. When a root's label changes, sync adopts the previous root's article tree automatically if most of its file paths match, preserving article IDs.

### Cross-Root Links

- A business article may link to a generic skill either as a sibling (`../riverflow/SKILL.md`) or with an explicit path (`../../otenydoo/.claude/skills/riverflow/SKILL.md`). Both resolve across all configured roots without warnings.
- Generic skills in `otenydoo` never link into private business repositories.
- Links that intentionally escape `.claude/skills/` (`_escapes_skills_tree`, such as cross-repo paths or `.claude/commands/` files) or target excluded files (`sync_to_knowledge: false`, `plans/`, `review-meetings/`) are unwrapped from `<a href="...md">label</a>` into plain non-clickable text with no warning, so Odoo Articles never displays broken `.md` links. Deleting an excluded file while a synced article still links to it triggers `WARNING: Could not resolve link` and turns an Odoo.sh build orange.
- Percent-encoded filenames (spaces, em dashes) are decoded with `urllib.parse.unquote` before lookup.

## Troubleshooting

- **Articles missing**: Verify `oteny_article` and `oteny_knowledge_sync` are installed and that the file is not under `plans/`, `review-meetings/`, or a `sync_to_knowledge: false` subtree. Also verify YAML frontmatter parses cleanly (quote `description:` if it contains a colon `:`).
- **Stale articles**: Check `x_skill_file_path` on `oteny.article` and re-run sync on module upgrade.
- **Unresolved link warnings (`Could not resolve link`)**: Usually caused by a deleted plan/file still linked from a synced article, a wrong skill folder name (hyphens vs underscores), or an absolute `.claude/skills/...` href instead of a relative path.
- **Duplicate image attachments**: Caused by old attachments missing `description LIKE 'skill-img:%'`. Re-run sync, then remove marker-less duplicate attachments on those articles.

## Roadmap

### Pending

- [ ] **Skip `<pre>`/`<code>` in link-rewriting regex**: Avoid matching example `.md` links inside fenced HTML blocks.

### Future Ideas

- [ ] **Skip parsing of unchanged files**: Store a per-file content hash on `oteny.article` to skip `mistune` parsing when nothing changed.
- [ ] Sync status dashboard and preview before publish.
