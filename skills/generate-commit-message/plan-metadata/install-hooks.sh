#!/usr/bin/env bash
#
# Install/uninstall the plan-metadata git hooks.
#
#   install-hooks.sh                Install into the current repository (.git/hooks).
#   install-hooks.sh --global       Install globally for all repos (via core.hooksPath).
#   install-hooks.sh --global-off    Undo the global install.
#   install-hooks.sh --help
#
# Idempotent and non-destructive: existing hooks are appended to (with a marked
# block), never clobbered; global mode reuses an existing core.hooksPath rather
# than hijacking it. The pi write-hook extension is global and separate — nothing
# per-project to do for it.

set -euo pipefail

# Resolve relative to this script's own location, not a hardcoded ~/.pi/agent
# path, so moving/renaming the whole plan-metadata directory doesn't require
# editing this default (check-plan-metadata.sh always lives next to it).
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
CHECK_DEFAULT="$SCRIPT_DIR/check-plan-metadata.sh"
MANAGED_DIR="${XDG_CONFIG_HOME:-$HOME/.config}/git/hooks"
MARKER="plan-metadata-guard"

usage() { sed -n '3,13p' "$0"; }

install_hook() {
	local hooksdir="$1" name="$2" invocation="$3"
	local file="$hooksdir/$name"
	local block
	block=$(cat <<EOF
# >>> ${MARKER} >>>
_pmg="\${PLAN_METADATA_CHECK:-$CHECK_DEFAULT}"
[ -x "\$_pmg" ] && { "\$_pmg" ${invocation} || exit \$?; }
# <<< ${MARKER} <<<
EOF
)
	if [ -f "$file" ] && grep -q "$MARKER" "$file"; then
		echo "  $name: already installed"
		return
	fi
	if [ -f "$file" ]; then
		printf '\n%s\n' "$block" >> "$file"
		echo "  $name: appended guard to existing hook"
	else
		{ echo '#!/usr/bin/env bash'; echo 'set -e'; echo; echo "$block"; } > "$file"
		echo "  $name: created"
	fi
	chmod +x "$file"
}

remove_block() {
	local file="$1" name; name="$(basename "$file")"
	[ -f "$file" ] || return 0
	if ! grep -q "$MARKER" "$file"; then
		echo "  $name: no guard block"
		return 0
	fi
	local tmp; tmp="$(mktemp)"
	awk -v m="$MARKER" '
		$0 ~ "# >>> " m " >>>" { skip = 1; next }
		$0 ~ "# <<< " m " <<<" { skip = 0; next }
		!skip { print }
	' "$file" > "$tmp"
	# If only shebang/set -e/blank lines remain, the hook was ours to begin with.
	if ! grep -vE '^[[:space:]]*$|^#!|^set -e$' "$tmp" >/dev/null; then
		rm -f "$file"
		echo "  $name: removed (guard-only hook)"
	else
		cat "$tmp" > "$file"
		echo "  $name: guard block removed"
	fi
	rm -f "$tmp"
}

warn_missing_checker() {
	if [ ! -x "$CHECK_DEFAULT" ] && [ -z "${PLAN_METADATA_CHECK:-}" ]; then
		echo "note: checker not found at $CHECK_DEFAULT (hooks fail-open until it exists)" >&2
	fi
}

mode="repo"
case "${1:-}" in
	""|--repo) mode="repo" ;;
	--global) mode="global" ;;
	--global-off|--disable-global) mode="global-off" ;;
	-h|--help) usage; exit 0 ;;
	*) echo "pi-guard-init: unknown option: $1" >&2; usage; exit 2 ;;
esac

case "$mode" in
	repo)
		if ! git rev-parse --is-inside-work-tree >/dev/null 2>&1; then
			echo "pi-guard-init: not inside a git repository" >&2
			exit 1
		fi
		hooksdir="$(git config --get core.hooksPath || true)"
		[ -n "$hooksdir" ] || hooksdir="$(git rev-parse --git-path hooks)"
		mkdir -p "$hooksdir"
		echo "Installing plan-metadata hooks into: $hooksdir"
		install_hook "$hooksdir" "pre-commit" "--staged"
		install_hook "$hooksdir" "commit-msg" '--message "$1"'
		warn_missing_checker
		echo "Done."
		;;

	global)
		existing="$(git config --global --get core.hooksPath || true)"
		if [ -n "$existing" ]; then
			hooksdir="${existing/#\~/$HOME}"
			echo "Reusing existing global core.hooksPath: $hooksdir"
		else
			hooksdir="$MANAGED_DIR"
			mkdir -p "$hooksdir"
			git config --global core.hooksPath "$hooksdir"
			echo "Set global core.hooksPath -> $hooksdir"
		fi
		mkdir -p "$hooksdir"
		install_hook "$hooksdir" "pre-commit" "--staged"
		install_hook "$hooksdir" "commit-msg" '--message "$1"'
		warn_missing_checker
		echo "Done (global)."
		echo "note: git uses ONLY this hooks dir for every repo — a repo's own" >&2
		echo "      .git/hooks will not run while core.hooksPath is set." >&2
		;;

	global-off)
		existing="$(git config --global --get core.hooksPath || true)"
		if [ -z "$existing" ]; then
			echo "No global core.hooksPath is set; nothing to disable."
			exit 0
		fi
		hooksdir="${existing/#\~/$HOME}"
		echo "Removing plan-metadata hooks from: $hooksdir"
		remove_block "$hooksdir/pre-commit"
		remove_block "$hooksdir/commit-msg"
		if [ "$hooksdir" = "$MANAGED_DIR" ]; then
			git config --global --unset core.hooksPath && echo "Unset global core.hooksPath."
			rmdir "$hooksdir" 2>/dev/null && echo "Removed empty $hooksdir." || true
		else
			echo "Left your global core.hooksPath ($hooksdir) in place; removed only the guard blocks."
		fi
		echo "Done."
		;;
esac
