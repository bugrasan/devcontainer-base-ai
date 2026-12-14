# Developer FAQ

## Build and smoke-test the `:base` image locally

### With Docker (CI or a local machine)

```bash
devcontainer build --workspace-folder . \
  --config .devcontainer/base/devcontainer.json --image-name base-ai:local
docker run --rm \
  -v "$PWD/.devcontainer/base/smoke-test.sh:/tmp/smoke/smoke-test.sh:ro" \
  -v "$PWD/.devcontainer/base/lsp-check.py:/tmp/smoke/lsp-check.py:ro" \
  base-ai:local bash /tmp/smoke/smoke-test.sh
```

### Inside this dev container

This dev container runs under rootless host podman.
It has no Docker and no `CAP_SYS_ADMIN`, and `/proc` has masked paths.
The steps below were verified on 2026-11-27 with devcontainer CLI 0.91.0 and podman 5.4.2.

1. Install the tools:

   ```bash
   sudo apt-get install -y podman uidmap passt
   npm install -g @devcontainers/cli
   ```

2. Create `pod.sh`.
   Rootless podman fails because `newuidmap` cannot write `uid_map`.
   The wrapper runs podman as root in a new user namespace that maps the parent's three extents.
   Storage must be on the ext4 bind mount `/workspaces/devcontainer-base-ai.worktrees`; overlay on the container's overlay root fails.

   ```bash
   #!/bin/bash
   # Run podman as root in a user namespace mapping the parent's 3 extents.
   M="--map-users=0:0:1000 --map-users=1000:1000:1 --map-users=1001:1001:64536 --map-groups=0:0:1000 --map-groups=1000:1000:1 --map-groups=1001:1001:64536"
   exec sudo unshare -U $M --setgroups allow -m --propagation private -f \
     podman --root /workspaces/devcontainer-base-ai.worktrees/.podman/root --runroot /tmp/podrun \
     --cgroup-manager cgroupfs --events-backend file --storage-driver overlay "$@"
   ```

3. Create `pod-docker.sh`, a `docker` shim for the devcontainer CLI.
   `RUN` steps need the host pid, uts, ipc, and network namespaces, because a new proc mount and `sethostname` are denied.
   The shim adds these flags right after the `build` token and calls `pod.sh`.

   ```bash
   #!/bin/bash
   # Add host-namespace flags after "build", then call pod.sh.
   out=(); done=0
   for a in "$@"; do
     out+=("$a")
     if [ $done = 0 ] && [ "$a" = build ]; then
       out+=(--isolation=oci --pid=host --uts=host --ipc=host --network=host)
       done=1
     fi
   done
   exec /path/to/pod.sh "${out[@]}"
   ```

4. Build the image.
   A warm build takes about 5–6 minutes.
   The image is about 3.6 GB and takes about 4 GB of storage.

   ```bash
   devcontainer build --docker-path ./pod-docker.sh --workspace-folder . \
     --config .devcontainer/base/devcontainer.json \
     --image-name localhost/base-ai:local
   ```

5. Run the smoke test as a build `RUN` step.
   `podman run` fails here: crun cannot create cgroups, and `--cgroups=disabled` needs a private pid namespace, which cannot mount proc.
   Copy `smoke-test.sh` and `lsp-check.py` from `.devcontainer/base/` into a scratch folder, and add this `Containerfile`:

   ```dockerfile
   FROM localhost/base-ai:local
   COPY smoke-test.sh lsp-check.py /tmp/smoke/
   RUN bash /tmp/smoke/smoke-test.sh
   ```

   Then build it from that folder:

   ```bash
   /path/to/pod.sh build --no-cache --isolation=oci --pid=host --uts=host \
     --ipc=host --network=host -f Containerfile .
   ```

6. Clean up.
   The build writes `.devcontainer/base/devcontainer-lock.json`; don't commit it.
   Free the storage with `pod.sh system reset -f`, or delete the storage folder.

