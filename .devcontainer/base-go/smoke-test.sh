#!/bin/bash
# Minimal smoke test for the :base-go image: Go and gopls run, and both
# agents have gopls configured. Runs inside the container as the remote
# user; publish-base-go-image.yml mounts it read-only and runs it with bash.
set -euo pipefail

echo "=== Smoke Test (base-go) ==="
go version
gopls version
copilot lsp list --json | jq -e 'any(.[]; .id == "gopls")' >/dev/null || {
    echo "✗ copilot: gopls not configured"
    exit 1
}
echo "✓ copilot: gopls configured"
claude plugin list --json \
    | jq -e 'any(.[]; .id == "gopls-lsp@claude-plugins-official" and .enabled)' \
    >/dev/null || {
        echo "✗ claude: gopls-lsp@claude-plugins-official missing or disabled"
        exit 1
    }
echo "✓ claude: gopls-lsp@claude-plugins-official enabled"
echo "✓ All checks passed"
