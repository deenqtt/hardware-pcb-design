#!/usr/bin/env bash
# Link this skill into every installed agent's skills folder. Safe to run again.
set -euo pipefail
SRC="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
NAME="$(basename "$SRC")"
for dir in "$HOME/.claude/skills" "$HOME/.codex/skills" "$HOME/.gemini/antigravity/skills"; do
  parent="$(dirname "$dir")"
  [ -d "$parent" ] || { echo "skip  $dir (agent not installed)"; continue; }
  mkdir -p "$dir"
  dst="$dir/$NAME"
  if [ -L "$dst" ]; then
    ln -sfn "$SRC" "$dst"; echo "link  $dst -> $SRC"
  elif [ -e "$dst" ]; then
    echo "keep  $dst (a real folder is there: move it away first, then run again)"
  else
    ln -s "$SRC" "$dst"; echo "link  $dst -> $SRC"
  fi
done