## How is the `:base` image updated?

[publish-base-image.yml](../.github/workflows/publish-base-image.yml) builds and publishes the image:

- Every Saturday at 06:54 UTC, without the build cache, so `apt-get upgrade` and every Feature and download fetch their latest versions
- On a push to `main` that changes `.devcontainer/base/**` or the workflow, with the build cache
- On a manual run, with the build cache

It builds amd64 and arm64 natively, merges them into one multi-arch `latest` manifest, and runs [smoke-test.sh](../.devcontainer/base/smoke-test.sh) and `lsp-check.py` against the result on both architectures.
The build isn't reproducible: most tools aren't version-pinned ([tech-debt.md](tech-debt.md#unpinned-downloads-todopin)).

## How is the `:base-go` image built and cleaned up?

[publish-base-go-image.yml](../.github/workflows/publish-base-go-image.yml) builds the image on request only:

1. Go to **Actions** → **Publish :base-go Dev Container Image** → **Run workflow**
2. Each job that writes packages first stops unless the person who started or re-ran it has admin permission on the repository
3. It builds [.devcontainer/base-go/devcontainer.json](../.devcontainer/base-go/devcontainer.json) on top of the published `:base` image, without the build cache, for amd64 and arm64
4. It moves `:latest` to the new multi-arch manifest and runs the minimal [smoke-test.sh](../.devcontainer/base-go/smoke-test.sh) on both architectures
5. It deletes the versions of earlier builds that no tag references any more

[cleanup-base-go-image.yml](../.github/workflows/cleanup-base-go-image.yml) runs with the weekly `:base` rebuild, every Saturday at 06:54 UTC, again at 12:54 UTC as a retry, and on a manual run.
It runs [cleanup-base-go.sh](../.github/scripts/cleanup-base-go.sh):

- If `:latest` is 7 days old or older, it deletes the whole `base-go` package
- Otherwise it deletes only the versions no tag references

So an image lives between 7 and 14 days, plus any delay in the scheduled run's start.
After a deletion, the next build creates a new package, which starts private; see [One-time setup for publishing](#one-time-setup-for-publishing).
Both workflows share one concurrency group, so a cleanup never runs during a build.
To test the cleanup logic, run `python3 .github/scripts/test_cleanup_base_go.py`.

## What does this repo publish?

| Artifact | Reference | Tags | Built by |
|---|---|---|---|
| `:base` image | `ghcr.io/bugrasan/devcontainer-base-ai/base` | `latest` (amd64 and arm64), `latest-linux-amd64`, `latest-linux-arm64`; `buildcache-*` tags are build cache only | [publish-base-image.yml](../.github/workflows/publish-base-image.yml) |
| `:base-go` image | `ghcr.io/bugrasan/devcontainer-base-ai/base-go` | `latest` (amd64 and arm64), `latest-linux-amd64`, `latest-linux-arm64`; exists only for 7 to 14 days after a build | [publish-base-go-image.yml](../.github/workflows/publish-base-go-image.yml) |
| `base-ai` Template | `ghcr.io/bugrasan/devcontainer-base-ai/base-ai` | `latest`, `<major>`, `<major>.<minor>`, `<version>` | [publish-templates.yml](../.github/workflows/publish-templates.yml) |
| Collection metadata | `ghcr.io/bugrasan/devcontainer-base-ai` | – | [publish-templates.yml](../.github/workflows/publish-templates.yml) |

The Template workflow runs on a push to `main` that changes `src/**` or the workflow, and on a manual run.
It also regenerates `src/base-ai/README.md` from `devcontainer-template.json` and `NOTES.md`, and commits it to `main`.
Bump `version` in [devcontainer-template.json](../src/base-ai/devcontainer-template.json) to publish a new Template release.

[.devcontainer/base/Dockerfile.trixie](../.devcontainer/base/Dockerfile.trixie) is not published: it builds a plain Docker image with the same CLI tools, but no Python, uv, Node, agents, or language servers.

## One-time setup for publishing

New GitHub Container Registry packages in a personal account start private.
To allow anonymous pulls, make the `base` and `base-ai` packages public: package settings → **Danger Zone** → [**Change visibility**](https://docs.github.com/en/packages/learn-github-packages/configuring-a-packages-access-control-and-visibility).
The collection package is optional.
`base-go` needs this step after every build that creates the package anew, that is, the first build after a cleanup deleted it.
The API can't change a package's visibility.
The build warns when the package isn't public, and the weekly cleanup fails until it is: GitHub documents the package endpoints for public packages only.
You can't make a public package private again.

## How do I enable a deferred language server?

jdtls (Java), terraform-ls, and LemMinx (XML) are available but commented out.

1. In `.devcontainer/base/features/lsp-servers/install.sh`, uncomment the `WORK_DIR` and `trap` lines and the server's block; jdtls also needs the `apt-get` lines for `openjdk-25-jdk-headless`
2. In `.devcontainer/base/features/lsp-config/install.sh`, uncomment the server's row in `SERVERS`
3. For Java with Claude Code, add `jdtls-lsp@claude-plugins-official` to the `claude-code` Feature's `lspPlugins` in `.devcontainer/base/devcontainer.json`; the `jdtls` row covers Copilot CLI only
4. Add the binary and the server ID to the lists in `.devcontainer/base/smoke-test.sh`, and a fixture for one of its file extensions to `FIXTURES` in `.devcontainer/base/lsp-check.py`
   For jdtls, don't add `jdtls` to `LSP_SERVERS`: it expects the plugin `jdtls-lsp@base-ai-lsp`, which is never installed.
   Append `jdtls` to `COPILOT_SERVERS` and `jdtls-lsp@claude-plugins-official` to `CLAUDE_PLUGINS` instead.
5. Bump the version of each changed Feature

## How do I turn off a language server for one project?

For Copilot CLI, add `.github/lsp.json` to the project:

```json
{"lspServers": {"yaml": {"disabled": true}}}
```

A project entry with the same server name overrides or removes the server from the image.
Check the result with `copilot lsp list` in the project folder.
For Claude Code, run `claude plugin disable <id>-lsp@base-ai-lsp --scope project` in the project folder.
It writes `"enabledPlugins": {"<id>-lsp@base-ai-lsp": false}` to the project's `.claude/settings.json`.
Python is the exception: Claude Code gets pyright from the official marketplace, and `pyright-lsp@base-ai-lsp` is for Copilot CLI only.
To turn off Python for Claude Code, run `claude plugin disable pyright-lsp@claude-plugins-official --scope project`.
The same applies to jdtls once you enable it: use `jdtls-lsp@claude-plugins-official`.

## How is Copilot CLI's LSP configured?

The base image installs the `base-ai-lsp` plugins and writes matching server
definitions to `~/.copilot/lsp-config.json`. Run `copilot lsp list` in the
project folder to see the effective servers, including project overrides. If
the expected servers are absent, check `copilot plugin list` and ensure the
container uses the current base image. A custom `COPILOT_HOME` or a home
directory mount can hide the image's configuration.
Plugin definitions take precedence over user-configured servers of the same
name; project definitions take precedence over both.
Disabling a plugin alone does not disable its matching user-configured
server; use the project override described above to disable that server.

## Why does VS Code need extensions for languages the agents already cover?

VS Code doesn't read the Claude Code or Copilot CLI plugins.
Its language features come from extensions, which bundle their own servers.
JSON, HTML, CSS, Markdown, and TypeScript are built in, and the `node` and `python` Features add ESLint and Pylance.
The template adds `redhat.vscode-yaml`, `mads-hartmann.bash-ide-vscode`, `docker.docker`, and `tamasfe.even-better-toml` for YAML, Bash, Dockerfile, and TOML.
