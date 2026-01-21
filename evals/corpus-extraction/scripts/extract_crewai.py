#!/usr/bin/env python3
"""
Extract tool definitions from CrewAI for Evaluation 1.

CrewAI provides a collection of pre-built tools for agent workflows.
This script introspects crewai_tools to extract tool metadata.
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
    """Infer category from tool name and module path."""
    name_lower = name.lower()
    module_lower = module_path.lower()

    if any(x in name_lower or x in module_lower for x in ["search", "serp", "google"]):
        return "search"
    if any(x in name_lower or x in module_lower for x in ["web", "scrape", "browser"]):
        return "web"
    if any(x in name_lower or x in module_lower for x in ["file", "directory", "read", "write"]):
        return "filesystem"
    if any(x in name_lower or x in module_lower for x in ["code", "python", "execute"]):
        return "code_execution"
    if any(x in name_lower or x in module_lower for x in ["github", "git"]):
        return "git"
    if any(x in name_lower or x in module_lower for x in ["sql", "database", "db"]):
        return "database"
    if any(x in name_lower or x in module_lower for x in ["pdf", "doc", "document"]):
        return "document"
    if any(x in name_lower or x in module_lower for x in ["youtube", "video"]):
        return "media"
    if any(x in name_lower or x in module_lower for x in ["rag", "embed", "vector"]):
        return "retrieval"

    return "general"


def extract_parameters_from_schema(tool_class: type) -> list[dict[str, Any]]:
    """Extract parameter information from tool's args_schema if available."""
    parameters = []

    args_schema = getattr(tool_class, "args_schema", None)
    if args_schema is not None:
        try:
            # Pydantic v2
            if hasattr(args_schema, "model_fields"):
                for field_name, field_info in args_schema.model_fields.items():
                    param = {
                        "name": field_name,
                        "type": str(field_info.annotation) if field_info.annotation else "Any",
                        "required": field_info.is_required(),
                        "description": field_info.description or "",
                    }
                    parameters.append(param)
            # Pydantic v1 fallback
            elif hasattr(args_schema, "__fields__"):
                for field_name, field in args_schema.__fields__.items():
                    param = {
                        "name": field_name,
                        "type": str(field.outer_type_) if hasattr(field, "outer_type_") else "Any",
                        "required": field.required,
                        "description": field.field_info.description or "",
                    }
                    parameters.append(param)
        except Exception:
            pass

    return parameters


def is_tool_class(obj: Any) -> bool:
    """Check if an object is a CrewAI tool class."""
    if not inspect.isclass(obj):
        return False

    # Check for BaseTool inheritance
    try:
        from crewai.tools import BaseTool

        if issubclass(obj, BaseTool) and obj is not BaseTool:
            return True
    except ImportError:
        pass

    # Also check crewai_tools base classes
    try:
        from crewai_tools import BaseTool as CrewAIBaseTool

        if issubclass(obj, CrewAIBaseTool) and obj is not CrewAIBaseTool:
            return True
    except ImportError:
        pass

    # Fallback: check for tool-like attributes
    return (
        hasattr(obj, "name")
        and hasattr(obj, "description")
        and (hasattr(obj, "_run") or hasattr(obj, "run"))
    )


def extract_tool_definition(tool_class: type, module_path: str) -> ToolDefinition | None:
    """Extract a ToolDefinition from a CrewAI tool class."""
    try:
        # Get name - prefer class attribute, fall back to class name
        name = getattr(tool_class, "name", None)
        if name is None or not isinstance(name, str):
            # Try to derive from class name
            class_name = tool_class.__name__
            # Convert CamelCase to snake_case
            name = "".join(
                ["_" + c.lower() if c.isupper() else c for c in class_name]
            ).lstrip("_")

        # Get description
        description = getattr(tool_class, "description", None)
        if description is None or not isinstance(description, str):
            description = tool_class.__doc__ or ""

        description = description.strip()

        # Extract category
        category = infer_category(name, module_path)

        # Extract parameters
        parameters = extract_parameters_from_schema(tool_class)

        # Generate tags
        tags = [category]
        name_lower = name.lower()
        for tag in ["search", "read", "write", "create", "delete", "list", "get"]:
            if tag in name_lower:
                tags.append(tag)

        return ToolDefinition(
            name=name,
            description=description[:500] if description else f"CrewAI {tool_class.__name__}",
            source="crewai_tools",
            module_path=module_path,
            category=category,
            parameters=parameters,
            return_type="str",  # CrewAI tools typically return strings
            tags=list(set(tags)),
        )

    except Exception as e:
        print(f"  Error extracting {tool_class.__name__}: {e}", file=sys.stderr)
        return None


def extract_all_crewai_tools() -> list[ToolDefinition]:
    """Extract all tool definitions from crewai_tools."""
    print("Importing crewai_tools...")

    try:
        import crewai_tools
    except ImportError as e:
        print(f"Error: Could not import crewai_tools: {e}", file=sys.stderr)
        print("Install with: uv add crewai-tools", file=sys.stderr)
        sys.exit(1)

    tools: list[ToolDefinition] = []
    seen_classes: set[int] = set()

    print("Scanning crewai_tools package...")

    # First, check top-level exports
    for name in dir(crewai_tools):
        if name.startswith("_"):
            continue

        obj = getattr(crewai_tools, name)
        if is_tool_class(obj) and id(obj) not in seen_classes:
            seen_classes.add(id(obj))
            module_path = getattr(obj, "__module__", "crewai_tools")
            tool_def = extract_tool_definition(obj, module_path)
            if tool_def:
                tools.append(tool_def)
                print(f"  Found: {tool_def.name} ({tool_def.category})")

    # Then walk submodules
    for importer, modname, ispkg in pkgutil.walk_packages(
        crewai_tools.__path__, prefix="crewai_tools."
    ):
        # Skip test/utility modules
        if any(skip in modname for skip in ["test", "utils", "base", "__pycache__"]):
            continue

        try:
            module = importlib.import_module(modname)
        except Exception:
            continue

        for name, obj in inspect.getmembers(module, inspect.isclass):
            if id(obj) in seen_classes:
                continue

            if not obj.__module__.startswith("crewai"):
                continue

            if is_tool_class(obj):
                seen_classes.add(id(obj))
                tool_def = extract_tool_definition(obj, obj.__module__)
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
    print("CrewAI Tool Corpus Extraction")
    print("=" * 60)
    print()

    tools = extract_all_crewai_tools()

    print()
    print(f"Extracted {len(tools)} unique tools")
    print()

    output = {
        "metadata": {
            "source": "crewai_tools",
            "extraction_date": datetime.now(timezone.utc).isoformat(),
            "tool_count": len(tools),
            "extractor_version": "1.0.0",
            "notes": "Extracted from crewai-tools package via Python introspection",
        },
        "tools": [asdict(t) for t in tools],
    }

    script_dir = Path(__file__).parent
    output_dir = script_dir.parent / "data" / "raw"
    output_dir.mkdir(parents=True, exist_ok=True)
    output_path = output_dir / "crewai_tools.json"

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
