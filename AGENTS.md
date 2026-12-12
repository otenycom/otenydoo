# Otenydoo — working agreements

`CLAUDE.md` at the root is a symlink to this file. Read this file, then
[`.claude/skills/SKILL.MD`](.claude/skills/SKILL.MD), then the skill of the
module you touch.

Knowledge goes into the skill of the module that owns the concept, not into
this file: this file holds only how agents work. Search that skill and the
layers below it before you answer, design or write
([`.claude/skills/SKILL.MD`](.claude/skills/SKILL.MD), "Where knowledge goes").

## What this repository is

Oteny's generic Odoo 19 modules and the Talents a bot reads to work them. A
module here depends only on Odoo and on modules here, never on a business's
module, and no code here names a business's model. A business repository extends
these modules through inheritance and hooks; add hooks here and overrides there.

## Write in Simplified Technical English

User-facing replies, plans, and review comments use Simplified Technical
English: active voice, one idea per sentence, simple tenses, and exact technical
names (paths, models, fields, flags, numbers). Explain why, not only what.
Internal swarm or subagent handoffs, code comments, commit messages, and
existing skill prose are exempt. Hard-wrap committed markdown at 80 columns.

## Rules

- **Never run `git commit` or `git push` unless the user asks.**
- **No agent attribution anywhere.** No `Co-Authored-By` trailer and no
  "generated with" line in commits, PR bodies, code, or docs.
- **Secrets never reach a terminal or a log.** Write secrets to a `0600` file.
- **Public-repo privacy gate.** This repository is public. Never commit client
  names, GCP project IDs, bucket names, personal email addresses, IP addresses,
  1Password accounts, or homelab details to any code or `.md` file here.
- **One business is never the template.** `.git_hooks/customer_template_gate.py`
  refuses business names or models in code, data, help text, and error text.
- **Manifest versions and tests.** Bump `version` in `__manifest__.py` when
  schema, data, or migrations change; add tests under `<module>/tests` and run
  them green on Odoo 19 Community (no Enterprise addons; see
  [`README.md`](README.md) "Tests").
- **Git hooks and identity.** Never pass `--no-verify` or `SKIP=`. Install hooks
  once per clone (`pre-commit install --hook-type pre-commit --hook-type
  pre-push`) and verify `git config --local --get user.email`.
- **Update skills at the end.** Record what was built, learned, or moved in the
  owning skill before your final reply. Follow skill structure, 500-line limits,
  plan lifecycle, and YAML/`sync_to_knowledge` rules in
  [`.claude/skills/SKILL.MD`](.claude/skills/SKILL.MD) and
  [`oteny-knowledge-sync/SKILL.md`](.claude/skills/oteny-knowledge-sync/SKILL.md).

## Branches and release order

Work on a feature branch; `main` is what a consuming business's submodule
pointer follows. Release this repository before any business build that depends
on the change. When a business change depends on a change here, commit and push
both from the business repository (e.g. `python -m riverdeploy
commit-with-otenydoo` in `~/oteny/radar`), so the submodule pin always points to
a pushed commit.
