#!/bin/bash
set -e
umask 077
base="$HOME/Library/Application Support/GameCareer"
current="$HOME/Applications/.GameCareer/current"
root="$(cd "$(dirname "$0")/.." && pwd)"
case "$(uname -m)" in
  arm64) brewbin="/opt/homebrew/bin:/usr/local/bin" ;;
  *) brewbin="/usr/local/bin:/opt/homebrew/bin" ;;
esac
export PATH="$brewbin:/Library/Frameworks/Python.framework/Versions/3.12/bin:$PATH"
unset PYTHONHOME PYTHONPATH DATABASE_URL GAMECAREER_HOME
case "$1" in
  logs|data)
    if [ "$1" = logs ]; then base="$base/logs"; fi
    mkdir -p "$base"
    exec /usr/bin/open "$base" ;;
  backup|stop|restore)
    if [ ! -x "$current/backend/.venv/bin/python" ]; then
      echo "Please run Install GameCareer.command first."
      exit 1
    fi
    exec "$current/backend/.venv/bin/python" "$current/mac/manage.py" "$1" ;;
  install|update) ;;
  *) exit 1 ;;
esac
echo "GameCareer • macOS $(sw_vers -productVersion) • $(uname -m)"
if command -v brew >/dev/null; then
  prefix="$(brew --prefix)"
  export PATH="$prefix/opt/node@24/bin:$prefix/opt/python@3.12/bin:$PATH"
  echo "Homebrew detected at $prefix"
else
  echo "Homebrew is optional. If needed, get it from https://brew.sh"
fi
if ! command -v git >/dev/null || { [ "$(command -v git)" = /usr/bin/git ] && ! xcode-select -p >/dev/null 2>&1; }; then
  echo "Git is needed for updates. Install Apple's Command Line Tools with xcode-select --install or use Homebrew Git."
  if [ "$1" = update ]; then exit 1; fi
else
  git --version
fi
missing=()
if ! command -v python3.12 >/dev/null; then missing+=(python@3.12); fi
if ! command -v npm >/dev/null || ! node -e 'const [a,b]=process.versions.node.split(".").map(Number);process.exit(+(a<22 || (a===22 && b<12)))' 2>/dev/null; then
  missing+=(node@24)
fi
if [ "${#missing[@]}" -gt 0 ]; then
  echo "Missing dependencies: ${missing[*]}"
  if command -v brew >/dev/null; then
    read -r -p "Install these with Homebrew now? [y/N] " answer
    case "$answer" in
      y|Y) brew install "${missing[@]}"; hash -r ;;
      *) echo "Install the missing tools and double-click this command again."; exit 1 ;;
    esac
  else
    echo "Install Python 3.12 from python.org and Node.js 24 from nodejs.org if missing."
    echo "Then double-click this command again."
    exit 1
  fi
fi
python3.12 --version
node --version
if ! command -v gpg >/dev/null && [ "$1" = install ]; then
  echo "Only encrypted recovery needs GnuPG. A fresh installation can skip this."
  if command -v brew >/dev/null; then
    read -r -p "Install GnuPG for encrypted recovery using Homebrew? [y/N] " answer
    case "$answer" in y|Y) brew install gnupg ;; esac
  else
    echo "For encrypted recovery, install GnuPG from gnupg.org first."
  fi
fi
exec python3.12 "$root/mac/manage.py" "$1"
