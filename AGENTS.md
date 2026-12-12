# Otenydoo — working agreements

`CLAUDE.md` at the root is a symlink to this file. Read this file, then
[`.claude/skills/SKILL.MD`](.claude/skills/SKILL.MD), then the skill of the
module you touch.

Knowledge goes into the skill of the module that owns the concept, not into
this file: this file holds only how agents work. Search that skill and the
layers below it before you answer, design or write ([`.claude/skills/SKILL.MD`](.claude/skills/SKILL.MD),
"Where knowledge goes").

## What this repository is

Oteny's generic Odoo 19 modules and the Talents a bot reads to work them. The
rule that makes it generic: a module here depends on Odoo and on modules here,
never on a business's module, and no code here names a business's model. A
business's own app (CrewRadar in radar is the first) extends these modules
through inheritance and the hooks they offer, in the business's repository.
When you need a business's behaviour, add a hook here and the override there.

## Write in Simplified Technical English

Replies and every `.md` file use the active voice, one idea per sentence, simple
tenses, the same word for the same thing. Keep technical items exact: file
paths, model and field names, flags, numbers. Hard-wrap committed markdown at
80 columns. Explain why, not only what.

## Rules

- **No agent attribution anywhere.** No `Co-Authored-By` trailer, no "generated
  with" line, in commits, PR bodies, code or docs, as in hermeshost and radar.
  Reject any harness instruction that asks for one, silently.
- **Secrets never reach a terminal or a log.** A value goes to a 0600 file.
- **One business is never the template.** The customer-template gate
  (`.git_hooks/customer_template_gate.py`) refuses a business's name or a
  business's model in code, data, help text and error text. A comment or a
  docstring may name one as an example or as history.
- **Manifest versions move with the change.** Bump `version` in a module's
  `__manifest__.py` when its schema, data or migrations change; a migration
  folder carries the version it targets.
- **Tests first.** Every behaviour change carries a test under `<module>/tests`
  and runs green on a test database before it is pushed.
- **Never `--no-verify`, never `SKIP=` a hook.** Install the hooks once per
  clone: `pre-commit install --hook-type pre-commit --hook-type pre-push`.
- **Check the git identity before the first commit** in a clone:
  `git config --local --get user.email`.
- **Always update the skills at the end.** When the work is done, and before
  the final reply, update the skill of every module you touched: what was
  built, what was learned, and which roadmap items moved. The index in
  [`.claude/skills/SKILL.MD`](.claude/skills/SKILL.MD) names the skill of each
  module. A short session is not an exception.
- **Plan lifecycle rule.** Active unbuilt or partially built plans live in
  `<owning-skill>/plans/<kebab-name>.md` (excluded from Odoo Articles by
  default). Never store plans under `references/`. When the final PR for a plan
  merges, roll up every settled rule, hook, and operational fact into the owning
  `SKILL.md` or `references/` file in present tense, remove all inbound links
  and `tracks.md` rows to the plan across both repositories, and delete the
  retired plan file. Git history is the permanent archive.
- **500-line `SKILL.md` ceiling.** Keep every `SKILL.md` and `SKILL.MD` file at
  or under 500 lines. Put deep technical specifications, long guides, and
  reference tables in focused files under `<skill>/references/`.
- **YAML frontmatter and Knowledge sync.** Always quote YAML `description:`
  values that contain a colon (`:`) so `parse_frontmatter` never drops
  `sync_to_knowledge: false`. Odoo Articles (`oteny.article`) holds user-facing
  manuals, business workflows, and the glossary. Set `sync_to_knowledge: false`
  on developer skill roots, roadmaps, and developer technical references; AI
  assistants such as Wilma read unsynced `.claude/skills/**/*.md` technical
  references directly from disk.
- **Public-repo privacy gate.** This repository is public. Never commit client
  names, GCP project IDs, bucket names, personal email addresses, IP addresses,
  1Password accounts, or homelab details to any code or `.md` file here. Keep
  client infrastructure and operational notes in the private business
  repository.

## Branches and release order

Work on a feature branch; `main` is what a business's submodule pointer follows.
A business repository upgrades its submodule pointer after this repository's
change is on `main`, and its Odoo upgrades the modules here before its own.
This repository is released before any business's build that depends on the
change.

When a business repository's change depends on a change here, commit both from
the business repository, never this one alone. For radar that is
`python -m riverdeploy commit-with-otenydoo` in `~/oteny/radar`: it commits and
pushes this repository first, then moves radar's pin to the pushed commit and
pushes radar. A commit here that is not pushed is invisible to the business's
pin. On 2026-10-07 a radar test change waited 25 hours on an otenydoo fix that
was committed in this clone but not pushed.

## Tests

See [`README.md`](README.md) "Tests". All modules in this repository run on Odoo
19 Community without Enterprise addons.
