#!/usr/bin/env bash
# PreToolUse guard (Bash), every project: a repository that is started with
# `go mod init`, create-next-app, `gh repo create` and the like begins beside
# common-base and gets rewritten onto it later. Stops such a command ONCE per
# session and points at the scaffold; the same command passes the second time,
# because not everything is a Go API / Next.js product.
# Exit 2 = blocked (stderr goes back to Claude). Fails open on anything unexpected.
set -u
input=$(cat)
command -v jq >/dev/null 2>&1 || exit 0
cmd=$(printf '%s' "$input" | jq -r '.tool_input.command // empty' 2>/dev/null)
sid=$(printf '%s' "$input" | jq -r '.session_id // empty' 2>/dev/null)
cwd=$(printf '%s' "$input" | jq -r '.cwd // empty' 2>/dev/null)
[ -n "${cmd:-}" ] && [ -n "${sid:-}" ] || exit 0

case "$cmd" in *new-product.sh*) exit 0 ;; esac  # the scaffold itself
B='(^|[;&|[:space:]])'; E='([[:space:]]|$)'
printf '%s' "$cmd" | grep -Eq \
  -e "${B}(go[[:space:]]+mod[[:space:]]+init|git[[:space:]]+init|gh[[:space:]]+repo[[:space:]]+(create|fork)|(npm|pnpm|yarn|bun)[[:space:]]+(init|create)|django-admin[[:space:]]+startproject|cargo[[:space:]]+(init|new)|uv[[:space:]]+init|poetry[[:space:]]+(init|new))${E}" \
  -e "${B}(npx|bunx|pnpm[[:space:]]+dlx)[[:space:]]+(--yes[[:space:]]+|-y[[:space:]]+)?create-[a-z]" \
  || exit 0

# Only where a BronzGreen product could be starting: no remote yet, or a
# BronzGreen remote, and not already on (or being) common-base.
[ -n "${cwd:-}" ] && [ -d "$cwd" ] || cwd=$PWD
if root=$(git -C "$cwd" rev-parse --show-toplevel 2>/dev/null); then
  remote=$(git -C "$root" remote get-url origin 2>/dev/null || true)
  case "$remote" in ""|*[Bb]ron[zZ][gG]reen/*) ;; *) exit 0 ;; esac
  case "$remote" in *[Bb]ron[zZ][gG]reen/common-base*) exit 0 ;; esac
  if grep -qs 'github.com/bronzgreen/common-base' "$root"/go.mod "$root"/*/go.mod \
    || grep -qs '"@bronzgreen/' "$root"/package.json "$root"/*/package.json; then
    exit 0
  fi
fi

state="${TMPDIR:-/tmp}/common-base-plugin"
mkdir -p "$state" 2>/dev/null || exit 0
mark="$state/$(printf '%s' "$sid" | tr -c 'A-Za-z0-9_-' '_').start-guard"
[ -e "$mark" ] && exit 0
: > "$mark" 2>/dev/null || exit 0

cat >&2 <<'MSG'
STOPPED ONCE: this command starts a project beside common-base.
BronzGreen products start ON BronzGreen/common-base, from their first commit. A repository
that begins from go mod init, create-next-app, another starter kit or a fork gets half
rewritten onto common-base later.
  - New product (Go API and/or Next.js web): run /common-base:nieuw-product. It scaffolds the
    repository with common-base's tooling/new-product.sh (template, compose, pins on the latest
    release, CI, CLAUDE.md), also into a repository that only has a README and docs.
  - An agent framework or governance layer is mounted on top of that scaffold; it is never the
    starting point of the repository.
  - Not such a product (a static site, a script, a fork the user asked for, a package inside
    an existing product)? Then run the same command again: this check stops it only once per
    session. Tell the user in one line that the project does not start from the common-base
    template and why.
MSG
exit 2
