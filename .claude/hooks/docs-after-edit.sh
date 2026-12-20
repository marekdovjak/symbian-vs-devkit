#!/usr/bin/env bash
# Stop hook: when the working tree has changed sources (src/, tests/, tools/, templates/, the CMake files) and no doc was touched
# after them (.claude/docs, .claude/rules, CLAUDE.md, AGENTS.md), keeps the turn going once and asks for the docs
# check. "Once": the same set of changes (paths and contents) is asked about once per session, and never while
# Claude Code is already continuing because of a Stop hook. A change that needs no doc, or changes that are not the
# agent's own, are answered in one line and the turn ends.
# Plain bash 3.2 and git (macOS, Git Bash). Never fails the turn: every failure exits 0 without output.

input=$(cat)

[[ $input =~ \"stop_hook_active\"[[:space:]]*:[[:space:]]*true ]] && exit 0

json_field() {
  local re="\"$1\"[[:space:]]*:[[:space:]]*\"([^\"]*)\""

  [[ $input =~ $re ]] && printf '%s' "${BASH_REMATCH[1]}"
}

root=${CLAUDE_PROJECT_DIR:-$(json_field cwd)}
root=${root//\\\\/\/}
root=${root//\\//}
cd "$root" 2>/dev/null || exit 0
git rev-parse --is-inside-work-tree >/dev/null 2>&1 || exit 0

changed=()
present=()

while IFS= read -r line; do
  path=${line:3}
  [[ $path == *" -> "* ]] && path=${path##* -> }
  path=${path#\"}
  path=${path%\"}

  case $path in
    src/* | tests/* | tools/* | templates/* | cmake/* | CMakeLists.txt | */CMakeLists.txt | CMakePresets.json) ;;
    *) continue ;;
  esac

  changed+=("$path")
  [[ -f $path ]] && present+=("$path")
done < <(git status --porcelain=v1 -uall 2>/dev/null)

[[ ${#changed[@]} -eq 0 ]] && exit 0

# Docs touched after the newest changed source: the check was done.
if [[ ${#present[@]} -gt 0 ]]; then
  newest=${present[0]}

  for f in "${present[@]}"; do
    [[ $f -nt $newest ]] && newest=$f
  done

  for doc in .claude/docs/*.md .claude/rules/*.md CLAUDE.md AGENTS.md; do
    [[ -f $doc && $doc -nt $newest ]] && exit 0
  done
fi

# The same changes were asked about already in this session.
signature=$({
  printf '%s\n' "${changed[@]}"
  [[ ${#present[@]} -gt 0 ]] && git hash-object -- "${present[@]}"
} 2>/dev/null | git hash-object --stdin 2>/dev/null)
[[ -z $signature ]] && exit 0

state_dir="${TMPDIR:-${TEMP:-/tmp}}/symbian-vs-devkit-docs-after-edit"
session=$(json_field session_id)
session=${session//[^A-Za-z0-9._-]/_}
state="$state_dir/${session:-nosession}.txt"
mkdir -p "$state_dir" 2>/dev/null || exit 0
find "$state_dir" -type f -mtime +7 -exec rm -f {} + 2>/dev/null
grep -qxF -- "$signature" "$state" 2>/dev/null && exit 0
echo "$signature" >> "$state" 2>/dev/null || exit 0

list=
shown=0

for f in "${changed[@]}"; do
  if [[ $shown -lt 8 ]]; then
    list+="${list:+, }\`$f\`"
  fi
  shown=$((shown + 1))
done

[[ $shown -gt 8 ]] && list+=" and $((shown - 8)) more"

reason="Sources changed and no doc was updated after them: $list. Before you finish, check the docs that cover them"
reason+=" (\`.claude/rules/docs-index.md\`, the docs' \`## Key Files\`) and update what the change altered: behaviour,"
reason+=" names, files, defaults; a new area gets its doc and its line in the index. If no doc needs a change, or these"
reason+=" changes are not yours, say so in one line and finish."
reason=${reason//\\/\\\\}
reason=${reason//\"/\\\"}

printf '{"decision":"block","reason":"%s"}' "$reason"
exit 0
