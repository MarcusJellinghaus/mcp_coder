#!/usr/bin/env bash
# Install the Qt system libraries PySide6 needs on the GitHub Actions Ubuntu runners.
# Usage: bash tools/ci_install_qt_libs.sh
#
# Shared by the pylint check (astroid imports the allow-listed PySide6 C
# extensions) and the integration-tests job (hub_ui_integration tests) in
# .github/workflows/ci.yml, so both install the same list.
#
# The runner image ships an apt source for packages.microsoft.com, which can
# lag a new Ubuntu release (403 on 26.04 "resolute") and then fails
# `apt-get update`. None of these packages come from it, so it is removed first.

set -euo pipefail

QT_PACKAGES=(libegl1 libgl1 libxkbcommon0 libfontconfig1 libdbus-1-3)

mapfile -t MS_SOURCES < <(grep -lrs 'packages\.microsoft\.com' /etc/apt/sources.list.d/ || true)
if (( ${#MS_SOURCES[@]} > 0 )); then
  echo "Removing packages.microsoft.com apt sources: ${MS_SOURCES[*]}"
  sudo rm -f -- "${MS_SOURCES[@]}"
fi

sudo apt-get update
sudo apt-get install -y "${QT_PACKAGES[@]}"
