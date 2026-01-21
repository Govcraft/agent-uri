#!/usr/bin/env python3
"""
Extract tool definitions from LangChain for Evaluation 1: Capability Expressiveness.

This script introspects langchain_community.tools to extract tool metadata
into a standardized JSON format for capability path mapping analysis.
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

# Suppress deprecation warnings during import
warnings.filterwarnings("ignore", category=DeprecationWarning)
warnings.filterwarnings("ignore", category=UserWarning)


@dataclass
class ToolDefinition:
    """Standardized tool definition for corpus analysis."""

    name: str
    description: str
    source: str  # e.g., "langchain_community.tools"
    module_path: str  # Full module path
    category: str | None  # Inferred category from module structure
    parameters: list[dict[str, Any]]  # Parameter schemas if available
    return_type: str | None
    tags: list[str]  # Additional classification tags


def extract_category_from_module(module_path: str) -> str | None:
    """
    Infer category from module path.

    Example: langchain_community.tools.gmail -> "gmail"
             langchain_community.tools.file_management -> "file_management"
    """
    parts = module_path.split(".")
    if len(parts) >= 3 and parts[1] == "tools":
        # Return the submodule name as category
        return parts[2] if len(parts) > 2 else None
    return None


def extract_parameters_from_schema(tool_class: type) -> list[dict[str, Any]]:
    """Extract parameter information from tool's args_schema if available."""
    parameters = []

    # Try to get args_schema (Pydantic model)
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
        except Exception as e:
            # Log but don't fail - schema extraction is best-effort
            print(f"  Warning: Could not extract schema for {tool_class.__name__}: {e}", file=sys.stderr)

    return parameters


def is_tool_class(obj: Any) -> bool:
    """Check if an object is a LangChain tool class (not instance)."""
    if not inspect.isclass(obj):
        return False

    # Check for BaseTool inheritance
    try:
        from langchain_core.tools import BaseTool

        if issubclass(obj, BaseTool) and obj is not BaseTool:
            return True
    except ImportError:
        pass

    # Fallback: check for tool-like attributes
    return hasattr(obj, "name") and hasattr(obj, "description") and hasattr(obj, "_run")


def extract_tool_definition(tool_class: type, module_path: str) -> ToolDefinition | None:
    """Extract a ToolDefinition from a tool class."""
    try:
        # Get name - prefer class attribute, fall back to class name
        name = getattr(tool_class, "name", None)
        if name is None or not isinstance(name, str):
            name = tool_class.__name__

        # Get description
        description = getattr(tool_class, "description", None)
        if description is None or not isinstance(description, str):
            description = tool_class.__doc__ or ""

        # Clean up description
        description = description.strip()

        # Extract category from module path
        category = extract_category_from_module(module_path)

        # Extract parameters
        parameters = extract_parameters_from_schema(tool_class)

        # Get return type if annotated
        return_type = None
        if hasattr(tool_class, "_run"):
            run_method = getattr(tool_class, "_run")
            if hasattr(run_method, "__annotations__"):
                return_type = str(run_method.__annotations__.get("return", ""))

        # Generate tags from various sources
        tags = []
        if category:
            tags.append(category)

        # Add tags based on common patterns in name/description
        name_lower = name.lower()
        if "search" in name_lower:
            tags.append("search")
        if "file" in name_lower or "read" in name_lower or "write" in name_lower:
            tags.append("file_operations")
        if "api" in name_lower or "request" in name_lower:
            tags.append("api")
        if "sql" in name_lower or "database" in name_lower or "query" in name_lower:
            tags.append("database")

        return ToolDefinition(
            name=name,
            description=description,
            source="langchain_community.tools",
            module_path=module_path,
            category=category,
            parameters=parameters,
            return_type=return_type,
            tags=list(set(tags)),  # Deduplicate
        )

    except Exception as e:
        print(f"  Error extracting {tool_class.__name__}: {e}", file=sys.stderr)
        return None


