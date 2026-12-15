---
name: release-sweep
description: >-
  Finishes common-base releases after a human has merged the change: runs the
  release script on the pending change files (it assigns the version and
  writes the CHANGELOG entry), lands that as a release PR, tags the merged
  release commit (release.yml then publishes the Go module and the
  @bronzgreen/* npm packages), opens the pilot consumer's pin-bump PR and waits
  for it to go green, then opens the product pin-bump PRs that the released
  PRs listed under "Consumers waiting". Use at the start of every sprint-loop
  run, when someone says "release common-base", "the common-base PR is merged,
  now what", or "bump common-base", and whenever /common-base:upstream-pr work
  has been merged. Safe to run when there is nothing to do. Never merges a
  product PR; the pilot pin-bump PR merges itself through GitHub auto-merge
  once its CI is green.
---

# /common-base:release-sweep

Recipe C-7 after the merge: **release PR → tag → pilot PR green → product pins**.
The human's merge of a common-base PR with a change file is the approval to
release it; this skill does the mechanical rest so nobody has to remember the
order. The version is not in the merged PR: `tooling/release.sh` in common-base
assigns it from the pending change files (`changes/README.md` there). One
release takes every pending change file.

**It never merges a PR itself.** It tags, because tagging a merged, reviewed
change is the release step that merge approved. Two PRs may land without a
human reading them, both only through GitHub auto-merge and the required
checks: the release PR in common-base, whose content the Gates job proves is
exactly the release script's output, and the pilot pin-bump PR, which changes
nothing but pins and whose CI is its review. Every product PR still waits for
a human.

## 1. Anything to release?

```bash
W="${TMPDIR:-/tmp}/common-base-sweep"
rm -rf "$W" && gh repo clone BronzGreen/common-base "$W" -- -q
cd "$W"
```

**a. A merged release without its tags.** Every `## vX.Y.Z` heading in
`CHANGELOG.md` above the highest `vX.Y.Z` tag of the release line
(`git tag --sort=-v:refname | head -1`) is released but not tagged: a release
PR the last sweep left for a human to merge, or an entry written by hand
before change files existed. Tag each on the commit that added it
(`git log -1 --format=%H -G '^## vX\.Y\.Z( |$)' -- CHANGELOG.md`), with the Go
tag its heading names (`(Go: vA.B.C)`) on the same commit, as in step 3. Then
continue.

**b. Pending change files.**

```bash
bash tooling/release.sh plan
```

- `nothing to release` → go to step 5 anyway: a product bump may still be
  waiting from an earlier sweep that stopped.
- Otherwise it prints the release: `release vX.Y.Z`, `go vA.B.C` (only when the
  Go module changed), one `change <file> <commit> <PR number> <level>` line per
  change file in merge order, the `tag` lines, then the CHANGELOG entry.

Stop and report (do not release) when:
- `release.sh` fails: a malformed or uncommitted change file, a tag that
  already exists, `web/NPM_MAJOR` out of step. It writes nothing; the fix is a
  normal common-base PR;
- the default branch's CI (`verify.yml`) is not green on its tip.

## 2. Release PR

`main` only takes up-to-date, green pull requests, so the release is a PR on
the fixed branch `release/next`:

```bash
git switch -C release/next origin/main
bash tooling/release.sh apply | tee "$W.facts"
git commit -qam "release: vX.Y.Z (Go: vA.B.C)"     # "(Go: …)" only with a go line
git push -f origin release/next
```

Open it (or, when a `release/next` PR is already open, update its title and
body): title as the commit; body = the CHANGELOG entry, then the released PRs
(`#N` per `change` line) and the `tag` lines. Then:

- turn on auto-merge (`gh pr merge <n> --auto --squash`); if the repository
  refuses auto-merge (setting off), leave the PR for a human, say so in the
  report, and stop here: the next sweep tags it in step 1a;
- if `main` moves before it lands, the release PR goes red in the Gates job
  (`Change file`) and cannot merge: run this step again. Regenerating takes the
  new change file into the same release and may change the version;
- never edit the release PR by hand: the gate accepts only the script's output.

## 3. Tag

Once the release PR is merged:

```bash
SHA=$(gh pr view <n> -R BronzGreen/common-base --json mergeCommit --jq .mergeCommit.oid)
git fetch -q origin && git show "$SHA:CHANGELOG.md" | grep -m1 '^## v'   # the planned heading
```

Wait until `verify` concluded `success` on `$SHA` (`gh api
repos/BronzGreen/common-base/commits/$SHA/check-runs?check_name=verify`);
`release.yml` refuses a tag on a commit without it. Then create every `tag`
line of the plan on that one commit:

```bash
for T in vX.Y.Z vA.B.C; do git tag -a "$T" -m "$T" "$SHA"; done
git push origin vX.Y.Z vA.B.C
```

Wait for `release.yml` on each tag (`gh run list -R BronzGreen/common-base
--workflow release.yml --limit 2`, then `gh run watch <id>`). The release-line
tag publishes the npm packages; the Go tag publishes nothing (the tag is the Go
release; its npm job skips). A product cannot install the version before the run
is green. A red release run stops the sweep: report the failed job, do not
delete the tag.

Below, `$TOP` is the release-line tag (`vX.Y.Z`) and `$GO` the Go tag the
module pins: this release's `go` line, or, when the release has none, the
highest Go tag already released (the Go pin then does not move).

## 4. The pilot consumer first (`BronzGreen/BG-cvs`)

In a fresh clone of `BronzGreen/BG-cvs` (`bronzgreen/cvs` is archived), branch
`chore/common-base-$TOP`:
- `backend/go.mod`: `go get github.com/bronzgreen/common-base@$GO && go mod tidy`
  (needs `GOPRIVATE=github.com/bronzgreen/*` and git auth to GitHub);
- `web/package.json`: every `@bronzgreen/*` pin to the new version, then
  `npm install` to refresh the lockfile (needs `GH_PAT=$(gh auth token)` with
  `read:packages`);
- every `uses: BronzGreen/common-base/...@vX` reference in `.github/workflows`
  to `$TOP`.

Run its checks, open the PR with the CHANGELOG entries in the body, and wait for
its CI (`gh pr checks <n> --watch`). **Red pilot CI stops the sweep before any
other product pins**: report the failure; fixing the pilot is a normal change
in that repository. Turn on auto-merge as soon as the PR is open, so it lands
the moment its CI is green:

```bash
gh pr merge <n> -R BronzGreen/BG-cvs --auto --squash --delete-branch
```

Its `main` requires the `verify` check, which only passes when the Go, vuln and
web jobs all pass, so auto-merge cannot skip a red job. Only ever enable it on
the sweep's own `chore/common-base-*` PR, and only when the diff is limited to
pins and lockfiles (`go.mod`, `go.sum`, `package.json`, `package-lock.json`,
workflow `uses:` refs); anything else in the diff means a human merges it. If
the repo refuses auto-merge (setting off), leave the PR for a human and say so.
Green means continue.

## 5. Product bumps

The released PRs are the `#N` of the release PR's `change` lines (or, from git:
the change files the release commit removed, each traced to the commit that
added it, whose title ends in `(#N)`). Collect the `## Consumers waiting` lines
from the body of each of those PRs (and from earlier releases whose product
bump has no open or merged PR yet). The PR body is the one place they live;
change files never name consumers:

```
- repo: BronzGreen/BRIDGE | card: <board id> | wire: <what to do>
```

Per product repo, open **one** PR that bumps every pin (Go module to `$GO`,
`@bronzgreen/*` and workflow `uses:` refs to `$TOP`) and does each listed
`wire:` item. Work in an
isolated checkout (a worktree subagent, never the human's live tree) from the
product's integration branch, and use the product's own landing path (BRIDGE:
the `/commit` skill, PR into `dev`). Read every CHANGELOG entry between the
product's current pin and `$TOP`: a bump can carry other releases' behaviour
changes, and those belong in the PR body under `## Reviewer must decide`.

**Runner-group allowlist.** A self-hosted runner group can be restricted to an
explicit list of workflow refs (BRIDGE's `bridge-box-deploy` is). A job that
calls a common-base reusable workflow at a tag that is not on that list stays
`queued` forever, with an idle runner and no error (2026-12-10: the acceptance
deploy hung on `container-build.yml@v2.13.4`). So, for every bump that moves a
workflow `uses:` ref, before the PR is promoted any further:

```bash
ORG=BronzGreen
gh api orgs/$ORG/actions/runner-groups --jq '.runner_groups[]|select(.restricted_to_workflows)|.id' |
while read -r G; do
  gh api orgs/$ORG/actions/runner-groups/$G > "$W/rg-$G.json"
  python3 - "$W/rg-$G.json" "$TOP" > "$W/rg-$G-patch.json" <<'EOF'
import json, re, sys
g = json.load(open(sys.argv[1])); top = sys.argv[2].lstrip("v")
w = g["selected_workflows"]
pat = re.compile(r"^(BronzGreen/common-base/\.github/workflows/[^@]+)@refs/tags/v")
for base in sorted({m.group(1) for r in w if (m := pat.match(r))}):
    ref = f"{base}@refs/tags/v{top}"
    if ref not in w: w.append(ref)
print(json.dumps({"restricted_to_workflows": True, "selected_workflows": w}))
EOF
  gh api -X PATCH orgs/$ORG/actions/runner-groups/$G --input "$W/rg-$G-patch.json" >/dev/null
done
```

It only adds the new tag of a common-base workflow that group already allows;
it never adds a workflow, a branch ref or another repository, and never removes
an entry (old tags stay until a human prunes them). It needs an org-admin `gh`
token (`admin:org`); without one, list the missing refs in the report and in
the product PR body under `## Reviewer must decide`, so a human adds them before
the bump reaches a branch that deploys. Report each ref added.

The PR body lists the cards it completes. The caller (for BRIDGE, the
sprint-loop orchestrator) moves those cards on once the PR is open.

## 6. Report

One line per step: the release PR (or why none), the tags pushed (or why not),
the release runs, the pilot PR and its CI,
each product PR, the runner-group refs added (or missing), and the cards it completes. Nothing merged.
