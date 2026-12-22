#!/usr/bin/env bash
# Install a shared skill for Codex and Antigravity, plus a link for Claude Code.
set -euo pipefail

src="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"
name=hardware-pcb-design

link_skill() {
  local dir="$1" dst
  dst="$dir/$name"
  if [[ -e "$dst" || -L "$dst" ]]; then
    printf 'keep  %s\n' "$dst"
    return
  fi
  mkdir -p -- "$dir"
  ln -s -- "$src" "$dst"
  printf 'link  %s -> %s\n' "$dst" "$src"
}

link_skill "$HOME/.agents/skills"
if [[ -d "$HOME/.claude" ]]; then
  link_skill "$HOME/.claude/skills"
fi
