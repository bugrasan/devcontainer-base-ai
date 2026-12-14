#!/bin/bash
# Wire gopls for Claude Code and Copilot CLI in the base-go image.
# Claude Code: the official gopls-lsp plugin (as pyright, D7).
# Copilot CLI: a user-config server; base-ai-lsp belongs to :base (D14).
set -euo pipefail

# install.sh always runs as root; the config belongs to the container's user.
# https://containers.dev/implementors/features#user-env-var
TARGET_USER="${_REMOTE_USER:-root}"
TARGET_HOME="${_REMOTE_USER_HOME:-/root}"
CLAUDE_PLUGIN="gopls-lsp@claude-plugins-official"
COPILOT_CONFIG="${TARGET_HOME}/.copilot/lsp-config.json"

# Run a command as the target user through a login shell (HOME and PATH
# resolve as at runtime); run it directly if we already are that user.
run_as_user() {
    if [ "$(id -un)" = "${TARGET_USER}" ]; then
        bash -c "$1"
    else
        su - "${TARGET_USER}" -c "$1"
    fi
}

# Fail early with a clear message if a needed binary is missing.
for bin in gopls claude copilot jq; do
    if ! command -v "${bin}" >/dev/null 2>&1; then
        echo "ERROR: '${bin}' not found; build on the :base image with the go Feature." >&2
        exit 1
    fi
done

# Copilot CLI: add the server, keep any user entry of the same name.
# Same schema as the lsp-config Feature writes for the base servers.
mkdir -p "$(dirname "${COPILOT_CONFIG}")"
tmp="$(mktemp "$(dirname "${COPILOT_CONFIG}")/.lsp-config.XXXXXX")"
trap 'rm -f "${tmp}"' EXIT
server='{"gopls": {"command": "gopls", "args": [], "fileExtensions": {".go": "go"}}}'
if [ -f "${COPILOT_CONFIG}" ]; then
    jq --argjson s "${server}" '.lspServers = ($s + (.lspServers // {}))' \
        "${COPILOT_CONFIG}" > "${tmp}"
else
    jq -n --argjson s "${server}" '{lspServers: $s}' > "${tmp}"
fi
# Write through the existing file (keeps owner, mode, and any symlink).
cat "${tmp}" > "${COPILOT_CONFIG}"
if [ "$(id -u)" = 0 ]; then
    chown "${TARGET_USER}" "${COPILOT_CONFIG}"
fi

# Claude Code: the official marketplace is already registered in :base.
run_as_user "claude plugin install '${CLAUDE_PLUGIN}' --scope user"

echo 'Done!'
