#!/usr/bin/env bash
# Wano Archive bootstrap: works from a checkout or through curl | bash.
set -euo pipefail

if [[ ${1:-} == "--help" ]]; then
  cat <<'HELP'
Install Wano Archive — Zoro theme for Omarchy Folio.
Usage: ./install.sh [--no-deps] [--force]
Missing build packages are installed through `omarchy pkg add`.
After installation: wano-archive --help
HELP
  exit 0
fi

for task_command in python3 git; do
  if ! command -v "$task_command" >/dev/null 2>&1; then
    if [[ " $* " == *" --no-deps "* ]]; then
      echo "Missing $task_command. Run: omarchy pkg add python git" >&2
      exit 1
    fi
    command -v omarchy >/dev/null 2>&1 || { echo "Omarchy is required." >&2; exit 1; }
    omarchy pkg add python git
    break
  fi
done

task_source=${BASH_SOURCE[0]:-}
if [[ -n $task_source && -f $task_source ]]; then
  task_root=$(cd -- "$(dirname -- "$task_source")" && pwd)
  if [[ -f $task_root/wano_archive/cli.py ]]; then
    exec python3 "$task_root/main.py" install "$@"
  fi
fi

task_temporary=$(mktemp -d -t wano-install.XXXXXXXX)
trap 'rm -rf -- "$task_temporary"' EXIT
git clone --depth 1 https://github.com/Rohan-Dh/omarchy-zoro-theme.git "$task_temporary/source"
python3 "$task_temporary/source/main.py" install "$@"
