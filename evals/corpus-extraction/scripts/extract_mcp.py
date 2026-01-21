#!/usr/bin/env python3
"""
Extract tool definitions from official MCP servers for Evaluation 1.

This script fetches TypeScript source files from the modelcontextprotocol/servers
GitHub repo and extracts tool registrations using regex parsing.
"""

import json
import re
import sys
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.request import urlopen
from urllib.error import URLError


@dataclass
class ToolDefinition:
    """Standardized tool definition for corpus analysis."""

    name: str
    description: str
    source: str
    module_path: str
    category: str | None
    parameters: list[dict[str, Any]]
    return_type: str | None
    tags: list[str]


# Official MCP servers - current repo
MCP_SERVERS_CURRENT = [
    ("filesystem", "src/filesystem/index.ts"),
    ("memory", "src/memory/index.ts"),
    ("sequentialthinking", "src/sequentialthinking/index.ts"),
]

# Archived MCP servers - servers-archived repo
MCP_SERVERS_ARCHIVED = [
    ("git", "src/git/index.ts"),
    ("github", "src/github/index.ts"),
    ("gitlab", "src/gitlab/index.ts"),
    ("slack", "src/slack/index.ts"),
    ("postgres", "src/postgres/index.ts"),
    ("sqlite", "src/sqlite/index.ts"),
    ("redis", "src/redis/index.ts"),
    ("gdrive", "src/gdrive/index.ts"),
    ("brave-search", "src/brave-search/index.ts"),
    ("puppeteer", "src/puppeteer/index.ts"),
    ("google-maps", "src/google-maps/index.ts"),
    ("sentry", "src/sentry/index.ts"),
    ("everart", "src/everart/index.ts"),
    ("aws-kb-retrieval-server", "src/aws-kb-retrieval-server/index.ts"),
]

GITHUB_RAW_CURRENT = "https://raw.githubusercontent.com/modelcontextprotocol/servers/main"
GITHUB_RAW_ARCHIVED = "https://raw.githubusercontent.com/modelcontextprotocol/servers-archived/main"


def fetch_source(base_url: str, path: str) -> str | None:
    """Fetch TypeScript source from GitHub."""
    url = f"{base_url}/{path}"
    try:
        with urlopen(url, timeout=30) as response:
            return response.read().decode("utf-8")
    except URLError as e:
        print(f"    Warning: Could not fetch {path}: {e}", file=sys.stderr)
        return None


def extract_tools_from_typescript(source: str, server_name: str) -> list[ToolDefinition]:
    """
    Extract tool definitions from TypeScript source using regex.

    Handles two patterns:
    1. server.registerTool("tool_name", { ... }, handler)  (current servers)
    2. tools: [{ name: "tool_name", description: "...", ... }]  (archived servers)
    """
    tools = []

    # Pattern 1: registerTool calls (current servers)
    pattern1 = r'server\.registerTool\s*\(\s*["\']([^"\']+)["\']\s*,\s*\{([^}]+(?:\{[^}]*\}[^}]*)*)\}'

    for match in re.finditer(pattern1, source, re.DOTALL):
        tool_name = match.group(1)
        config_block = match.group(2)
        tool = extract_tool_from_config(tool_name, config_block, server_name)
        if tool:
            tools.append(tool)

    # Pattern 2: Inline tools array (archived servers)
    # Match: { name: "tool_name", description: "...", inputSchema: ... }
    pattern2 = r'\{\s*name:\s*["\']([^"\']+)["\']\s*,\s*description:\s*["\']([^"\']+)["\']'

    for match in re.finditer(pattern2, source):
        tool_name = match.group(1)
        description = match.group(2)

        # Skip server name entries
        if tool_name.endswith("-server") or tool_name.endswith("-mcp-server"):
            continue

        tool = ToolDefinition(
            name=tool_name,
            description=description,
            source="mcp",
            module_path=f"@modelcontextprotocol/server-{server_name}",
            category=server_name,
            parameters=[],  # Would need more parsing for inputSchema
            return_type="object",
            tags=[server_name],
        )
        tools.append(tool)

    return tools


def extract_tool_from_config(tool_name: str, config_block: str, server_name: str) -> ToolDefinition | None:
    """Extract a tool definition from a registerTool config block."""
    try:

        # Extract title
        title_match = re.search(r'title\s*:\s*["\']([^"\']+)["\']', config_block)
        title = title_match.group(1) if title_match else tool_name

        # Extract description (may span multiple lines with +)
        desc_match = re.search(
            r'description\s*:\s*(?:["\']([^"\']+)["\']|([^,]+))',
            config_block
        )
        if desc_match:
            description = desc_match.group(1) or desc_match.group(2)
            # Clean up multi-line string concatenation
            description = re.sub(r'"\s*\+\s*"', '', description)
            description = re.sub(r'\s+', ' ', description).strip()
        else:
            description = ""

        # Extract input parameters from inputSchema
        parameters = extract_parameters(config_block)

        # Determine category from server name
        category = server_name

        # Generate tags
        tags = [category]
        name_lower = tool_name.lower()
        if "read" in name_lower:
            tags.append("read")
        if "write" in name_lower:
            tags.append("write")
        if "search" in name_lower:
            tags.append("search")
        if "list" in name_lower:
            tags.append("list")
        if "create" in name_lower:
            tags.append("create")
        if "delete" in name_lower or "remove" in name_lower:
            tags.append("delete")

        return ToolDefinition(
            name=tool_name,
            description=description[:500] if description else title,  # Truncate long descriptions
            source="mcp",
            module_path=f"@modelcontextprotocol/server-{server_name}",
            category=category,
            parameters=parameters,
            return_type="object",  # MCP tools return structured results
            tags=list(set(tags)),
        )

    except Exception as e:
        print(f"    Error extracting {tool_name}: {e}", file=sys.stderr)
        return None


