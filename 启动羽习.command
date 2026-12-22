#!/bin/zsh
cd "${0:A:h}" || exit 1
export PATH="/opt/homebrew/bin:/usr/local/bin:$PATH"
for runtime in "$PWD/.venv/bin/python3" "$HOME/.cache/codex-runtimes/codex-primary-runtime/dependencies/python/bin/python3" "$(command -v python3)";do
  if [[ -x "$runtime" ]] && "$runtime" -c 'import openpyxl' 2>/dev/null;then
    exec "$runtime" scripts/manage.py
  fi
done
open public/index.html
echo '已打开离线版。如需管理清单，请使用带有 openpyxl 的 Python 3。'
