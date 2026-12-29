#!/usr/bin/env bash
# Wählt die Schwerpunkte des Claude-Reviews für einen Pull Request (Workflow claude-code-review.yml).
#
# Aufruf: claude-review-areas.sh <base-sha> <head-sha> [<geprüfter-sha>]
#   base-sha     Stand von main (pull_request.base.sha)
#   head-sha     neuer Stand des PRs
#   geprüfter-sha  letzter Stand, den das Review schon vollständig geprüft hat (leer = erster Lauf)
# Ausgabe (stdout): JSON-Liste der Schwerpunkte, z.B. ["implementierung","ui-bedienung"]
# In GitHub Actions kommt im Folgelauf der gültige geprüfte Stand als "reviewed" nach $GITHUB_OUTPUT.
#
# Ein Schwerpunkt läuft, wenn eine Datei des PRs (Diff gegen den Merge-Base mit main) auf seine Pfade passt. Im
# Folgelauf zählen nur PR-Dateien, die sich seit dem geprüften Stand geändert haben - ein Merge von main, der die
# Dateien des PRs nicht berührt, startet also kein Review, und ein Push auf eine Datei startet nur die Schwerpunkte,
# zu denen sie gehört. Pfade als git-Pathspecs (glob); Dateiname = Prüfauftrag in .github/claude-review/.
set -euo pipefail
# sort und comm brauchen dieselbe Reihenfolge, unabhängig von der Sprache des Runners.
export LC_ALL=C

# Umlaute in Dateinamen unverändert ausgeben
git() { command git -c core.quotePath=false "$@"; }

base=$1
head=$2
reviewed=${3:-}

# Pfade je Schwerpunkt
specs_for() {
  case $1 in
    implementierung) echo ':(glob)** :(exclude,glob)**/*.md :(exclude,glob)docs/** :(exclude)LICENSE' ;;
    sicherheit) echo ':(glob)src/** :(glob)spk/** :(glob)tools/** :(glob).github/workflows/** :(glob).github/scripts/** build.sh requirements.txt' ;;
    datenschutz) echo ':(glob)src/** :(glob)spk/** :(glob)tests/** :(glob)docs/** :(glob)openspec/** README.md' ;;
    ui-bedienung) echo ':(glob)src/ki_ablage/ui.html :(glob)src/ki_ablage/web.py :(glob)src/ki_ablage/engine.py :(glob)src/ki_ablage/drive.py :(glob)src/ki_ablage/haiku.py :(glob)spk/ui/**' ;;
    dokumentation) echo ':(glob)**' ;;
  esac
}
order=(implementierung sicherheit datenschutz ui-bedienung dokumentation)

merge_base=$(git merge-base "$base" "$head")

# Änderung einer Datei zwischen zwei Ständen, ohne Zeilennummern und Kontext. --binary: auch ausgetauschte Bilder zählen.
# Eine nur an andere Stelle verschobene Zeile gilt als unverändert, sonst löste jeder Merge von main ein Review aus.
pr_lines() {
  git diff -U0 --binary --no-renames "$1" "$2" -- "$3" | grep -avE '^(diff --git |index [0-9a-f]+\.\.|@@ )' || true
}

# Folgelauf nur, wenn der geprüfte Stand noch in der Geschichte des PRs liegt (nach einem Force-Push: alles neu)
incremental=false
changed=""
if [[ -n "$reviewed" ]] && git cat-file -e "$reviewed^{commit}" 2>/dev/null \
    && git merge-base --is-ancestor "$reviewed" "$head"; then
  incremental=true
  # Der Review-Job bekommt denselben geprüften Stand, nach dem hier ausgewählt wird
  if [[ -n "${GITHUB_OUTPUT:-}" ]]; then echo "reviewed=$reviewed" >> "$GITHUB_OUTPUT"; fi
  # Eine Datei gilt als geändert, wenn sich ihr PR-Diff (die geänderten Zeilen gegenüber main) geändert hat - nicht
  # schon, weil ein Merge von main sie mitgebracht hat
  reviewed_base=$(git merge-base "$base" "$reviewed")
  changed=$(git diff --name-only --no-renames "$reviewed" "$head" | sort | while read -r file; do
    if [[ "$(pr_lines "$reviewed_base" "$reviewed" "$file")" != "$(pr_lines "$merge_base" "$head" "$file")" ]]; then
      echo "$file"
    fi
  done)
  echo "Folgelauf: geändert seit $reviewed: $(echo "$changed" | grep -c . || true) Datei(en)" >&2
else
  echo "Erster Lauf (kein geprüfter Stand)" >&2
fi

selected=()
for area in "${order[@]}"; do
  read -r -a specs <<< "$(specs_for "$area")"
  files=$(git diff --name-only --no-renames "$merge_base" "$head" -- "${specs[@]}" | sort)
  if $incremental; then
    files=$(comm -12 <(echo "$files") <(echo "$changed"))
  fi
  if [[ -n "$(echo "$files" | grep . || true)" ]]; then
    selected=(${selected[@]+"${selected[@]}"} "$area")
    echo "$area: $(echo "$files" | grep -c .) Datei(en)" >&2
  fi
done

json=""
for area in ${selected[@]+"${selected[@]}"}; do json="${json}${json:+,}\"$area\""; done
echo "[$json]"
