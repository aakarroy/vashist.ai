#!/usr/bin/env bash
set -euo pipefail

REPO_URL="https://github.com/aakarroy/vashist.ai.git"
DEFAULT_DIR="${HOME}/vashist.ai"
INSTALL_DIR="${1:-}"

if [ -z "${INSTALL_DIR}" ]; then
    read -r -p "Install folder [${DEFAULT_DIR}]: " entered </dev/tty || true
    INSTALL_DIR="${entered:-$DEFAULT_DIR}"
fi

command -v git >/dev/null 2>&1 || { echo "git is required." >&2; exit 1; }
command -v python3 >/dev/null 2>&1 || { echo "python3 (3.12+) is required." >&2; exit 1; }

if [ -d "${INSTALL_DIR}/.git" ]; then
    echo "Updating existing repository in ${INSTALL_DIR}..."
    git -C "${INSTALL_DIR}" pull --ff-only
elif [ ! -d "${INSTALL_DIR}" ]; then
    mkdir -p "$(dirname "${INSTALL_DIR}")"
    echo "Cloning Vashist AI into ${INSTALL_DIR}..."
    git clone "${REPO_URL}" "${INSTALL_DIR}"
fi

cd "${INSTALL_DIR}"
python3 -m pip install --quiet rich pydantic-settings python-dotenv
python3 "${INSTALL_DIR}/src/cli.py"
