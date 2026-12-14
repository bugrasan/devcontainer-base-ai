# Architecture decisions

Short records of decisions behind the `:base` image.
Each entry states the decision, the reason, and its consequences.

## D1 – Self-owned local plugin marketplace for language servers

- Decision: the `lsp-config` Feature generates a local marketplace `base-ai-lsp` at `/usr/local/share/base-ai-lsp`, with one plugin per language server; no third-party marketplace is used
- Why:
  - third-party LSP plugins carried risks: `SessionStart` hooks that run `brew` or `npm install -g`, repos without a license, and a Dockerfile plugin keyed on `"Dockerfile"`, which Claude Code ignores because extension keys must start with a dot
  - one server table in `install.sh` generates both manifests per plugin, so Claude Code and Copilot CLI get the same servers from one source
- Consequences:
  - each plugin has `.claude-plugin/plugin.json` (Claude Code, `extensionToLanguage`) and `.github/plugin/plugin.json` (Copilot CLI, `fileExtensions`); neither agent accepts the other's key
  - Copilot CLI loads the plugins live from the folder, so the folder must stay in the image
  - Copilot CLI also receives the same server definitions in `~/.copilot/lsp-config.json`, generated from the plugin manifests; existing user overrides are preserved

## D2 – marksman serves Markdown

