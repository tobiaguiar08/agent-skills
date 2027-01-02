#!/bin/sh
# Type-check the Cline plugin in strict mode against the SDK types that the
# installed Cline CLI ships. TypeScript is fetched into a temporary directory;
# nothing is installed globally. Needs node, npm and the Cline CLI.
set -eu

here=$(CDPATH='' cd -- "$(dirname -- "$0")" && pwd)
cli=$(CDPATH='' cd -- "$(dirname -- "$(readlink -f "$(command -v cline)")")/.." && pwd)
sdk=$cli/node_modules/@cline/sdk
[ -d "$sdk" ] || {
	echo "check-types: @cline/sdk not found under $cli" >&2
	exit 1
}

work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
cd "$work"
npm install --no-audit --no-fund --silent typescript @types/node
mkdir -p node_modules/@cline
ln -s "$sdk" node_modules/@cline/sdk
cp "$here/agent-hooks.ts" plugin.ts
npx tsc --noEmit --strict --target es2022 --module esnext \
	--moduleResolution bundler --skipLibCheck --types node plugin.ts
echo "check-types: ok"
