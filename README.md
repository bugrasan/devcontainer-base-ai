# devcontainer-base-ai

A ready-to-run container with multiple AI coding agents, so they work in their own isolated environment instead of directly on your desktop with sensitive data.
It ships **Claude Code** and **GitHub Copilot CLI**, with **[herdr](https://github.com/bugrasan/devcontainers-features/tree/main/src/herdr)** to orchestrate agent sessions in the terminal.
Preinstalled language servers for common programming languages give the agents code intelligence, such as go-to-definition and find-references.
Agents then look up a symbol instead of searching and reading whole files, which makes them more capable and saves tokens.
Use the container as your daily agent environment, or as the starting point for a locked-down agent runtime, such as [sandbox-container](https://github.com/bugrasan/sandbox-container).

```text
ghcr.io/bugrasan/devcontainer-base-ai/base:latest
```

The image is multi-arch: amd64 and arm64.

This is a personal project, shared as is.
Its defaults suit the maintainer's workflow; review them before you adopt it.

## Contents

- [Quick start](#quick-start)
  - [Prerequisites](#prerequisites)
  - [With Podman or Docker](#with-podman-or-docker)
  - [Connect with herdr](#connect-with-herdr)
  - [With the devcontainer CLI or VS Code](#with-the-devcontainer-cli-or-vs-code)
- [Why use it](#why-use-it)
- [What's inside](#whats-inside)
  - [Agents and orchestration](#agents-and-orchestration)
  - [Code intelligence](#code-intelligence)
  - [Runtimes and tools](#runtimes-and-tools)
  - [Where the Features come from](#where-the-features-come-from)
- [The base-go image](#the-base-go-image)
- [The base-ai Template](#the-base-ai-template)
- [This repo's own dev container](#this-repos-own-dev-container)
- [Related projects](#related-projects)
- [For developers](#for-developers)
- [License](#license)

## Quick start

### Prerequisites

- Podman or Docker (required); Podman is preferred, because it runs containers rootless
- herdr on the host (recommended), to orchestrate the agent sessions
- The devcontainer CLI, or VS Code with the Dev Containers extension (optional)

### With Podman or Docker

Run the container with your project folder mounted, then open a shell in it:

```bash
# create and start the container, with the project folder mounted
podman run -d --init --userns=keep-id --name app-a \
  -v ~/code/app-a:/workspaces/app-a \
  ghcr.io/bugrasan/devcontainer-base-ai/base:latest sleep infinity

# open a shell in the project folder, then start an agent: claude or copilot
podman exec -it -w /workspaces/app-a app-a bash

# stop the container, and start it again later
podman stop app-a
podman start app-a
```

With Docker, replace `podman` with `docker` and drop `--userns=keep-id`.

[sandbox-container](https://github.com/bugrasan/sandbox-container) runs an agent with no network access behind an allowlist proxy, and can hand it short-lived GitHub tokens through a token broker.
[pm.sh](https://github.com/bugrasan/scripts-misc/tree/main/pm) creates containers on isolated networks and passes agent tokens as Podman secrets.

### Connect with herdr

herdr on the host can reach the agent sessions in several containers at once.
[pm.sh](https://github.com/bugrasan/scripts-misc/tree/main/pm) sets this up with `pm run --hc`: it runs the herdr core in the container, gives it a stable identity, and registers the container as a herdr machine on the host.
See also [sandbox-container](https://github.com/bugrasan/sandbox-container).

### With the devcontainer CLI or VS Code

Reference the image in your project's `.devcontainer/devcontainer.json`:

```json
{
  "image": "ghcr.io/bugrasan/devcontainer-base-ai/base:latest"
}
```

Start it with the devcontainer CLI:

```bash
# with Docker
devcontainer up --workspace-folder .

# with Podman
devcontainer up --workspace-folder . --docker-path podman
```

Or open the project in VS Code and run **Dev Containers: Reopen in Container**; for Podman, set `dev.containers.dockerPath` to `podman`.
For a fuller setup with a stable herdr identity, Git worktrees, and VS Code extensions, apply the [`base-ai` Template](#the-base-ai-template).

> [!WARNING]
> VS Code injects its own server, sockets, and forwarded credentials into the container, and some of this can't be turned off.
> For example, it forwards your SSH agent into the container ([vscode-remote-release#11014](https://github.com/microsoft/vscode-remote-release/issues/11014)) and creates IPC sockets there that reach back to the host ([background](https://www.danieldemmel.me/blog/coding-agents-in-secured-vscode-dev-containers)).
> An agent in the container can use them.
> The Template removes the known ones at container creation.
> For agent isolation, prefer Podman or Docker, or the devcontainer CLI.

## Why use it

- **Separation from your desktop:** agents run inside a container and see only the project folder and the mounts you choose
- **Ready for hardening:** the container is a base for further securing agent runtimes; [sandbox-container](https://github.com/bugrasan/sandbox-container) builds on it to run an agent with no direct network access, behind an allowlist proxy
- **Code intelligence out of the box:** both agents are wired to the same language servers, with no per-project setup
- **Current tools:** the image is updated at least once a week, every Saturday morning (UTC), so packages stay at their latest versions with a reasonable delay

> [!NOTE]
> The image is not a reproducible build.
> Most tools track their latest release without a version pin, so two builds can differ, and a new upstream release can change behavior without a change in this repo.
> Pin your own versions on top of the image if you need repeatable environments.

## What's inside

### Agents and orchestration

- Claude Code
- GitHub Copilot CLI
- herdr: terminal UI (`herdr`) and core (`hc`) for running and reattaching agent sessions; it also adds an agent skill for both agents
- Spec Kit (`specify`): spec-driven development CLI

### Code intelligence

Language servers for Claude Code and Copilot CLI, installed as plugins from a local marketplace (`base-ai-lsp`):

- Bash
- CSS
- Dockerfile
- HTML
- JSON
- Markdown
- Python
- TOML
- TypeScript and JavaScript
- YAML

Details per agent: [src/base-ai/NOTES.md](src/base-ai/NOTES.md#lsp-code-intelligence).

### Runtimes and tools

- Node 24, Python (Debian's), and uv
- GitHub CLI
- Code analysis: `scc`, `cloc`, `lizard`, `hadolint`, `actionlint`, `shellcheck`, and `shfmt`
- CLI tools such as `ripgrep`, `fd-find`, `fzf`, `jq`, `yq`, `bat`, `eza`, `lazygit`, `git-delta`, `just`, `bats`, and `superfile`; Debian names two commands differently: `fdfind` and `batcat`
- OpenTelemetry Collector Contrib, installed but not started

The base is Debian trixie (`mcr.microsoft.com/devcontainers/base:trixie`).
The image has no SSH server, GPU support, or ML libraries.

### Where the Features come from

The image is built from a Dockerfile plus dev container Features from three sources.
Each list follows the order in [.devcontainer/base/devcontainer.json](.devcontainer/base/devcontainer.json).

Local to this repo, in [.devcontainer/base/features/](.devcontainer/base/features/):

- `npm-packages`: npm tools and language servers
- `lsp-servers`: `marksman` and `taplo`
- `lsp-config`: the `base-ai-lsp` plugin marketplace for both agents

From the official [devcontainers/features](https://github.com/devcontainers/features) repo:

- `common-utils`
- `node`
- `python`
- `github-cli`
- `copilot-cli`

From the maintainer's companion repo [bugrasan/devcontainers-features](https://github.com/bugrasan/devcontainers-features):

- `uv`
- `claude-code`
- `speckit`
- `lizard`
- `otel-collector-contrib`
- `superfile`
- `herdr`
- `scc`
- `hadolint`
- `actionlint`

The image references each published Feature by its major version only, such as `:1`.
A new release in devcontainers-features reaches the image at its next update.
The Feature options and the reasons behind them are in [.devcontainer/base/devcontainer.json](.devcontainer/base/devcontainer.json).

## The `base-go` image

`base-go` is the `:base` image plus Go, built on request only:

```text
ghcr.io/bugrasan/devcontainer-base-ai/base-go:latest
```

- Adds the latest Go, golangci-lint, and the Go tools, such as `gopls`, `dlv`, and `staticcheck`, from the official [Go Feature](https://github.com/devcontainers/features/tree/main/src/go)
- Wires `gopls` for Claude Code and Copilot CLI
- A repository admin starts each build by hand; it isn't rebuilt weekly
- Each build replaces `:latest`, and the image is deleted 7 to 14 days after its build
- If the pull fails, no admin has built it in the last 7 days, or the package recreated by the last build isn't public yet

The Go Feature also sets `SYS_PTRACE` and `seccomp=unconfined` for the debugger.
The devcontainer CLI and VS Code apply both to every container from this image; plain `docker run` doesn't.

## The `base-ai` Template

The Template adds a complete `devcontainer.json` around the image: a stable herdr identity ([details](src/base-ai/NOTES.md#herdr-core-identity)), a mount for Git worktrees, a `.env` file for secrets, and VS Code extensions.

```bash
devcontainer templates apply -w /path/to/project -t ghcr.io/bugrasan/devcontainer-base-ai/base-ai:0
```

It needs `uuidgen` on the host (Ubuntu: `uuid-runtime`); a container VM, such as Podman machine, must share `~/.config/herdr-core/`.
It isn't on the public [containers.dev](https://containers.dev/templates) index, so editor template pickers don't list it.

Security-related defaults, set in its `devcontainer.json`:

- Telemetry is off for VS Code, GitHub CLI, Copilot CLI, and Claude Code
- SSH agent forwarding, GPG agent info, and the VS Code IPC sockets are removed at container creation
- VS Code Copilot Chat auto-approves its tool calls and terminal commands
- `--rm` deletes the container when it stops

## This repo's own dev container

[.devcontainer/devcontainer.json](.devcontainer/devcontainer.json) is the dev container for working on this repo.
It uses the image and applies the maintainer's chezmoi dotfiles; remove the `chezmoi` entry from `postCreateCommand` to skip them.

To reuse it in another project and sync later changes, run the commands below.
Rerunning the last two overwrites local edits, including a removed `chezmoi` entry.

```bash
git remote add devcontainer-upstream https://github.com/bugrasan/devcontainer-base-ai.git
git fetch devcontainer-upstream
git checkout devcontainer-upstream/main -- .devcontainer/devcontainer.json
```

## Related projects

- [bugrasan/devcontainers-features](https://github.com/bugrasan/devcontainers-features): most of the Features in the image
- [bugrasan/sandbox-container](https://github.com/bugrasan/sandbox-container): runs an agent from this image with no network, behind a Squid proxy that allows only listed hosts
- [bugrasan/scripts-misc `pm`](https://github.com/bugrasan/scripts-misc/tree/main/pm): Podman helper for dev containers, with herdr and agent token support

## For developers

- [docs/dev-faq.md](docs/dev-faq.md): build and test the image locally, how the image is updated, publishing, and language server how-tos
- [docs/arch-decisions.md](docs/arch-decisions.md): decisions behind the image
- [docs/tech-debt.md](docs/tech-debt.md): known shortcuts and open risks

## License

MIT, see [LICENSE](LICENSE).
