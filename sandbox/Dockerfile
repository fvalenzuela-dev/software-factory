# Sandbox image for the factory (Phase 0). Build context: sandbox/ only.
FROM python:3.15-slim

ENV DEBIAN_FRONTEND=noninteractive

# System packages: git, sqlite3, iptables and coreutils (timeout) for the
# factory, xz-utils (to unpack the Node tarball) and libatomic1 (needed by the Node binary) and the GitHub CLI from the official GitHub apt repository. Node is
# not installed from apt: Claude Code gets its own Node below and each run
# installs the Node version its project declares (sandbox/node_install.py). No sudo, so the factory user cannot escalate.
RUN apt-get update \
    && apt-get install -y --no-install-recommends ca-certificates curl gnupg \
    && mkdir -p -m 755 /etc/apt/keyrings \
    && curl -fsSL https://cli.github.com/packages/githubcli-archive-keyring.gpg -o /etc/apt/keyrings/githubcli-archive-keyring.gpg \
    && chmod go+r /etc/apt/keyrings/githubcli-archive-keyring.gpg \
    && echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/githubcli-archive-keyring.gpg] https://cli.github.com/packages stable main" > /etc/apt/sources.list.d/github-cli.list \
    && apt-get update \
    && apt-get install -y --no-install-recommends git sqlite3 gh iptables coreutils xz-utils libatomic1 \
    && rm -rf /var/lib/apt/lists/*

# Node for Claude Code only (exact version, official binary, checksum verified: the build fails if it does not
# match). It lives in /opt/claude-node and is never put in the PATH, so the Node of the project is independent.
ARG CLAUDE_NODE_VERSION=26.15.1
RUN set -e; \
    case "$(dpkg --print-architecture)" in amd64) node_arch=x64 ;; arm64) node_arch=arm64 ;; *) echo "unsupported architecture" >&2; exit 1 ;; esac; \
    file="node-v${CLAUDE_NODE_VERSION}-linux-${node_arch}.tar.xz"; \
    cd /tmp; \
    curl -fsSLO "https://nodejs.org/dist/v${CLAUDE_NODE_VERSION}/${file}"; \
    curl -fsSLO "https://nodejs.org/dist/v${CLAUDE_NODE_VERSION}/SHASUMS256.txt"; \
    grep " ${file}\$" SHASUMS256.txt | sha256sum -c -; \
    mkdir -p /opt/claude-node; \
    tar -xJf "${file}" -C /opt/claude-node --strip-components=1; \
    chmod -R a+rX /opt/claude-node; \
    rm -f "${file}" SHASUMS256.txt

# Claude Code CLI, pinned to the version validated in Phase 0, installed with its own npm (a script that needs node in
# the PATH, so the PATH is extended only inside this instruction). The package ships a native binary that npm links as
# /opt/claude-node/bin/claude; /usr/local/bin/claude is a wrapper that runs it by absolute path.
RUN export PATH=/opt/claude-node/bin:$PATH \
    && /opt/claude-node/bin/npm install --global --prefix /opt/claude-node @anthropic-ai/claude-code@2.1.337 \
    && /opt/claude-node/bin/npm cache clean --force \
    && printf '#!/bin/sh\nexec /opt/claude-node/bin/claude "$@"\n' > /usr/local/bin/claude \
    && chmod 755 /usr/local/bin/claude \
    && mkdir -p /opt/node-project

# Test runner and coverage tools (fixed versions): the coordinator measures the suite and the diff coverage with them.
# uv is only used to install mutmut below.
RUN pip install --no-cache-dir "pytest==8.4.2" "pytest-cov==7.1.0" "diff-cover==10.0.0" "uv==0.13.15"

# Mutation tool for the test-reviewer (T-11), in its own Python 3.13 environment: mutmut 2.5.1 depends on pony, which
# fails to import on Python 3.15. mutmut only coordinates; the test runner still uses the image Python. The folders are
# world-readable so the factory user can run it, and no cache is kept. Only a uv-managed Python is used, so a
# Python already present in the base image never replaces it and /opt/uv-python always exists.
RUN UV_NO_CACHE=1 UV_PYTHON_PREFERENCE=only-managed UV_TOOL_BIN_DIR=/usr/local/bin UV_TOOL_DIR=/opt/uv-tools UV_PYTHON_INSTALL_DIR=/opt/uv-python \
    uv tool install --python 3.13 "mutmut==2.5.1" \
    && chmod -R a+rX /opt/uv-tools /opt/uv-python

# Drop the setuid and setgid bits of every file so nothing can raise privileges.
RUN find / -xdev -perm /6000 -type f -exec chmod a-s {} +

# Unprivileged user (uid 1000) that owns the working folder.
RUN useradd -u 1000 -m -s /bin/bash factory \
    && mkdir -p /workspace \
    && chown factory:factory /workspace

WORKDIR /workspace
USER factory

# The container only waits: the launcher runs every command with docker exec.
CMD ["sleep", "infinity"]