def walk_module_for_tools(module: Any, module_path: str, visited: set[int]) -> list[ToolDefinition]:
    """Recursively walk a module to find all tool classes."""
    tools = []

    # Avoid infinite recursion
    module_id = id(module)
    if module_id in visited:
        return tools
    visited.add(module_id)

    for name, obj in inspect.getmembers(module):
        # Skip private/dunder
        if name.startswith("_"):
            continue

        full_path = f"{module_path}.{name}"

        # Check if it's a tool class
        if is_tool_class(obj):
            # Only include if defined in this module (avoid re-exports)
            if hasattr(obj, "__module__") and obj.__module__.startswith("langchain"):
                tool_def = extract_tool_definition(obj, obj.__module__)
                if tool_def:
                    tools.append(tool_def)
                    print(f"  Found: {tool_def.name} ({tool_def.category or 'uncategorized'})")

        # Recurse into submodules
        elif inspect.ismodule(obj) and hasattr(obj, "__name__"):
            if obj.__name__.startswith("langchain_community.tools"):
                tools.extend(walk_module_for_tools(obj, obj.__name__, visited))

    return tools


def extract_all_langchain_tools() -> list[ToolDefinition]:
    """Extract all tool definitions from langchain_community.tools."""
    print("Importing langchain_community.tools...")

    try:
        import langchain_community.tools as tools_module
    except ImportError as e:
        print(f"Error: Could not import langchain_community.tools: {e}", file=sys.stderr)
        print("Install with: uv add langchain-community", file=sys.stderr)
        sys.exit(1)

    tools: list[ToolDefinition] = []
    seen_classes: set[int] = set()  # Track by class id to avoid duplicates

    print("Discovering submodules...")
    submodules = list(
        pkgutil.walk_packages(
            tools_module.__path__, prefix="langchain_community.tools."
        )
    )
    print(f"Found {len(submodules)} submodules")

    print("Importing and scanning...")
    for importer, modname, ispkg in submodules:
        # Skip utility modules
        if any(skip in modname for skip in ["utils", "prompt", "base", "__pycache__"]):
            continue

        try:
            module = importlib.import_module(modname)
        except Exception as e:
            # Many modules have optional dependencies - skip them
            print(f"  Skip {modname}: {e}", file=sys.stderr)
            continue

        # Scan module for tool classes
        for name, obj in inspect.getmembers(module, inspect.isclass):
            # Skip if already seen
            if id(obj) in seen_classes:
                continue

            # Check if it's a tool class
            if is_tool_class(obj):
                # Only include if defined in a langchain module
                obj_module = getattr(obj, "__module__", "")
                if obj_module.startswith("langchain"):
                    seen_classes.add(id(obj))
                    tool_def = extract_tool_definition(obj, obj_module)
                    if tool_def:
                        tools.append(tool_def)
                        print(f"  Found: {tool_def.name} ({tool_def.category or 'uncategorized'})")

    # Deduplicate by name (some tools may be re-exported under different class names)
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
    print("LangChain Tool Corpus Extraction")
    print("=" * 60)
    print()

    tools = extract_all_langchain_tools()

    print()
    print(f"Extracted {len(tools)} unique tools")
    print()

    # Build output structure
    output = {
        "metadata": {
            "source": "langchain_community.tools",
            "extraction_date": datetime.now(timezone.utc).isoformat(),
            "tool_count": len(tools),
            "extractor_version": "1.0.0",
        },
        "tools": [asdict(t) for t in tools],
    }

    # Determine output path
    script_dir = Path(__file__).parent
    output_dir = script_dir.parent / "data" / "raw"
    output_dir.mkdir(parents=True, exist_ok=True)
    output_path = output_dir / "langchain_tools.json"

    # Write output
    with open(output_path, "w") as f:
        json.dump(output, f, indent=2)

    print(f"Output written to: {output_path}")

    # Print category summary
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
