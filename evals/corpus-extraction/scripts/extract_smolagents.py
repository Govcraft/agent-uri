#!/usr/bin/env python3
"""
Extract tool definitions from smolagents (HuggingFace) for Evaluation 1.

smolagents is the successor to transformers.agents, providing agent tools
for HuggingFace's agent framework.
"""

import importlib
import inspect
import json
import pkgutil
import sys
import warnings
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

warnings.filterwarnings("ignore", category=DeprecationWarning)
warnings.filterwarnings("ignore", category=UserWarning)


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


def infer_category(name: str, module_path: str) -> str:
    """Infer category from tool name and module."""
    name_lower = name.lower()

    if "search" in name_lower:
        return "search"
    if "web" in name_lower:
        return "web"
    if "python" in name_lower or "interpreter" in name_lower:
        return "code_execution"
    if "speech" in name_lower or "audio" in name_lower:
        return "audio"
    if "user" in name_lower or "input" in name_lower:
        return "interaction"
    if "wikipedia" in name_lower:
        return "knowledge"
    if "answer" in name_lower:
        return "response"

    return "general"


def extract_tool_definition(tool_cls: type) -> ToolDefinition | None:
    """Extract a ToolDefinition from a smolagents tool class."""
    try:
        # Instantiate to get instance attributes
        # Some tools may fail to instantiate without args
        try:
            instance = tool_cls()
            name = instance.name
            description = instance.description
            inputs = instance.inputs
            output_type = instance.output_type
        except Exception:
            # Fall back to class-level inspection
            name = getattr(tool_cls, "name", tool_cls.__name__)
            description = getattr(tool_cls, "description", tool_cls.__doc__ or "")
            inputs = getattr(tool_cls, "inputs", {})
            output_type = getattr(tool_cls, "output_type", None)

        # Convert inputs dict to parameter list
        parameters = []
        if isinstance(inputs, dict):
            for param_name, param_info in inputs.items():
                if isinstance(param_info, dict):
                    param = {
                        "name": param_name,
                        "type": param_info.get("type", "string"),
                        "required": not param_info.get("nullable", False),
                        "description": param_info.get("description", ""),
                    }
                    parameters.append(param)

        # Infer category
        category = infer_category(name, tool_cls.__module__)

        # Generate tags
        tags = [category]
        if "search" in name.lower():
            tags.append("search")
        if "web" in name.lower():
            tags.append("web")

        return ToolDefinition(
            name=name,
            description=description.strip() if description else "",
            source="smolagents",
            module_path=tool_cls.__module__,
            category=category,
            parameters=parameters,
            return_type=output_type,
            tags=list(set(tags)),
        )

    except Exception as e:
        print(f"  Error extracting {tool_cls.__name__}: {e}", file=sys.stderr)
        return None


def extract_all_smolagents_tools() -> list[ToolDefinition]:
    """Extract all tool definitions from smolagents."""
    print("Importing smolagents...")

    try:
        import smolagents
    except ImportError as e:
        print(f"Error: Could not import smolagents: {e}", file=sys.stderr)
        print("Install with: uv add smolagents", file=sys.stderr)
        sys.exit(1)

    tools: list[ToolDefinition] = []
    seen_classes: set[int] = set()

    print("Scanning smolagents package...")

    for importer, modname, ispkg in pkgutil.walk_packages(
        smolagents.__path__, prefix="smolagents."
    ):
        try:
            module = importlib.import_module(modname)
        except Exception:
            continue

        for name, obj in inspect.getmembers(module, inspect.isclass):
            if id(obj) in seen_classes:
                continue

            # Check if it looks like a tool class
            if not obj.__module__.startswith("smolagents"):
                continue

            # Must have tool-like attributes
            if not (
                hasattr(obj, "name")
                or hasattr(obj, "description")
                or hasattr(obj, "inputs")
            ):
                continue

            # Skip base classes
            if name in ("Tool", "BaseTool", "PipelineTool"):
                continue

            seen_classes.add(id(obj))
            tool_def = extract_tool_definition(obj)
            if tool_def:
                tools.append(tool_def)
                print(f"  Found: {tool_def.name} ({tool_def.category})")

    # Deduplicate by name
    seen_names: set[str] = set()
    unique_tools = []
    for tool in tools:
        if tool.name not in seen_names:
            seen_names.add(tool.name)
            unique_tools.append(tool)

    return unique_tools


def main() -> None:
    """Main entry point."""
    print("=" * 60)
    print("smolagents Tool Corpus Extraction")
    print("=" * 60)
    print()

    tools = extract_all_smolagents_tools()

    print()
    print(f"Extracted {len(tools)} unique tools")
    print()

    output = {
        "metadata": {
            "source": "smolagents",
            "extraction_date": datetime.now(timezone.utc).isoformat(),
            "tool_count": len(tools),
            "extractor_version": "1.0.0",
            "notes": "smolagents is the successor to transformers.agents (deprecated in transformers v4.52)",
        },
        "tools": [asdict(t) for t in tools],
    }

    script_dir = Path(__file__).parent
    output_dir = script_dir.parent / "data" / "raw"
    output_dir.mkdir(parents=True, exist_ok=True)
    output_path = output_dir / "smolagents_tools.json"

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
