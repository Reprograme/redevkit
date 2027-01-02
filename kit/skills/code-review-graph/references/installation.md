# code-review-graph: Installation and Configuration

> Optional external tool. Install only with the user's explicit consent.

## Installation

### Prerequisites

- Python 3.10+ (`python3 --version`)
- pip or pipx installed
- An MCP-capable client (Claude Code or Codex{{#antigravity}}; Antigravity takes MCP servers too{{/antigravity}})
- Git-tracked codebase (for incremental updates)

### Step 1: Install the Package

Install an exact version, never the latest by default: resolve `<version>` with
`pip index versions code-review-graph` (first version listed) and record it in
`.redevkit/memory/tech.md` › Dependencies, as the plan's Versions rule does for npm packages.

```bash
# Recommended: isolated environment
pipx install code-review-graph==<version>

# Alternative with uv: also a permanent, isolated install
uv tool install code-review-graph==<version>

# Alternative: global pip
pip install code-review-graph==<version>
```

`uvx code-review-graph@<version> <command>` runs the tool from a disposable environment and puts
nothing on the `PATH`: every command below, and the `command -v` check of the skill, then needs that
same prefix. Prefer one of the installs above.

### Step 2: Configure MCP Client

Register the server for this project only, with the `code-review-graph` executable on the `PATH`. The
server answers for the repository of the folder it starts in.

Claude Code, from the project root (the default `local` scope: private to the user, nothing written
in the repository):

```bash
claude mcp add code-review-graph -- code-review-graph serve
```

Codex, in the project's `.codex/config.toml` (it loads only in a project the user trusts; keep what the
file already has):

```toml
[mcp_servers.code-review-graph]
command = "code-review-graph"
args = ["serve"]
```

{{#antigravity}}
Antigravity: register the same command, `code-review-graph serve`, the way its own documentation
says for MCP servers. Do not guess a file, and show the user the entry before it is written.

{{/antigravity}}
Do not use `code-review-graph install` for this. For Codex it writes one entry in the user's
`~/.codex/config.toml` with the path of the current project, and installing it in a second project
replaces the first: the tools then answer about the wrong repository. For Claude Code it writes absolute
paths of this machine to `.mcp.json`, the file a team shares, and changes `.gitignore`. Without its
`--no-hooks --no-skills --no-instructions` options it also writes git hooks, agent hooks, skills and
text in `CLAUDE.md` or `AGENTS.md`: only with the user's explicit consent to each of them.

Step 3 creates `.code-review-graph/`, which ignores itself in Git.

> **Restart the client session** after this step. The MCP server activates on restart.

### Step 3: Build the Initial Graph

```bash
cd /your/project
code-review-graph build
```

| Codebase Size | Expected Build Time |
|---------------|---------------------|
| 500 files | 10–30 seconds |
| 5,000 files | 2–5 minutes |
| 27,000 files | 5–10 minutes |

### Step 4: Enable Watch Mode (Recommended)

```bash
# Keep graph current as you work
code-review-graph watch
```

Incremental updates complete in **under 2 seconds**. If you prefer manual updates:

```bash
code-review-graph update
```

### Step 5: Verify Integration

Open a new session and check the MCP connection. In Claude Code, run `/mcp` and confirm
`code-review-graph` appears. In Codex, confirm the server is configured and its tools are
available in a new session.{{#antigravity}} In Antigravity, check the same in a new session.{{/antigravity}}

---

## Configuration

### Ignore File

Create `.code-review-graphignore` at project root (uses `.gitignore` syntax):

```text
# Build artifacts
dist/**
.next/**
build/**

# Dependencies
node_modules/**
vendor/**

# Generated files
generated/**
*.generated.ts
*.min.js

# Test fixtures (if large)
__fixtures__/**
```

> Excluding generated files and build artifacts is critical — they inflate the graph with meaningless nodes.

### Multi-Repo Setup

For microservice architectures:

```bash
# Register additional repos
code-review-graph register /path/to/other/repo

# List all registered repos
code-review-graph repos
```

The MCP server serves context across all registered repositories.
