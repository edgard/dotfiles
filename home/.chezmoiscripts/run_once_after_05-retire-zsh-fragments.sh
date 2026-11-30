#!/bin/sh
# Retire only the five unmodified fragments shipped before .zshrc was consolidated.
set -eu

legacy="${CHEZMOI_DEST_DIR:?}/.zsh"
[ -d "$legacy" ] && [ ! -L "$legacy" ] || exit 0
removed=false
while read -r expected name; do
    file="$legacy/$name"
    [ -f "$file" ] && [ ! -L "$file" ] || continue
    checksum=$(shasum -a 256 < "$file")
    if [ "${checksum%% *}" = "$expected" ]; then
        rm -- "$file"
        removed=true
    else
        printf 'Keeping locally modified %s\n' "$file"
    fi
done <<'FILES'
812751c5db518f5e6e79c77ea1cd4274d6ac20ffb6a1a8f20ce52a2245390e4c 00-ghostty.zsh
772e5c6916bda09137ee41a336390c05b59c5377a5070f3097edb3a672e6ab91 01-path.zsh
266b6676d76d08573e0011e401b8d03ecdaf775e4e9749a9b60393a764f81049 02-env.zsh
5c353592d533df46b0a6051974e2ea60f769a5dbeaab6a67f036cefce266e7c9 03-aliases.zsh
37cf054c32229dcb7012e3c48755568ef7d4c9bf94aa1cd9ee1a7556e2f49ca9 04-local.zsh
FILES

if [ "$removed" = true ]; then
    rmdir "$legacy" 2>/dev/null || :
fi
