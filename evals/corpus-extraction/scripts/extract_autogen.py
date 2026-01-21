#!/usr/bin/env python3
"""
Extract tool definitions from AutoGen for Evaluation 1.

AutoGen provides tools via autogen_ext.tools and autogen_core.tools.
This script introspects these packages to extract tool metadata.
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
from typing import Any, get_type_hints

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
    combined = f"{module_path}_{name}".lower()

    if any(x in combined for x in ["code", "python", "execute", "interpreter"]):
        return "code_execution"
    if any(x in combined for x in ["file", "directory", "read", "write"]):
        return "filesystem"
    if any(x in combined for x in ["http", "web", "fetch", "request"]):
        return "web"
    if any(x in combined for x in ["function", "callable"]):
        return "function"
    if any(x in combined for x in ["llm", "model", "chat"]):
        return "ai"

    return "general"


def extract_parameters(obj: Any) -> list[dict[str, Any]]:
    """Extract parameter information from a tool object."""
    parameters = []

    # Check for args_schema (Pydantic model)
    args_schema = getattr(obj, "args_schema", None)
    if args_schema and hasattr(args_schema, "model_fields"):
        try:
            for field_name, field_info in args_schema.model_fields.items():
                param = {
                    "name": field_name,
                    "type": str(field_info.annotation) if field_info.annotation else "Any",
                    "required": field_info.is_required(),
                    "description": field_info.description or "",
                }
                parameters.append(param)
        except Exception:
            pass

    # Check for schema property
    elif hasattr(obj, "schema") and callable(getattr(obj, "schema")):
        try:
            schema = obj.schema()
            if isinstance(schema, dict) and "properties" in schema:
                required = schema.get("required", [])
                for prop_name, prop_info in schema["properties"].items():
                    param = {
                        "name": prop_name,
                        "type": prop_info.get("type", "Any"),
                        "required": prop_name in required,
                        "description": prop_info.get("description", ""),
                    }
                    parameters.append(param)
        except Exception:
            pass

    return parameters


def is_tool_class(obj: Any) -> bool:
    """Check if an object is an AutoGen tool class."""
    if not inspect.isclass(obj):
        return False

    # Skip abstract/base classes
    class_name = obj.__name__
    if class_name in ("BaseTool", "Tool", "FunctionTool"):
        return False

    # Check for tool-like attributes
    has_name = hasattr(obj, "name") or hasattr(obj, "__name__")
    has_desc = hasattr(obj, "description") or hasattr(obj, "__doc__")
    has_run = hasattr(obj, "run") or hasattr(obj, "__call__") or hasattr(obj, "execute")

    return has_name and has_desc and has_run


def extract_tool_definition(tool_class: type, module_path: str) -> ToolDefinition | None:
    """Extract a ToolDefinition from an AutoGen tool class."""
    try:
        # Get name
        name = getattr(tool_class, "name", None)
        if name is None or not isinstance(name, str):
            name = tool_class.__name__
            # Convert CamelCase to snake_case
            name = "".join(
                ["_" + c.lower() if c.isupper() else c for c in name]
            ).lstrip("_")

        # Get description
        description = getattr(tool_class, "description", None)
        if description is None or not isinstance(description, str):
            description = tool_class.__doc__ or ""

        description = description.strip()

        # Extract category
        category = infer_category(name, module_path)

        # Extract parameters
        parameters = extract_parameters(tool_class)

        # Generate tags
        tags = [category]
        name_lower = name.lower()
        for tag in ["execute", "run", "call", "invoke"]:
            if tag in name_lower:
                tags.append(tag)

        return ToolDefinition(
            name=name,
            description=description[:500] if description else f"AutoGen {tool_class.__name__}",
            source="autogen",
            module_path=module_path,
            category=category,
            parameters=parameters,
            return_type="Any",
            tags=list(set(tags)),
        )

    except Exception as e:
        print(f"  Error extracting {tool_class.__name__}: {e}", file=sys.stderr)
        return None


def extract_all_autogen_tools() -> list[ToolDefinition]:
    """Extract all tool definitions from AutoGen packages."""
    tools: list[ToolDefinition] = []
    seen_classes: set[int] = set()

    # Try to import autogen packages
    autogen_packages = []

    print("Importing AutoGen packages...")

    # Try autogen_ext.tools
    try:
        import autogen_ext.tools as ext_tools

        autogen_packages.append(("autogen_ext.tools", ext_tools))
        print("  Found autogen_ext.tools")
    except ImportError:
        print("  autogen_ext.tools not available")

    # Try autogen_core.tools
    try:
        import autogen_core.tools as core_tools

        autogen_packages.append(("autogen_core.tools", core_tools))
        print("  Found autogen_core.tools")
    except ImportError:
        print("  autogen_core.tools not available")

    # Try autogen.tools (older versions)
    try:
        import autogen.tools as old_tools

        autogen_packages.append(("autogen.tools", old_tools))
        print("  Found autogen.tools")
    except ImportError:
        pass

    if not autogen_packages:
        print("Error: No AutoGen tool packages found", file=sys.stderr)
        print("Install with: uv add autogen-ext", file=sys.stderr)
        return []

    print()
    print("Scanning for tools...")

    for pkg_name, pkg in autogen_packages:
        # Check top-level exports
        for name in dir(pkg):
            if name.startswith("_"):
                continue

            obj = getattr(pkg, name)
            if is_tool_class(obj) and id(obj) not in seen_classes:
                seen_classes.add(id(obj))
                module_path = getattr(obj, "__module__", pkg_name)
                tool_def = extract_tool_definition(obj, module_path)
                if tool_def:
                    tools.append(tool_def)
                    print(f"  Found: {tool_def.name} ({tool_def.category})")

        # Walk submodules
        try:
            for importer, modname, ispkg in pkgutil.walk_packages(
                pkg.__path__, prefix=f"{pkg_name}."
            ):
                if any(skip in modname for skip in ["test", "_", "example"]):
                    continue

                try:
                    module = importlib.import_module(modname)
                except Exception:
                    continue

                for name, obj in inspect.getmembers(module, inspect.isclass):
                    if id(obj) in seen_classes:
                        continue

                    obj_module = getattr(obj, "__module__", "")
                    if not obj_module.startswith("autogen"):
                        continue

                    if is_tool_class(obj):
                        seen_classes.add(id(obj))
                        tool_def = extract_tool_definition(obj, obj_module)
                        if tool_def:
                            tools.append(tool_def)
                            print(f"  Found: {tool_def.name} ({tool_def.category})")
        except Exception:
            pass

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
    print("AutoGen Tool Corpus Extraction")
    print("=" * 60)
    print()

    tools = extract_all_autogen_tools()

    print()
    print(f"Extracted {len(tools)} unique tools")
    print()

    output = {
        "metadata": {
            "source": "autogen",
            "extraction_date": datetime.now(timezone.utc).isoformat(),
            "tool_count": len(tools),
            "extractor_version": "1.0.0",
            "notes": "Extracted from autogen-ext and autogen-core via Python introspection",
        },
        "tools": [asdict(t) for t in tools],
    }

    script_dir = Path(__file__).parent
    output_dir = script_dir.parent / "data" / "raw"
    output_dir.mkdir(parents=True, exist_ok=True)
    output_path = output_dir / "autogen_tools.json"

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
