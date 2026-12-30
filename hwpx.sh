#!/bin/sh
# Runs hwpx.mjs. If this computer has no Node.js 22+, downloads a private copy first (no root needed).
#   sh hwpx.sh <command> ...
set -eu
VERSION=v22.23.4
HERE=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
CACHE="$HOME/.cache/hwpx-skill"
NODE="$CACHE/node/bin/node"

fail() {
  echo "INSTALL FAILED: $1" >&2
  echo "NEXT STEP: in a sandbox such as Codex, run the SAME command again with escalated permissions (outside the sandbox); the user only has to approve it. Otherwise check that https://nodejs.org opens, then run the same command again." >&2
  exit 1
}

if command -v node >/dev/null 2>&1 && node -e 'process.exit(parseInt(process.versions.node) >= 22 ? 0 : 1)' 2>/dev/null; then
  NODE=node
elif [ ! -x "$NODE" ]; then
  # SHA-256 values are from nodejs.org SHASUMS256.txt
  case "$(uname -s)-$(uname -m)" in
    Darwin-arm64) P=darwin-arm64; SUM=c9e1dbc748b33ed2d14f42445191ecaf14c56259c7a9a26d0042c49ec2b66428 ;;
    Darwin-x86_64) P=darwin-x64; SUM=efcc2b0db6f94bf53eddb038fe2b370277a042bd29e4f19b8f8e23598795b819 ;;
    Linux-aarch64 | Linux-arm64) P=linux-arm64; SUM=f7a1e486dbc8b286847815b477d4fb5e9fb963ed4489c3e1588853d685f589f9 ;;
    Linux-x86_64) P=linux-x64; SUM=b8492284c76a54baf58d61668dd0e41ee0fc98adabf9503d30f05d08f55b4406 ;;
    *) fail "no Node.js download for $(uname -s) $(uname -m)" ;;
  esac
  echo "Node.js 22+ was not found. Downloading a private copy (about 50 MB) to $CACHE ..." >&2
  WORK="$CACHE/node.tmp$$"
  mkdir -p "$WORK" || fail "cannot write to $CACHE"
  trap 'rm -rf "$WORK"' EXIT
  URL="https://nodejs.org/dist/$VERSION/node-$VERSION-$P.tar.gz"
  if command -v curl >/dev/null 2>&1; then curl -fsSL "$URL" -o "$WORK/node.tgz" || fail "download failed: $URL"
  else wget -qO "$WORK/node.tgz" "$URL" || fail "download failed: $URL"; fi
  if command -v sha256sum >/dev/null 2>&1; then GOT=$(sha256sum "$WORK/node.tgz"); else GOT=$(shasum -a 256 "$WORK/node.tgz"); fi
  [ "${GOT%% *}" = "$SUM" ] || fail "SHA-256 of the download does not match"
  tar -xzf "$WORK/node.tgz" -C "$WORK" || fail "cannot unpack the download"
  rm -rf "$CACHE/node"
  mv "$WORK/node-$VERSION-$P" "$CACHE/node"
  rm -rf "$WORK"
  trap - EXIT
fi
HWPX_SELF="sh \"$HERE/hwpx.sh\"" exec "$NODE" "$HERE/hwpx.mjs" "$@"
