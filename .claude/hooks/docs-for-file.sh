#!/usr/bin/env bash
# PreToolUse hook (Read, Edit, Write): before a source file is read or changed, names the docs of .claude/docs that
# cover it, so they are read first and updated in the same step when the change alters what they describe.
#
# A doc covers a file when its "## Key Files" section names, in backticks, the file's path from the repository root
# (`tools/gdb/symbian.py`) or a folder above it ending in a slash (`tools/gdb/`). The most specific entry wins: an exact
# path over a folder, a deeper folder over a shallower one. More than MAX_DOCS docs at the top: no note (noise).
# The note comes once per file per session, and not when every covering doc was already read in this session (a Read
# of .claude/docs/<doc>.md is recorded). .claude/settings.json starts it only for files under src/, tests/, tools/, templates/, cmake/
# and for the docs. Plain bash 3.2 and POSIX awk (macOS, Git Bash). Only adds context, never blocks: every failure
# exits 0 without output.

MAX_DOCS=4
input=$(cat)

json_field() {
  local re="\"$1\"[[:space:]]*:[[:space:]]*\"([^\"]*)\""

  [[ $input =~ $re ]] && printf '%s' "${BASH_REMATCH[1]}"
}

# Forward slashes, no doubled ones, /c/... as c:/...
normalize() {
  local p=${1//\\//}

  while [[ $p == *//* ]]; do
    p=${p//\/\//\/}
  done

  if [[ $p =~ ^/([a-zA-Z])/(.*)$ ]]; then
    p="${BASH_REMATCH[1]}:/${BASH_REMATCH[2]}"
  fi

  printf '%s' "${p%/}"
}

file=$(json_field file_path)
[[ -z $file ]] && exit 0

root_raw=${CLAUDE_PROJECT_DIR:-$(json_field cwd)}
root=$(normalize "$root_raw")
file=$(normalize "$file")
[[ -z $root ]] && exit 0
shopt -s nocasematch # the hosts' file systems ignore case
[[ $file != /* && $file != [a-z]:/* ]] && file="$root/$file"
[[ $file != "$root"/* ]] && exit 0

rel=${file:${#root}+1}
rel_lc=$(printf '%s' "$rel" | tr '[:upper:]' '[:lower:]')
docs_dir="${root_raw//\\//}/.claude/docs"
[[ -d $docs_dir ]] || exit 0

state_dir="${TMPDIR:-${TEMP:-/tmp}}/symbian-vs-devkit-docs-for-file"
session=$(json_field session_id)
session=${session//[^A-Za-z0-9._-]/_}
state="$state_dir/${session:-nosession}.txt"

if [[ ! -f $state ]]; then
  mkdir -p "$state_dir" 2>/dev/null || exit 0
  find "$state_dir" -type f -mtime +7 -exec rm -f {} + 2>/dev/null
  : > "$state" 2>/dev/null || exit 0
fi

in_state() {
  grep -qxF -- "$1" "$state" 2>/dev/null
}

# A doc read: remember it, nothing to say.
if [[ $rel =~ ^\.claude/docs/([^/]+\.md)$ ]]; then
  in_state "D ${BASH_REMATCH[1]}" || echo "D ${BASH_REMATCH[1]}" >> "$state"
  exit 0
fi

[[ $rel == src/* || $rel == tests/* || $rel == tools/* || $rel == templates/* || $rel == cmake/* ]] || exit 0
in_state "F $rel" && exit 0
echo "F $rel" >> "$state"

docs=$(awk -v rel="$rel_lc" -v max="$MAX_DOCS" '
  FNR == 1 { keys = 0; fence = 0; n = split(FILENAME, part, "/"); doc = part[n] }
  /^```/ { fence = !fence; next }
  fence { next }
  /^## / { keys = ($0 ~ /^## Key Files/); next }
  keys {
    line = $0
    while (match(line, /`[^`]+`/)) {
      t = tolower(substr(line, RSTART + 1, RLENGTH - 2))
      line = substr(line, RSTART + RLENGTH)
      gsub(/\\/, "/", t)
      sub(/^\.\//, "", t)
      score = 0
      if (t == rel) score = 100000
      else if (substr(t, length(t)) == "/" && substr(rel, 1, length(t)) == t) score = length(t)
      if (score > best[doc]) best[doc] = score
    }
  }
  END {
    top = 0
    for (d in best) if (best[d] > top) top = best[d]
    if (top == 0) exit
    count = 0
    for (d in best) if (best[d] == top) count++
    if (count > max) exit
    for (d in best) if (best[d] == top) print d
  }
' "$docs_dir"/*.md 2>/dev/null)

unread=()

while IFS= read -r doc; do
  [[ -z $doc ]] && continue
  in_state "D $doc" && continue
  unread+=("$doc")
done <<< "$docs"

[[ ${#unread[@]} -eq 0 ]] && exit 0

list=
for doc in "${unread[@]}"; do
  list+="${list:+, }\`.claude/docs/$doc\`"
done

note="\`$rel\` is covered by $list. Read "
[[ ${#unread[@]} -gt 1 ]] && note+="them" || note+="it"
note+=" before you change the file; a change that alters what a doc describes updates the doc in the same step."
note=${note//\\/\\\\}
note=${note//\"/\\\"}

printf '{"hookSpecificOutput":{"hookEventName":"PreToolUse","additionalContext":"%s"}}' "$note"
exit 0
