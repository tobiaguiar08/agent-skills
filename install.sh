#!/bin/sh
# Link this repo's skills, agents and commands into each agent's config,
# and its command line tools into ~/.local/bin.
# Usage: install.sh [--uninstall]
# Idempotent. Symlinks only: edits in the repo are live in the agent.
# Never replaces a file or directory it did not create: reports a
# conflict and exits non-zero instead.
# Removes links into this repo whose target no longer exists.
# POSIX sh: Linux, macOS, WSL, Git Bash.

set -eu

repo=$(cd "$(dirname "$0")" && pwd -P)
conflicts=0

action=install
case ${1:-} in
"") ;;
--uninstall) action=uninstall ;;
*) echo "usage: $0 [--uninstall]" >&2; exit 2 ;;
esac

[ -n "${HOME:-}" ] || { echo "HOME not set" >&2; exit 1; }

# True when the symlink $1 points into this repo.
ours() {
	case $(readlink "$1") in
	"$repo"/*) return 0 ;;
	*) return 1 ;;
	esac
}

# link <source in repo> <destination path>
link() {
	src=$1 dst=$2
	if [ -L "$dst" ]; then
		if ! ours "$dst"; then
			echo "conflict $dst (links elsewhere)" >&2
			conflicts=$((conflicts + 1))
		elif [ "$action" = uninstall ]; then
			rm "$dst"
			echo "removed $dst"
		elif [ "$(readlink "$dst")" = "$src" ]; then
			echo "ok      $dst"
		else
			rm "$dst"
			ln -s "$src" "$dst"
			echo "relinked $dst"
		fi
	elif [ -e "$dst" ]; then
		[ "$action" = uninstall ] && return 0
		echo "conflict $dst (exists, not a link)" >&2
		conflicts=$((conflicts + 1))
	elif [ "$action" = install ]; then
		ln -s "$src" "$dst"
		echo "linked  $dst"
	fi
}

# Remove links in $1 that point into this repo at something gone.
prune() {
	for l in "$1"/* "$1"/.[!.]*; do
		[ -L "$l" ] || continue
		ours "$l" || continue
		[ -e "$l" ] && continue
		rm "$l"
		echo "pruned  $l"
	done
}

# install_kind <kind> <adapter dir>
install_kind() {
	kind=$1 dir=$2
	[ -d "$dir" ] && prune "$dir"
	[ -d "$repo/$kind" ] || return 0
	if [ ! -d "$dir" ]; then
		[ "$action" = uninstall ] && return 0
		mkdir -p "$dir"
		echo "mkdir   $dir"
	fi
	for item in "$repo/$kind"/*; do
		[ -e "$item" ] || continue
		link "$item" "$dir/$(basename "$item")"
	done
}

# Claude Code: skills, agents and slash commands.
claude() {
	base=$HOME/.claude
	if [ ! -d "$base" ]; then
		echo "skip    claude ($base not found)"
		return 0
	fi
	install_kind skills "$base/skills"
	install_kind agents "$base/agents"
	install_kind commands "$base/commands"
	[ "$action" = install ] || return 0
	if ! grep -qF '<!-- agent-context:begin -->' "$base/CLAUDE.md" 2>/dev/null; then
		echo "warning: agent-context is not wired into $base/CLAUDE.md;" \
			"several skills point to its files. Run its install.sh." >&2
	fi
}

# Shared location read by Cline: skills only.
agents() {
	base=$HOME/.agents
	if [ ! -d "$base" ] && [ ! -d "$HOME/.claude" ] &&
		[ ! -d "$HOME/.cline" ]; then
		echo "skip    agents ($base not found)"
		return 0
	fi
	install_kind skills "$base/skills"
	# Commands for any agent or person, e.g. agent-memory.
	install_kind bin "$HOME/.local/bin"
}

claude
agents

if [ "$conflicts" -gt 0 ]; then
	echo "$conflicts conflict(s): move those paths away and re-run" >&2
	exit 1
fi
