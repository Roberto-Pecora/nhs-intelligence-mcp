# nhs-intelligence-mcp

<!-- mcp-name: io.github.Roberto-Pecora/nhs-intelligence-mcp -->

[![Roberto-Pecora/nhs-intelligence-mcp MCP server](https://glama.ai/mcp/servers/Roberto-Pecora/nhs-intelligence-mcp/badges/score.svg)](https://glama.ai/mcp/servers/Roberto-Pecora/nhs-intelligence-mcp)

MCP server for NHS waiting times and trust quality. Connects to Claude Code, Claude Desktop, or any MCP-compatible client.

No LLM inside — deterministic data tools only. Reasoning happens in the client.

| Surface | Where |
|---|---|
| Web explorer | [roberto-pecora.github.io/nhs-waits](https://roberto-pecora.github.io/nhs-waits/) — rank trusts by wait, weekly trends, CQC ratings |
| MCP server | This repo (install below) |
| Agent skill | [`skill/nhs-waiting-times`](https://github.com/Roberto-Pecora/nhs-intelligence-mcp/blob/main/skill/nhs-waiting-times) — single stdlib script, downloads the weekly DB |

## Install

Requires [uv](https://docs.astral.sh/uv/). Published on [PyPI](https://pypi.org/project/nhs-intelligence-mcp/) and the [MCP Registry](https://registry.modelcontextprotocol.io/v0/servers?search=nhs-intelligence). Add to your client's MCP config (Claude Code `.mcp.json`, Claude Desktop, Cursor, Windsurf, VS Code, Cline, Zed, …):

```json
{
  "mcpServers": {
    "nhs-intelligence": {
      "command": "uvx",
      "args": ["nhs-intelligence-mcp"]
    }
  }
}
```

Claude Code one-liner: `claude mcp add nhs-intelligence -- uvx nhs-intelligence-mcp`

On first use the server downloads the latest `nhs_intel.db` (~17 MB, SHA-256 verified) and refreshes it weekly. No API keys.

## Try it on Glama

The [Glama listing](https://glama.ai/mcp/servers/Roberto-Pecora/nhs-intelligence-mcp) shows the server's tools and quality score, and lets you test it online with the [MCP Inspector](https://glama.ai/mcp/inspector) before installing.

## Tools

| Tool | Input | Returns |
|---|---|---|
| `lookup_wait_time` | provider name, specialty | latest wait in weeks |
| `rank_trusts_by_wait` | specialty, region?, limit? | trusts ranked longest-first |
| `wait_time_trend` | provider_code, specialty (`Cardiology` or `Cardiology Service`) | delta, direction, monthly series |
| `get_trust_rating` | trust code, name or CQC id | overall CQC rating (per-domain via CQC id) |
| `trust_profile` | code or name (any source's spelling), specialty, by_name? | current wait + trend + CQC rating |

Example: *"Cardiology waiting times at Chelsea and Westminster?"* → 5 weeks to a first appointment (18 Dec 2026); official RTT median 8.3 weeks and worsening; CQC Good.

Trust names differ across sources (``King`s`` vs `King's`, an extra "Teaching"); [`naming.py`](https://github.com/Roberto-Pecora/nhs-intelligence-mcp/blob/main/src/nhs_intel/naming.py) reconciles them with progressively looser keys and refuses ambiguous matches rather than guessing.

## Data sources

| Source | Frequency | Covers |
|---|---|---|
| NHS My Planned Care | Weekly | Current waits — 131 trusts, 74 specialties |
| NHS England RTT | Monthly | Trend data |
| CQC HSCA Active Locations | Monthly | Trust quality ratings |

All ingested into a single SQLite DB, published weekly as a [GitHub release](https://github.com/Roberto-Pecora/nhs-intelligence-mcp/releases/latest). No network calls at query time.

## DB location

| OS | Path |
|---|---|
| Mac | `~/Library/Application Support/nhs-intel/nhs_intel.db` |
| Linux | `~/.local/share/nhs-intel/nhs_intel.db` |
| Windows | `%APPDATA%\nhs-intel\nhs_intel.db` |

Override: `NHS_INTEL_DB=/path/to/nhs_intel.db` (used as-is, never downloaded).

## Architecture

```
src/nhs_intel/
  domain/      # value objects
  sources/     # SQLite-backed adapters
  analysis/    # pure trend, ranking, profile logic
  ingest/      # rtt_ingest, cqc_ingest, load_db CLIs
  naming.py    # cross-source trust + specialty name reconciliation
  server.py    # FastMCP layer
skill/nhs-waiting-times/   # SKILL.md + standalone CLI (Agensi / Claude skills)
explorer/index.html        # static web explorer
data/schema.sql
scripts/refresh_data.sh, build_skill.sh, build_explorer.py
.github/workflows/publish_db.yml
```

## Development

```bash
uv sync --extra dev
uv run pytest

# Populate DB
uv run nhs-intel-load-db --rtt rtt.csv --planned-care planned_care.csv
uv run nhs-intel-cqc-ingest --out /tmp/cqc.csv && uv run nhs-intel-load-db --cqc /tmp/cqc.csv

uv run nhs-intel-mcp

scripts/build_skill.sh                    # -> dist/nhs-waiting-times.zip
uv run python scripts/build_explorer.py   # -> dist/explorer/
```

## CI

Runs every Sunday 02:00 UTC. Seeds from the previous release, scrapes 130 trusts, refreshes CQC data, and incrementally backfills any recent RTT months the DB is missing, so waiting-time history accrues across runs. Publishes `nhs_intel.db` + SHA-256.

Then rebuilds the web explorer and pushes it to GitHub Pages.

Secrets: `WEBSCRAPER_READ_TOKEN` (required), `PAGES_DEPLOY_TOKEN` (optional, explorer refresh) — see [.github/SECRETS.md](https://github.com/Roberto-Pecora/nhs-intelligence-mcp/blob/main/.github/SECRETS.md).
