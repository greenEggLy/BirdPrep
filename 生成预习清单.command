#!/bin/zsh
cd "${0:A:h}" || exit 1
export PATH="/opt/homebrew/bin:/usr/local/bin:$PATH"
runtime="$HOME/.cache/codex-runtimes/codex-primary-runtime/dependencies/python/bin/python3"
if [[ ! -x "$runtime" ]]; then
  echo "找不到本机 Codex Python 环境。"
  exit 1
fi
"$runtime" scripts/ebird.py --reveal "$@" || exit 1
echo '表格已保存在项目的 outputs 文件夹，现有课程没有改变。'