def extract_parameters(config_block: str) -> list[dict[str, Any]]:
    """Extract parameter definitions from inputSchema block."""
    parameters = []

    # Look for inputSchema definitions
    # Pattern: paramName: z.string() or paramName: z.number().optional()
    param_pattern = r'(\w+)\s*:\s*z\.(\w+)\([^)]*\)(?:\.(\w+)\([^)]*\))?(?:\.describe\(["\']([^"\']+)["\']\))?'

    for match in re.finditer(param_pattern, config_block):
        param_name = match.group(1)
        param_type = match.group(2)
        modifier = match.group(3)
        description = match.group(4) or ""

        # Skip schema-level properties
        if param_name in ("type", "content", "data", "mimeType"):
            continue

        param = {
            "name": param_name,
            "type": param_type,
            "required": modifier != "optional",
            "description": description,
        }
        parameters.append(param)

    return parameters


def infer_category_from_name(name: str) -> str:
    """Infer a semantic category from tool name."""
    name_lower = name.lower()

    if any(x in name_lower for x in ["file", "directory", "path"]):
        return "filesystem"
    if any(x in name_lower for x in ["git", "commit", "branch", "repo"]):
        return "git"
    if any(x in name_lower for x in ["fetch", "http", "url", "web"]):
        return "web"
    if any(x in name_lower for x in ["memory", "store", "retrieve"]):
        return "memory"
    if any(x in name_lower for x in ["time", "date", "timezone"]):
        return "time"

    return "general"


def extract_all_mcp_tools() -> list[ToolDefinition]:
    """Extract tool definitions from all official MCP servers."""
    all_tools: list[ToolDefinition] = []

    # Current servers repo
    print("Scanning current servers repo...")
    for server_name, source_path in MCP_SERVERS_CURRENT:
        print(f"  {server_name}...")
        source = fetch_source(GITHUB_RAW_CURRENT, source_path)

        if source is None:
            continue

        tools = extract_tools_from_typescript(source, server_name)
        print(f"    Found {len(tools)} tools")

        for tool in tools:
            print(f"      - {tool.name}")

        all_tools.extend(tools)

    # Archived servers repo
    print()
    print("Scanning archived servers repo...")
    for server_name, source_path in MCP_SERVERS_ARCHIVED:
        print(f"  {server_name}...")
        source = fetch_source(GITHUB_RAW_ARCHIVED, source_path)

        if source is None:
            continue

        tools = extract_tools_from_typescript(source, server_name)
        print(f"    Found {len(tools)} tools")

        for tool in tools:
            print(f"      - {tool.name}")

        all_tools.extend(tools)

    # Deduplicate by name (some tools might be defined similarly)
    seen_names: set[str] = set()
    unique_tools = []
    for tool in all_tools:
        if tool.name not in seen_names:
            seen_names.add(tool.name)
            unique_tools.append(tool)

    return unique_tools


def main() -> None:
    """Main entry point."""
    print("=" * 60)
    print("MCP Tool Corpus Extraction")
    print("=" * 60)
    print()
    print("Source: github.com/modelcontextprotocol/servers")
    print()

    tools = extract_all_mcp_tools()

    print()
    print(f"Extracted {len(tools)} unique tools")
    print()

    output = {
        "metadata": {
            "source": "mcp",
            "extraction_date": datetime.now(timezone.utc).isoformat(),
            "tool_count": len(tools),
            "extractor_version": "1.0.0",
            "github_repo": "modelcontextprotocol/servers",
            "notes": "Extracted from official MCP reference servers via TypeScript parsing",
        },
        "tools": [asdict(t) for t in tools],
    }

    script_dir = Path(__file__).parent
    output_dir = script_dir.parent / "data" / "raw"
    output_dir.mkdir(parents=True, exist_ok=True)
    output_path = output_dir / "mcp_tools.json"

    with open(output_path, "w") as f:
        json.dump(output, f, indent=2)

    print(f"Output written to: {output_path}")

    # Category summary
    categories: dict[str, int] = {}
    for tool in tools:
        cat = tool.category or "uncategorized"
        categories[cat] = categories.get(cat, 0) + 1

    print()
    print("Tools by server/category:")
    for cat, count in sorted(categories.items(), key=lambda x: -x[1]):
        print(f"  {cat}: {count}")


if __name__ == "__main__":
    main()
