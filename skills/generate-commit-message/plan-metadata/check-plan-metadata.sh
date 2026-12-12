#!/usr/bin/env bash
#
# Scan for planning/process metadata that must not land in code or history.
# Single source of truth for patterns: patterns.txt (see PLAN_METADATA_PATTERNS).
#
# Usage:
#   check-plan-metadata.sh --staged            Scan added lines of git-staged files.
#   check-plan-metadata.sh --message FILE      Scan a commit message file (all + commit scope).
#   check-plan-metadata.sh FILE [FILE...]      Scan whole files.
#
# Exit 0 = clean, 1 = violations found, 2 = usage/setup error.
# Suppress a true positive by adding "plan-metadata-allow" on the offending line.

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)"
PATTERNS="${PLAN_METADATA_PATTERNS:-$SCRIPT_DIR/patterns.txt}"

if [ ! -f "$PATTERNS" ]; then
	echo "plan-metadata: patterns file not found: $PATTERNS" >&2
	exit 2
fi

mode="files"
msgfile=""
case "${1:-}" in
	--staged) mode="staged"; shift ;;
	--message)
		mode="message"
		if [ "$#" -lt 2 ]; then
			echo "plan-metadata: --message needs a file argument" >&2
			exit 2
		fi
		msgfile="$2"; shift 2 ;;
	-h|--help) sed -n '3,13p' "$0"; exit 0 ;;
esac

# Which pattern scopes apply.
if [ "$mode" = "message" ]; then
	scope_ok='^(all|commit)$'
else
	scope_ok='^all$'
fi

RESULTS="$(mktemp)"
WORK="$(mktemp)"
trap 'rm -f "$RESULTS" "$WORK"' EXIT

# Warn (once) about any pattern that isn't valid ERE, so a typo doesn't silently
# disable a rule. A bad pattern is skipped by grep below; this just surfaces it.
validate_patterns() {
	local pscope pid pregex phint rc
	while IFS=$'\t' read -r pscope pid pregex phint; do
		[ -z "${pscope:-}" ] && continue
		case "$pscope" in \#*) continue ;; esac
		rc=0
		printf '' | grep -E -- "$pregex" >/dev/null 2>&1 || rc=$?
		if [ "$rc" -gt 1 ]; then
			echo "plan-metadata: WARNING invalid regex for pattern [$pid]; it will not match" >&2
		fi
	done < "$PATTERNS"
}

# scan_source <label> <path-to-text> <show_lines:0|1>
#   show_lines=1 only for whole-file scans, where line numbers are real. For --staged
#   and --message the text is a synthesized blob, so line numbers would be misleading.
scan_source() {
	local label="$1" path="$2" show_lines="$3"
	local gopt="-IiE"
	[ "$show_lines" = "1" ] && gopt="-nIiE"
	while IFS=$'\t' read -r pscope pid pregex phint; do
		[ -z "${pscope:-}" ] && continue
		case "$pscope" in \#*) continue ;; esac
		[[ "$pscope" =~ $scope_ok ]] || continue
		# grep -I skips binary; matched-line data stays confined to printf %s args.
		grep $gopt -- "$pregex" "$path" 2>/dev/null \
			| grep -vF 'plan-metadata-allow' \
			| while IFS= read -r m; do
				printf '  [%s] %s: %s\n        -> %s\n' "$pid" "$label" "$m" "$phint" >> "$RESULTS"
			done || true
	done < "$PATTERNS"
}

validate_patterns

case "$mode" in
	staged)
		# Added lines of staged files only. -z handles filenames with spaces/newlines.
		mapfile -d '' -t files < <(git diff --cached --name-only -z --diff-filter=ACM)
		top="$(git rev-parse --show-toplevel)"
		for f in "${files[@]:-}"; do
			[ -n "$f" ] || continue
			# The guard's own patterns and tests quote what they ban.
			case "$top/$f" in "$SCRIPT_DIR"/*) continue ;; esac
			git diff --cached -U0 -- "$f" \
				| grep -E '^\+' | grep -vE '^\+\+\+' | sed 's/^+//' > "$WORK" || true
			[ -s "$WORK" ] && scan_source "$f" "$WORK" 0
		done
		;;
	message)
		[ -f "$msgfile" ] || { echo "plan-metadata: message file not found: $msgfile" >&2; exit 2; }
		# AI attribution trailers are banned (Signed-off-by is the only one).
		grep -iE '^[[:space:]]*(claude-session|assisted-by)[[:space:]]*:|^[[:space:]]*co-authored-by:.*(claude|anthropic|openai|copilot|gpt|gemini|cursor)' "$msgfile" \
			| while IFS= read -r line; do
				printf '  [ai-trailer] <commit message>: %s\n        -> AI attribution trailers are banned. Remove the line; commits carry only Signed-off-by.\n' "$line"
			done >> "$RESULTS" || true
		# Strip trailers and git comment lines before scanning the body.
		grep -vE '^(Assisted-by|Signed-off-by|Co-authored-by):' "$msgfile" \
			| grep -vE '^#' > "$WORK" || true
		scan_source "<commit message>" "$WORK" 0
		;;
	files)
		[ "$#" -gt 0 ] || { echo "plan-metadata: no files given" >&2; exit 2; }
		for f in "$@"; do
			[ -f "$f" ] || { echo "plan-metadata: not a file: $f" >&2; continue; }
			scan_source "$f" "$f" 1
		done
		;;
esac

if [ -s "$RESULTS" ]; then
	echo "plan-metadata guard: planning/process metadata must not be committed:" >&2
	echo "" >&2
	cat "$RESULTS" >&2
	echo "" >&2
	echo "Rewrite the wording. If it is a genuine false positive, add 'plan-metadata-allow'" >&2
	echo "on that line, or edit patterns.txt." >&2
	exit 1
fi

exit 0
