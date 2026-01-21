#!/usr/bin/env python3
"""
Extract tool definitions from community MCP servers for Evaluation 1.

This script:
1. Fetches the awesome-mcp-servers README from GitHub
2. Parses GitHub repo URLs from the markdown
3. For each repo, fetches source files and extracts tool definitions
"""

import json
import re
import sys
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

# Add parent to path for utils import
sys.path.insert(0, str(Path(__file__).parent))

from utils.github_client import GitHubClient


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


# Regex patterns for extracting tools from TypeScript/JavaScript
PATTERNS = {
    # Pattern 1: server.tool("name", ...) - common MCP pattern
    "server_tool": r'(?:server|this)\.tool\s*\(\s*["\']([^"\']+)["\']\s*,\s*["\']([^"\']+)["\']',
    # Pattern 2: { name: "...", description: "..." } in tools array
    "tools_array": r'\{\s*name:\s*["\']([^"\']+)["\']\s*,\s*description:\s*["\']([^"\']*)["\']',
    # Pattern 3: registerTool("name", { description: "..." })
    "register_tool": r'registerTool\s*\(\s*["\']([^"\']+)["\']\s*,\s*\{[^}]*description:\s*["\']([^"\']*)["\']',
    # Pattern 4: name: "tool_name" followed by description: "..." (common in configs)
    "name_desc_pair": r'name:\s*["\']([^"\']+)["\']\s*,\s*description:\s*["\']([^"\']*)["\']',
    # Pattern 5: Python MCP pattern: @mcp.tool() def tool_name(): """description"""
    "python_decorator": r'@(?:mcp\.)?tool\s*\([^)]*\)\s*(?:async\s+)?def\s+(\w+)\s*\([^)]*\)\s*(?:->.*?)?\s*:\s*(?:r?"{3}|r?\'{3})([^"\']+)',
    # Pattern 6: Tool class with name/description
    "tool_class": r'class\s+(\w+Tool)\s*[^{]*\{\s*[^}]*name\s*=\s*["\']([^"\']+)["\'][^}]*description\s*=\s*["\']([^"\']*)["\']',
}

# Common file patterns to search for tools
SOURCE_PATTERNS = [
    "src/index.ts",
    "src/index.js",
    "index.ts",
    "index.js",
    "src/tools.ts",
    "src/tools.js",
    "src/server.ts",
    "src/server.js",
    "server.ts",
    "server.js",
    "main.ts",
    "main.js",
    "src/main.ts",
    "src/main.py",
    "server.py",
    "main.py",
    "src/server.py",
    "__init__.py",
    "src/__init__.py",
    "src/mcp_server.ts",
    "src/tools/index.ts",
    "lib/index.ts",
    "lib/server.ts",
]

# Curated list of well-known MCP servers with standard tool patterns
# Format: (owner, repo, category)
CURATED_MCP_SERVERS = [
    # Database servers
    ("benborber", "mcp-server-mysql", "database"),
    ("ktanaka101", "mcp-server-duckdb", "database"),
    ("ergut", "mcp-bigquery-server", "database"),
    ("cyanheads", "atlas-mcp-server", "database"),  # MongoDB
    # Development tools
    ("pydantic", "pydantic-ai-mcp-agent-example", "development"),
    ("anthropics", "anthropic-cookbook", "development"),
    # Cloud services
    ("aws-samples", "aws-mcp-servers", "cloud"),
    ("rishikavikondala", "mcp-server-aws", "cloud"),
    # Search and web
    ("nicholaschen", "mcp-server-tavily", "search"),
    ("pico-inc", "mcp-server-firecrawl", "web"),
    ("nicholaschen", "mcp-server-exa", "search"),
    # Productivity
    ("makenotion", "notion-mcp", "productivity"),
    ("cyanheads", "zotero-mcp-server", "research"),
    ("Ejb503", "systemprompt-mcp-notion", "productivity"),
    # AI/ML
    ("anthropics", "mcp-servers-demo", "ai"),
    ("google-gemini", "mcp-servers", "ai"),
    # Communication
    ("hannesrudolph", "mcp-server-gmail", "communication"),
    # Filesystem extensions
    ("nicholaschen", "mcp-server-s3", "filesystem"),
]


