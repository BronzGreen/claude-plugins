#!/usr/bin/env bash
# SessionStart: one line of context so the common-base rule is in force in every
# project, not only where a CLAUDE.md repeats it. Outside a git repo it speaks only
# in an empty directory: that is where a new project starts.
set -u
NEW="common-base: this looks like the start of a new project. If the user asks to build it on BronzGreen/common-base, /common-base:nieuw-product scaffolds it with common-base's tooling/new-product.sh. Only use that skill when common-base is mentioned."
root=$(git rev-parse --show-toplevel 2>/dev/null) || {
  [ -z "$(ls -A . 2>/dev/null | grep -v '^\.' | head -1)" ] && [ "$PWD" != "$HOME" ] && echo "$NEW"
  exit 0
}
remote=$(git -C "$root" remote get-url origin 2>/dev/null || true)
case "$remote" in
  *[Bb]ron[zZ][gG]reen/common-base*)
    echo "common-base: this IS the BronzGreen/common-base repository. Keep every change product-neutral (no product names, tenants, customer hosts or domain vocabulary; product-specific behaviour is an option with a neutral default), update CHANGELOG.md, and release by tag."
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
    echo "common-base: BronzGreen products are built on BronzGreen/common-base (Go module github.com/bronzgreen/common-base + @bronzgreen/* npm packages + a product template). When the user asks to build on common-base, /common-base:nieuw-product maps what it already provides; only use it when common-base is mentioned." ;;
esac
exit 0
