# Corpus Extraction for Evaluation 1

This tool extracts tool definitions from agent frameworks into a standardized JSON format for capability path mapping analysis.

## Purpose

Evaluation 1 tests whether the `agent://` URI scheme's capability path grammar can represent real-world agent capabilities. We need a corpus of actual tool definitions to:

1. **Measure coverage** — What percentage of tools map to valid capability paths?
2. **Detect collisions** — Do different tools accidentally map to the same path?
3. **Validate semantic clustering** — Are tools sharing a path prefix actually related?

## Data Sources

| Source | Status | Tools | Notes |
|--------|--------|-------|-------|
| LangChain | ✅ Complete | 163 | Python introspection of `langchain_community.tools` |
| smolagents | ✅ Complete | 8 | HuggingFace's successor to `transformers.agents` |
| MCP Official | ✅ Complete | 79 | TypeScript parsing of official MCP servers |
| MCP Community | 🔄 Partial | varies | Community MCP servers (curated list + awesome-mcp-servers) |
| CrewAI | ✅ Complete | 107 | Python introspection of `crewai-tools` |
| Semantic Kernel | ⚠️ Requires pre-release | - | Microsoft's core_plugins (needs `--prerelease=allow`) |
| AutoGen | ✅ Complete | 12 | Microsoft AutoGen tools |
| Synthetic | ✅ Generated | 196 | Collision stress tests |
| OpenAI | Skipped | — | No machine-readable registry |

**Current corpus size: ~500+ tools (verified)**
**Target: 1,000+ tools** (achievable with more MCP community coverage)

### Why smolagents Instead of transformers.agents

The `transformers.agents` module was deprecated and removed in transformers v4.52. HuggingFace's agent tooling now lives in [smolagents](https://huggingface.co/docs/smolagents), which is designed as a lightweight framework that primarily uses external tools (MCP, LangChain) rather than providing many built-in tools. The 7 native smolagents tools cover core agent primitives: code execution, web search, webpage visiting, user interaction, speech-to-text, and final answer generation.

### Why We Skip OpenAI

OpenAI's function calling documentation is human-readable, not a machine-readable registry. Extracting a representative corpus would require:
- Manual curation from documentation pages
- Scraping examples from cookbooks/tutorials
- Parsing non-standardized formats

The effort-to-yield ratio is poor compared to other sources with introspectable APIs.

### Synthetic Tools

The synthetic corpus is designed to stress-test collision detection:

| Scenario | Example | Purpose |
|----------|---------|---------|
| Exact collision | `search` from 5 sources | Tests flat namespace collisions |
| Semantic equivalent | `web_search`, `search_web`, `google_search` | Tests synonym detection |
| Case variant | `ReadFile`, `readFile`, `read_file` | Tests case normalization |
| Action-object permutation | `create_user`, `user_create`, `add_user` | Tests verb-noun ordering |
| Prefix collision | `read`, `read_file`, `read_lines` | Tests hierarchical handling |

## Usage

### Quick Start

```bash
# Install dependencies
uv sync

# Run all extractors
uv run python scripts/extract_all.py

# Merge into unified corpus
uv run python scripts/merge_corpus.py

# Outputs in data/processed/unified_corpus.json
```

### Individual Extractors

```bash
# Extract from specific sources
uv run python scripts/extract_langchain.py
uv run python scripts/extract_smolagents.py
uv run python scripts/extract_mcp.py
uv run python scripts/extract_mcp_community.py [max_repos]
uv run python scripts/extract_crewai.py
uv run python scripts/extract_semantic_kernel.py
uv run python scripts/extract_autogen.py
uv run python scripts/generate_synthetic_tools.py

# Raw outputs in data/raw/
```

### MCP Community Extraction

The MCP community extractor uses the `gh` CLI for GitHub API access:

```bash
# Ensure gh is authenticated
gh auth status

# Extract from community servers (default: 50 repos)
uv run python scripts/extract_mcp_community.py

# Extract from more repos
uv run python scripts/extract_mcp_community.py 100
```

Responses are cached in `data/cache/` to avoid redundant API calls.

## Output Format

### Raw Output (per-source)

```json
{
  "metadata": {
    "source": "langchain_community.tools",
    "extraction_date": "2026-01-20T...",
    "tool_count": 163,
    "extractor_version": "1.0.0"
  },
  "tools": [
    {
      "name": "gmail_search",
      "description": "Search Gmail messages",
      "source": "langchain_community.tools",
      "module_path": "langchain_community.tools.gmail.search",
      "category": "gmail",
      "parameters": [...],
      "return_type": "str",
      "tags": ["gmail", "search"]
    }
  ]
}
```

### Unified Corpus

```json
{
  "metadata": {
    "corpus_type": "unified",
    "creation_date": "2026-01-20T...",
    "total_tools": 1000,
    "unique_names": 850,
    "collision_count": 50,
    "collision_rate": 0.05,
    "sources": {...},
    "source_counts": {...}
  },
  "tools": [...],
  "collisions": {
    "names_with_collisions": ["search", "read", ...],
    "collision_details": {...}
  }
}
```

## Directory Structure

```
corpus-extraction/
├── README.md
├── pyproject.toml
├── scripts/
│   ├── __init__.py
│   ├── utils/
│   │   ├── __init__.py
│   │   └── github_client.py      # gh CLI wrapper with caching
│   ├── extract_langchain.py      # LangChain tools
│   ├── extract_smolagents.py     # HuggingFace smolagents
│   ├── extract_mcp.py            # Official MCP servers
│   ├── extract_mcp_community.py  # Community MCP servers
│   ├── extract_crewai.py         # CrewAI tools
│   ├── extract_semantic_kernel.py # Microsoft Semantic Kernel
│   ├── extract_autogen.py        # Microsoft AutoGen
│   ├── generate_synthetic_tools.py # Collision test tools
│   ├── extract_all.py            # Run all extractors
│   └── merge_corpus.py           # Merge to unified corpus
└── data/
    ├── cache/                    # GitHub API cache
    ├── raw/                      # Per-source JSON files
    │   ├── langchain_tools.json
    │   ├── smolagents_tools.json
    │   ├── mcp_tools.json
    │   ├── mcp_community_tools.json
    │   ├── crewai_tools.json
    │   ├── semantic_kernel_tools.json
    │   ├── autogen_tools.json
    │   └── synthetic_tools.json
    └── processed/
        └── unified_corpus.json   # Merged corpus
```

## Next Steps

After extraction, the corpus is processed by the mapping pipeline (in `agent-uri-eval` crate) which:

1. Applies deterministic mapping rules to convert tool names → capability paths
2. Computes coverage, collision rate, and semantic clustering metrics
3. Runs ablation comparing hierarchical vs flat namespaces

## Requirements

- Python 3.11+
- `gh` CLI (authenticated) for MCP community extraction
- uv for dependency management
