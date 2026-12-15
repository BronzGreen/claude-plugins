#!/usr/bin/env bash
# SessionStart: one line of context so the common-base rule is in force in every
# project, not only where a CLAUDE.md repeats it. Outside a git repo it speaks only
# in an empty directory: that is where a new project starts.
set -u
NEW="common-base: this looks like the start of a new project. BronzGreen products start ON BronzGreen/common-base, from their first commit: before writing code, choosing a stack or creating files, run /common-base:nieuw-product. It scaffolds the repository with common-base's tooling/new-product.sh (template, compose, pins on the latest release, CI, CLAUDE.md). Do not start from create-next-app, go mod init, another starter kit or a fork of another framework; an agent framework is mounted on top of the scaffold, never used as the starting point. If this is not a Go API / Next.js product (a static site, a script), say so and reuse what applies."
root=$(git rev-parse --show-toplevel 2>/dev/null) || {
  [ -z "$(ls -A . 2>/dev/null | grep -v '^\.' | head -1)" ] && [ "$PWD" != "$HOME" ] && echo "$NEW"
  exit 0
}
remote=$(git -C "$root" remote get-url origin 2>/dev/null || true)
case "$remote" in
  *[Bb]ron[zZ][gG]reen/common-base*)
    echo "common-base: this IS the BronzGreen/common-base repository. Keep every change product-neutral (no product names, tenants, customer hosts or domain vocabulary; product-specific behaviour is an option with a neutral default), add one change file in changes/ instead of a version or a CHANGELOG edit (changes/README.md); the release assigns the version and tags it."
    exit 0 ;;
esac
if grep -qs 'github.com/bronzgreen/common-base' "$root"/go.mod "$root"/*/go.mod \
  || grep -qs '"@bronzgreen/' "$root"/package.json "$root"/*/package.json; then
  echo "common-base: this repo consumes BronzGreen/common-base. Never change common-base code here (no copies, forks or edits of installed @bronzgreen/* or Go module cache files); such changes go to the common-base repo by PR + tag, then a pin bump here. Before building a new helper, component, hook, middleware, client or workflow, check common-base first with /common-base:waar-hoort-dit."
  exit 0
fi
case "$remote" in
  *[Bb]ron[zZ][gG]reen/*|"")
    # No manifest yet and only a handful of files (a README, some docs): the
    # project has not started. A larger repository without one is not a product.
    if [ "$(git -C "$root" ls-files 2>/dev/null | head -21 | wc -l)" -le 20 ] && ! ls "$root"/go.mod "$root"/package.json "$root"/*/go.mod "$root"/*/package.json \
         "$root"/pyproject.toml "$root"/*/pyproject.toml >/dev/null 2>&1; then
      echo "$NEW"
      exit 0
    fi
    echo "common-base: BronzGreen products are built on BronzGreen/common-base (Go module github.com/bronzgreen/common-base + @bronzgreen/* npm packages + a product template). When designing or scaffolding this project or a new feature area, run /common-base:nieuw-product first and reuse what common-base provides instead of rebuilding it." ;;
esac
exit 0