- Decision: `.md` and `.markdown` go to `marksman`; `vscode-markdown-language-server` (from `vscode-langservers-extracted`) stays installed but unwired
- Why: the vscode Markdown server needs the client to implement the custom `markdown/parse` request, and its README says it has not been tested with clients other than VS Code ([vscode-markdown-languageserver](https://registry.npmjs.org/vscode-markdown-languageserver)); Claude Code and Copilot CLI are generic LSP clients
- Consequences: `marksman` is a separate download in the `lsp-servers` Feature (see `tech-debt.md`, unpinned downloads)

## D7 – pyright: official plugin for Claude Code, local copy for Copilot CLI

- Decision: Claude Code keeps `pyright-lsp` from `claude-plugins-official` (the `claude-code` Feature's `lspPlugins`); Copilot CLI gets `pyright-lsp` from `base-ai-lsp`
- Why: Copilot CLI 1.0.116 rejects the `anthropics/claude-plugins-official` marketplace file (`Invalid marketplace.json: plugins.302.source: Invalid input`)
- Consequences: the `pyright` row in the server table is marked `copilot` only; the smoke test checks the official plugin for Claude Code and the local one for Copilot CLI
- TypeScript was part of this decision until D11

## D8 – Keep the online YAML schema download

- Decision: `yaml-language-server` keeps its default, which downloads the SchemaStore catalog and matching schemas
- Why: schemas add validation, completion, and hover for known files, such as GitHub workflows; the alternatives either block the download or need yaml settings that Copilot CLI cannot send
- Consequences:
  - the server starts the download only when the client sends `workspace/didChangeConfiguration`; Copilot CLI 1.0.116 doesn't, so it gets no schemas (tested); Claude Code likely does (unverified)
  - the comment at the yaml row in `.devcontainer/base/features/lsp-config/install.sh` lists the tested alternatives for offline or sandboxed containers

## D9 – `docker.docker` for Dockerfile support in VS Code

- Decision: the template adds `docker.docker` (Docker DX), not `ms-azuretools.vscode-containers`
- Why: Docker DX focuses on editing; the Containers extension also manages containers, which needs a Docker daemon the dev container doesn't have
- Consequences: VS Code gets Dockerfile editing support only

## D10 – eslint language server not wired

- Decision: the `eslint` row in the `lsp-config` server table stays commented out; `vscode-langservers-extracted` stays installed, because it brings the json, html, and css servers
- Why (tested with Copilot CLI 1.0.116, 2026-11-27):
  - Copilot CLI starts one server per file extension, and eslint shares `.js` and `.ts` with `typescript`, so it never started
  - it has no document symbols or hover, which the agents use most
  - `vscode-eslint-language-server` fails when the client answers `workspace/configuration` without the VS Code extension's settings, and reports diagnostics only through pull requests (`textDocument/diagnostic`), which Copilot CLI doesn't send
- Consequences: no eslint diagnostics in the agents; run `eslint` from the shell instead; VS Code keeps the `dbaeumer.vscode-eslint` extension

## D11 – TypeScript 7's own language server for both agents

- Decision: the `typescript` plugin in `base-ai-lsp` runs `tsc --lsp --stdio` for both agents; the `claude-code` Feature's `lspPlugins` is set to `pyright-lsp@claude-plugins-official` only
- Why: the npm `typescript` package is TypeScript 7 (typescript-go), which ships no `lib/tsserver.js`; `typescript-language-server`, also used by `typescript-lsp@claude-plugins-official`, then fails at `initialize` with "Could not find a valid TypeScript installation" ([typescript-language-server#1110](https://github.com/typescript-language-server/typescript-language-server/issues/1110)); `tsc --lsp --stdio` is TypeScript 7's own server, not a workaround, and returned symbols and hover with Copilot CLI 1.0.116 (tested 2026-11-27)
- Consequences:
  - `typescript-language-server` is no longer installed by `npm-packages`; a project with a local TypeScript 6 or older that needs it can install it locally
  - the smoke test fails if `typescript-lsp@claude-plugins-official` is enabled
  - `lsp-check.py` starts every server both agents configure, so a broken command fails the smoke test

## D12 – Code-analysis tools: apt and published Features

- Decision:
  - `file` and `cloc` come from Debian trixie's apt repositories, in both Dockerfiles
  - `scc`, `hadolint`, `actionlint`, and `lizard` come from one published Feature each in `bugrasan/devcontainers-features`, tracking the latest release
- Why:
  - Debian trixie packages `file` and `cloc` 2.04, but not `scc`, `hadolint`, or `actionlint`
  - `hadolint` ships a statically linked release binary, so the image needs no Haskell toolchain; the binary is large (about 56 MB for 2.15.1 on x86_64)
  - `lizard` is a Python tool, so it follows D13
  - published Features are reusable in other images and tested in that repository's CI
- Consequences:
  - the `scc`, `hadolint`, and `actionlint` Features check their download against upstream's sha256 checksums
  - the `:base` build needs the Features published on ghcr first
  - the smoke test checks all six commands
  - the plain `Dockerfile.trixie` image has `file` and `cloc` as its only code-analysis tools

## D13 – Python toolchain comes only from Features, in a fixed order

- Decision:
  - the Dockerfiles install no Python and no uv
  - the order is: the `python` Feature, then the `uv` Feature, then the Features for Python CLI tools (`speckit`, `lizard`)
  - the `uv` Feature runs upstream's official installer (`astral.sh/uv/install.sh`) for the remote user only, into `~/.local/bin`, without editing shell rc files; it adds no checks of its own, because the installer verifies the uv archive against a sha256 embedded in the installer
  - Python CLI tools install with `uv tool install` as the remote user, into `~/.local/bin`
- Why:
  - the `python` Feature can install Python releases newer than Debian's stock `python3`; an apt `python3` in the Dockerfile would compete with it
  - uv in the Dockerfile is dead weight in an image without the `python` Feature
  - no official uv Feature exists (checked 2026-12-08 against the containers.dev collection index)
  - the community uv Features from `devcontainers-extra` and `va-h` skip checksums; the `devcontainers-extra` one also depends on `nanolayer`, and its maintainer announced a scale-down ([devcontainers-extra/features#244](https://github.com/devcontainers-extra/features/issues/244))
- Consequences:
  - Features express the order with `installsAfter`, not `dependsOn`: the `uv` Feature refuses a root remote user, so a dependency would break `speckit` and `lizard` on root images that already ship uv
  - `ENV PATH` in both Dockerfiles keeps `~/.local/bin` on `PATH` for all shells
  - the build needs `astral.sh` and `releases.astral.sh`
  - the plain `Dockerfile.trixie` image has no Python, uv, or Python CLI tools
  - a new Python CLI tool gets its own Feature that installs after the `uv` Feature, not a Dockerfile step

## D14 – `:base-go`: on-request build on top of `:base`, expires after about 14 days

- Decision:
  - `.devcontainer/base-go/devcontainer.json` adds the official Go Feature (defaults: latest Go, latest golangci-lint, Go tools) and a local `go-lsp` Feature to the published `:base` image
  - only a manual run by a repository admin builds it; every job that writes packages first checks `github.triggering_actor` against the repository's collaborator permission
  - every build runs without the build cache and replaces `:latest`
  - a weekly cleanup, at the time of the `:base` rebuild and again 6 hours later, deletes the whole package once `:latest` is 7 days old, and otherwise deletes untagged versions that no tag references
  - `go-lsp` installs `gopls-lsp@claude-plugins-official` for Claude Code, as D7 does for pyright, and adds a `gopls` server to `~/.copilot/lsp-config.json` for Copilot CLI
- Why:
  - layering on `:base` takes only the Go Feature's build time and matches the `:base` of the build day
  - `workflow_dispatch` alone allows every user with write access to start a run, and re-running one job skips the jobs it needs, so a single gate job can be bypassed
  - a concurrency group keeps one pending run, so a later publish dispatch can cancel a waiting cleanup; the second run covers that
  - without the cache, each build has new digests, so the creation date of the `:latest` version is the build date
  - deleting the whole package removes every tag and version in one API call
  - a weekly run that deletes images 14 days or older would let one live up to 21 days; the 7-day threshold caps it at 14
  - the `base-ai-lsp` marketplace is generated by `:base`; Copilot CLI accepts a server from `~/.copilot/lsp-config.json` without a plugin (tested with Copilot CLI 1.0.125)
- Consequences:
  - the gate can't stop a user with write access who pushes a branch with an edited workflow and runs it there; only repository rules on workflow files or a protected environment could
  - the default `GITHUB_TOKEN` deletes the package: GitHub grants admin on a package to the repository whose workflow published it; deletion through the REST API by a workflow is a public preview ([docs](https://docs.github.com/en/packages/managing-github-packages-using-github-actions-workflows/publishing-and-installing-a-package-with-github-actions))
  - a package created anew after a cleanup starts private; GitHub documents the user package endpoints for public packages only, so the cleanup fails until an admin makes it public
  - Copilot CLI's `gopls` comes from user config, not a plugin: `copilot plugin list` doesn't show it, and a project turns it off with `.github/lsp.json`
  - the Go Feature adds `SYS_PTRACE` and `seccomp=unconfined` to the image metadata, for `dlv`
  - the build needs the Go Feature's download hosts, such as `go.dev`, `go.googlesource.com`, `dl.google.com`, `golangci-lint.run`, and `proxy.golang.org`
  - the smoke test is minimal: `go` and `gopls` run, and both agents list `gopls`; it doesn't start the server

## Deferred language servers

- Decision: jdtls (Java), terraform-ls, and LemMinx (XML) stay as commented-out code in the `lsp-servers` Feature and as commented-out rows in the `lsp-config` server table
- Why: keep the image small until a project needs them; jdtls also needs `openjdk-25-jdk-headless`, because it requires Java 25 or later
- Consequences:
  - to enable one, see "How do I enable a deferred language server?" in `dev-faq.md`
  - for Claude Code, Java uses `jdtls-lsp@claude-plugins-official`, commented out next to the `claude-code` Feature in `.devcontainer/base/devcontainer.json`
