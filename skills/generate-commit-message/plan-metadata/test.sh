#!/usr/bin/env bash
#
# Parity + behaviour test for the plan-metadata guard.
# Asserts the shell (grep -E) path and the JS (RegExp) path agree on the same
# patterns.txt, and that known positives/negatives classify as expected.
# Exit 0 = all pass, 1 = any failure.

set -euo pipefail
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
CHECK="$SCRIPT_DIR/check-plan-metadata.sh"
PATTERNS="$SCRIPT_DIR/patterns.txt"

# Expected all-scope hits (must be flagged) and misses (must not be).
POSITIVES=("# Layer-0 heading" "const phase1 = 1" "handled in step_3" "config_old.json" "status: wip")
NEGATIVES=("network layer 3 header" "3-phase motor control" "for (step = 0; step < 4; step++)" "the old config" "swiping left" "backup/<branch>-<short-old-head>")

# JS classifier: prints "hit" or "miss" for stdin, using only all-scope patterns.
js_classify() {
	PATTERNS="$PATTERNS" node --input-type=module -e '
		import { readFileSync } from "node:fs";
		const raw = readFileSync(process.env.PATTERNS, "utf8");
		const pats = [];
		for (const line of raw.split("\n")) {
			if (!line.trim() || line.startsWith("#")) continue;
			const [scope, id, regex] = line.split("\t");
			if (scope !== "all" || !id || !regex) continue;
			pats.push(new RegExp(regex, "i"));
		}
		const text = readFileSync(0, "utf8");
		const hit = text.split("\n").some((l) => !l.includes("plan-metadata-allow") && pats.some((r) => r.test(l)));
		process.stdout.write(hit ? "hit" : "miss");
	'
}

# Shell classifier via the real CLI in files mode.
sh_classify() {
	local tmp; tmp="$(mktemp)"; printf '%s\n' "$1" > "$tmp"
	if "$CHECK" "$tmp" >/dev/null 2>&1; then echo "miss"; else echo "hit"; fi
	rm -f "$tmp"
}

fails=0
check() {
	local text="$1" expect="$2"
	local sh js; sh="$(sh_classify "$text")"; js="$(printf '%s' "$text" | js_classify)"
	if [ "$sh" != "$expect" ] || [ "$js" != "$expect" ]; then
		echo "FAIL expect=$expect sh=$sh js=$js :: $text"
		fails=$((fails + 1))
	fi
	if [ "$sh" != "$js" ]; then
		echo "PARITY MISMATCH sh=$sh js=$js :: $text"
		fails=$((fails + 1))
	fi
}

for t in "${POSITIVES[@]}"; do check "$t" "hit"; done
for t in "${NEGATIVES[@]}"; do check "$t" "miss"; done

# Suppression must win in both engines.
check "# Layer-0 heading  plan-metadata-allow" "miss"

# Commit messages: AI attribution trailers fail, a human co-author and a sign-off pass.
msg_check() {
	local text="$1" expect="$2" got tmp; tmp="$(mktemp)"; printf 'x: subject\n\n%s\n' "$text" > "$tmp"
	if "$CHECK" --message "$tmp" >/dev/null 2>&1; then got=miss; else got=hit; fi
	rm -f "$tmp"
	[ "$got" = "$expect" ] || { echo "FAIL message expect=$expect got=$got :: $text"; fails=$((fails + 1)); }
}
msg_check "Co-Authored-By: Claude Opus <noreply@anthropic.com>" hit
msg_check "Claude-Session: 1234" hit
msg_check "Assisted-by: some-tool" hit
msg_check "Co-authored-by: Jane Doe <jane@example.com>" miss
msg_check "Signed-off-by: Jane Doe <jane@example.com>" miss

if [ "$fails" -eq 0 ]; then
	echo "plan-metadata: all tests passed"
else
	echo "plan-metadata: $fails failure(s)"
	exit 1
fi
