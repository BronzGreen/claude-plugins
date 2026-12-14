---
name: nieuw-product
description: >-
  Reuse-first design for a new BronzGreen project, product, app, module or
  prototype: inventories what BronzGreen/common-base already provides (auth,
  HTTP envelope, PostgreSQL + migrations, mail, events, storage, UI
  components, design tokens, API/auth clients, CI, the product template) and
  pulls it in instead of rebuilding it. Use whenever someone starts, designs,
  scaffolds or plans a new project or a sizeable new feature area — "start a
  new app", "set up a new repo", "design the architecture for X", "build a
  dashboard/portal/API for Y" — before any code or technical design is
  written, and when bringing an existing BronzGreen repo onto common-base.
  Also use it for the first step of any new repository: "init a repo",
  "git init", "gh repo create", "scaffold", "bootstrap", "kick off project X"
  — it runs common-base's one-command scaffold (tooling/new-product.sh) so
  the repo is on common-base from its first commit.
---

# /common-base:nieuw-product

A new BronzGreen product starts **on** common-base. Nothing it already
provides gets rebuilt, copied or forked.

1. **Get the current common-base.** Use the copy the repo already consumes
   (`go list -m -f '{{.Dir}}' github.com/bronzgreen/common-base`,
   `node_modules/@bronzgreen`), a local clone, or a shallow read-only clone of
   the latest tag: `gh repo clone BronzGreen/common-base "$TMPDIR/common-base" -- --depth 1`.
   Read `README.md`, `CHANGELOG.md`, `template/README.md`, `docs/ci.md` and
   `docs/design-system.md`. Never work from memory: packages get added.
2. **Map the needs.** List what the project needs (login/SSO/MFA, roles,
   multi-tenancy, database, migrations, mail, files, events, background
   jobs, LLM calls, external connectors, UI shell, tables/forms, i18n, PWA,
   CI, e2e). For each, write down the common-base package or component that
   covers it, or "product" when nothing does. Show this table to the user as
   part of the design.
3. **Scaffold with `tooling/new-product.sh`** when it is a new product with
   a Go API and/or a Next.js web app. Do not copy files by hand and do not
   start from `create-next-app`, `go mod init`, another starter kit or a fork
   of another framework: half the repository then has to be rewritten onto
   common-base later.
   ```bash
   CB="${TMPDIR:-/tmp}/common-base-scaffold"
   rm -rf "$CB" && gh repo clone BronzGreen/common-base "$CB" -- -q --depth 1
   bash "$CB/tooling/new-product.sh" <Owner>/<name> --dir <target directory>
   ```
   The script writes `backend/`, `web/`, `compose/`, the `Makefile`,
   `.github/workflows/verify.yml`, `CLAUDE.md` and `.claude/settings.json`,
   renames the module/package/APP, pins the Go module, the `@bronzgreen/*`
   packages and the workflow calls to the latest release, mounts `.ai` and
   commits. The target may be the current repository when it only holds a
   README and docs (those are kept). Add `--create-repo` only when the user
   asked for the GitHub repository to be created: it creates it, pushes, and
   adds it to the organisation secret `GH_PAT`. Read the script's summary and
   finish every line under `NOT DONE` (or tell the user which ones are
   theirs, such as the `GH_PAT` secret). Then prove the start is sound before
   building on it: `make verify`, and `make up && make smoke` when Docker is
   available.
   - If the clone has no `tooling/new-product.sh` (a release before it was
     added), follow the manual steps in `template/README.md` and pin the
     latest Go and npm tags, not the template's own pins.
   - For a different stack (a static site, a script, a mobile app), say so
     to the user, still reuse what applies (design tokens, CI workflows,
     conventions) and name the parts that cannot be reused and why.
   - An agent framework or governance layer (AI-Dev-Team's `.ai`, or any
     other) is mounted **on top of** the scaffold. It is never the starting
     point of the repository.
4. **Pin, don't copy.** Consumers pin a tag: no submodule, no copied files,
   no committed `replace` directive. Product-specific values go in one
   adapter in the product (an options/config file), never in common-base.
5. **Gaps.** For each need with no common-base answer, run
   `/common-base:waar-hoort-dit` on it: a generic gap becomes a common-base PR
   (neutral, an option with a neutral default), everything product-specific
   stays in the product.

Output of the design step: the needs → common-base mapping, the scaffold
result (pins, what is still open), and the list of gaps with their placement
verdict.