def parse_awesome_readme(content: str) -> list[tuple[str, str, str]]:
    """
    Parse the awesome-mcp-servers README to extract GitHub repo URLs.

    Returns list of (owner, repo, category) tuples.
    """
    repos = []

    # Pattern for GitHub repo links: [name](https://github.com/owner/repo)
    pattern = r'\[([^\]]+)\]\(https://github\.com/([^/]+)/([^/)]+)(?:/[^)]*)?\)'

    current_category = "general"

    for line in content.split("\n"):
        # Track section headers for categorization
        if line.startswith("##"):
            # Extract category from header
            header = line.lstrip("#").strip().lower()
            # Map common header patterns to categories
            if "database" in header or "sql" in header:
                current_category = "database"
            elif "file" in header or "storage" in header:
                current_category = "filesystem"
            elif "search" in header or "web" in header:
                current_category = "web"
            elif "cloud" in header or "aws" in header or "azure" in header:
                current_category = "cloud"
            elif "communication" in header or "chat" in header or "slack" in header:
                current_category = "communication"
            elif "dev" in header or "git" in header or "code" in header:
                current_category = "development"
            elif "ai" in header or "llm" in header or "model" in header:
                current_category = "ai"
            elif "data" in header or "analytics" in header:
                current_category = "data"
            else:
                current_category = "general"

        for match in re.finditer(pattern, line):
            _, owner, repo = match.groups()
            # Clean up repo name (remove .git suffix, etc.)
            repo = repo.rstrip("/").replace(".git", "")
            # Skip non-MCP repos
            if any(skip in repo.lower() for skip in ["awesome", "template", "example", "tutorial"]):
                continue
            repos.append((owner, repo, current_category))

    return repos


def extract_tools_from_source(
    source: str, repo_name: str, category: str
) -> list[ToolDefinition]:
    """Extract tool definitions from source code using regex patterns."""
    tools = []
    seen_names = set()

    # Try each pattern
    for pattern_name, pattern in PATTERNS.items():
        for match in re.finditer(pattern, source, re.MULTILINE | re.DOTALL):
            groups = match.groups()

            if pattern_name == "tool_class":
                # Class pattern has class_name, tool_name, description
                _, tool_name, description = groups
            elif pattern_name == "python_decorator":
                # Python decorator: function_name, docstring
                tool_name = groups[0]
                description = groups[1].split("\n")[0].strip() if groups[1] else ""
            else:
                # Most patterns: tool_name, description
                tool_name = groups[0]
                description = groups[1] if len(groups) > 1 else ""

            # Skip if already seen
            if tool_name in seen_names:
                continue

            # Skip server/infrastructure names
            if any(
                skip in tool_name.lower()
                for skip in ["server", "client", "handler", "config", "setup"]
            ):
                continue

            seen_names.add(tool_name)

            # Generate tags
            tags = [category]
            name_lower = tool_name.lower()
            for tag in ["read", "write", "search", "list", "create", "delete", "update", "get", "set"]:
                if tag in name_lower:
                    tags.append(tag)

            tool = ToolDefinition(
                name=tool_name,
                description=description[:500].strip() if description else f"Tool from {repo_name}",
                source="mcp_community",
                module_path=f"mcp-community/{repo_name}",
                category=category,
                parameters=[],  # Would need deeper parsing for parameters
                return_type="object",
                tags=list(set(tags)),
            )
            tools.append(tool)

    return tools


def fetch_repo_tools(
    client: GitHubClient, owner: str, repo: str, category: str
) -> list[ToolDefinition]:
    """Fetch and extract tools from a single repository."""
    tools = []

    # Try common source file patterns
    for source_path in SOURCE_PATTERNS:
        content = client.fetch_raw(owner, repo, source_path, use_cache=True)
        if content:
            extracted = extract_tools_from_source(content, repo, category)
            tools.extend(extracted)
            if extracted:
                print(f"    {source_path}: {len(extracted)} tools")

    # If no tools found in standard locations, try to find package.json and follow main
    if not tools:
        pkg_json = client.fetch_raw(owner, repo, "package.json", use_cache=True)
        if pkg_json:
            try:
                pkg = json.loads(pkg_json)
                main = pkg.get("main", pkg.get("module", ""))
                if main and main not in SOURCE_PATTERNS:
                    content = client.fetch_raw(owner, repo, main, use_cache=True)
                    if content:
                        extracted = extract_tools_from_source(content, repo, category)
                        tools.extend(extracted)
                        if extracted:
                            print(f"    {main}: {len(extracted)} tools")
            except json.JSONDecodeError:
                pass

    return tools


def extract_all_community_tools() -> list[ToolDefinition]:
    """Extract tools from all community MCP servers."""
    client = GitHubClient()
    all_tools: list[ToolDefinition] = []

    # First, extract from curated list of known MCP servers
    print("Extracting from curated MCP servers...")
    print()

    for i, (owner, repo, category) in enumerate(CURATED_MCP_SERVERS, 1):
        print(f"[{i}/{len(CURATED_MCP_SERVERS)}] {owner}/{repo} ({category})")

        try:
            tools = fetch_repo_tools(client, owner, repo, category)
            all_tools.extend(tools)

            if tools:
                print(f"  -> {len(tools)} tools extracted")
            else:
                print("  -> No tools found")
        except Exception as e:
            print(f"  -> Error: {e}", file=sys.stderr)

    print()
    print(f"Curated servers: {len(all_tools)} tools")
    print()

    # Then, optionally extract from awesome-mcp-servers
    print("Fetching awesome-mcp-servers README...")
    readme = client.fetch_readme("punkpeye", "awesome-mcp-servers")
    if not readme:
        print("Warning: Could not fetch awesome-mcp-servers README", file=sys.stderr)
        readme_repos = []
    else:
        readme_repos = parse_awesome_readme(readme)
        print(f"Found {len(readme_repos)} repositories in awesome list")

    # Limit to first N repos to avoid excessive API calls during development
    max_repos = int(sys.argv[1]) if len(sys.argv) > 1 else 50
    readme_repos = readme_repos[:max_repos]

    print()
    print(f"Scanning {len(readme_repos)} repositories from awesome list...")
    print()

    for i, (owner, repo, category) in enumerate(readme_repos, 1):
        # Skip if already in curated list
        if any(c[0] == owner and c[1] == repo for c in CURATED_MCP_SERVERS):
            continue

        print(f"[{i}/{len(readme_repos)}] {owner}/{repo} ({category})")

        try:
            tools = fetch_repo_tools(client, owner, repo, category)
            all_tools.extend(tools)

            if tools:
                print(f"  -> {len(tools)} tools extracted")
            else:
                print("  -> No tools found")
        except Exception as e:
            print(f"  -> Error: {e}", file=sys.stderr)

    # Deduplicate by name (prefer first occurrence)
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
    print("MCP Community Server Tool Extraction")
    print("=" * 60)
    print()
    print("Source: github.com/punkpeye/awesome-mcp-servers")
    print()

    tools = extract_all_community_tools()

    print()
    print(f"Extracted {len(tools)} unique tools")
    print()

    output = {
        "metadata": {
            "source": "mcp_community",
            "extraction_date": datetime.now(timezone.utc).isoformat(),
            "tool_count": len(tools),
            "extractor_version": "1.0.0",
            "github_source": "punkpeye/awesome-mcp-servers",
            "notes": "Extracted from community MCP servers via source code parsing",
        },
        "tools": [asdict(t) for t in tools],
    }

    script_dir = Path(__file__).parent
    output_dir = script_dir.parent / "data" / "raw"
    output_dir.mkdir(parents=True, exist_ok=True)
    output_path = output_dir / "mcp_community_tools.json"

    with open(output_path, "w") as f:
        json.dump(output, f, indent=2)

    print(f"Output written to: {output_path}")

    # Category summary
    categories: dict[str, int] = {}
    for tool in tools:
        cat = tool.category or "uncategorized"
        categories[cat] = categories.get(cat, 0) + 1

    print()
    print("Tools by category:")
    for cat, count in sorted(categories.items(), key=lambda x: -x[1]):
        print(f"  {cat}: {count}")


if __name__ == "__main__":
    main()
