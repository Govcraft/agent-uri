#!/usr/bin/env python3
"""
Extract tool definitions from Microsoft Semantic Kernel for Evaluation 1.

Semantic Kernel provides plugins with @kernel_function decorated methods.
This script introspects semantic_kernel.core_plugins to extract function metadata.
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


def infer_category(name: str, plugin_name: str) -> str:
    """Infer category from function name and plugin name."""
    combined = f"{plugin_name}_{name}".lower()

    if any(x in combined for x in ["file", "directory", "read", "write", "io"]):
        return "filesystem"
    if any(x in combined for x in ["http", "web", "url", "request"]):
        return "web"
    if any(x in combined for x in ["math", "calculate", "arithmetic"]):
        return "math"
    if any(x in combined for x in ["time", "date", "timezone", "wait"]):
        return "time"
    if any(x in combined for x in ["text", "string", "format"]):
        return "text"
    if any(x in combined for x in ["conversation", "summary", "chat"]):
        return "conversation"

    return "general"


def extract_function_parameters(func: Any) -> list[dict[str, Any]]:
    """Extract parameter information from a function."""
    parameters = []

    try:
        sig = inspect.signature(func)
        hints = get_type_hints(func) if hasattr(func, "__annotations__") else {}

        for param_name, param in sig.parameters.items():
            # Skip self, kernel, and context parameters
            if param_name in ("self", "kernel", "context", "service_id"):
                continue

            param_type = hints.get(param_name, Any)
            type_str = getattr(param_type, "__name__", str(param_type))

            param_info = {
                "name": param_name,
                "type": type_str,
                "required": param.default == inspect.Parameter.empty,
                "description": "",
            }
            parameters.append(param_info)

    except Exception:
        pass

    return parameters


def is_kernel_function(method: Any) -> bool:
    """Check if a method is decorated with @kernel_function."""
    # Check for __kernel_function__ attribute set by the decorator
    if hasattr(method, "__kernel_function__"):
        return True

    # Check for __kernel_function_name__ attribute
    if hasattr(method, "__kernel_function_name__"):
        return True

    # Check metadata
    if hasattr(method, "__func__"):
        method = method.__func__

    return hasattr(method, "__kernel_function_metadata__")


def extract_plugin_functions(plugin_class: type, plugin_name: str) -> list[ToolDefinition]:
    """Extract all kernel functions from a plugin class."""
    tools = []

    for method_name, method in inspect.getmembers(plugin_class):
        if method_name.startswith("_"):
            continue

        # Check if it's a kernel function
        if not callable(method):
            continue

        # Get the actual function
        func = method
        if hasattr(method, "__func__"):
            func = method.__func__

        # Check for kernel function markers
        is_kf = is_kernel_function(func)

        # Also include methods with docstrings that look like tools
        if not is_kf and not (func.__doc__ and len(func.__doc__) > 10):
            continue

        # Skip obvious non-tool methods
        if method_name in ("invoke", "run", "__init__", "__call__"):
            continue

        # Get description
        description = ""
        if hasattr(func, "__kernel_function_description__"):
            description = func.__kernel_function_description__
        elif func.__doc__:
            description = func.__doc__.split("\n")[0].strip()

        # Get function name (may be overridden by decorator)
        func_name = method_name
        if hasattr(func, "__kernel_function_name__"):
            func_name = func.__kernel_function_name__

        # Build full tool name: plugin_function
        full_name = f"{plugin_name}_{func_name}"

        # Extract parameters
        parameters = extract_function_parameters(func)

        # Get return type
        return_type = None
        try:
            hints = get_type_hints(func)
            if "return" in hints:
                return_type = getattr(hints["return"], "__name__", str(hints["return"]))
        except Exception:
            pass

        # Infer category
        category = infer_category(func_name, plugin_name)

        # Generate tags
        tags = [category, plugin_name.lower()]

        tool = ToolDefinition(
            name=full_name,
            description=description[:500] if description else f"Semantic Kernel {plugin_name}.{func_name}",
            source="semantic_kernel",
            module_path=f"semantic_kernel.core_plugins.{plugin_name}",
            category=category,
            parameters=parameters,
            return_type=return_type,
            tags=list(set(tags)),
        )
        tools.append(tool)

    return tools


def extract_all_semantic_kernel_tools() -> list[ToolDefinition]:
    """Extract all tool definitions from Semantic Kernel core plugins."""
    print("Importing semantic_kernel...")

    try:
        import semantic_kernel
        from semantic_kernel.core_plugins import (
            ConversationSummaryPlugin,
            FileIOPlugin,
            HttpPlugin,
            MathPlugin,
            TextPlugin,
            TimePlugin,
            WaitPlugin,
        )
    except ImportError as e:
        print(f"Warning: Could not import semantic_kernel: {e}", file=sys.stderr)
        print("Install with: uv pip install --prerelease=allow semantic-kernel>=1.39.0", file=sys.stderr)
        print("Returning empty tool list.", file=sys.stderr)
        return []

    tools: list[ToolDefinition] = []

    # Known core plugins
    plugins = [
        ("ConversationSummary", ConversationSummaryPlugin),
        ("FileIO", FileIOPlugin),
        ("Http", HttpPlugin),
        ("Math", MathPlugin),
        ("Text", TextPlugin),
        ("Time", TimePlugin),
        ("Wait", WaitPlugin),
    ]

    print("Scanning core plugins...")

    for plugin_name, plugin_class in plugins:
        print(f"  {plugin_name}...")
        plugin_tools = extract_plugin_functions(plugin_class, plugin_name)
        tools.extend(plugin_tools)
        for tool in plugin_tools:
            print(f"    - {tool.name}")

    # Try to discover additional plugins
    try:
        import semantic_kernel.core_plugins as core_plugins

        for importer, modname, ispkg in pkgutil.walk_packages(
            core_plugins.__path__, prefix="semantic_kernel.core_plugins."
        ):
            try:
                module = importlib.import_module(modname)
                for name, obj in inspect.getmembers(module, inspect.isclass):
                    if name.endswith("Plugin") and obj not in [p[1] for p in plugins]:
                        plugin_tools = extract_plugin_functions(obj, name.replace("Plugin", ""))
                        if plugin_tools:
                            print(f"  {name} (discovered)...")
                            tools.extend(plugin_tools)
            except Exception:
                continue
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
    print("Semantic Kernel Tool Corpus Extraction")
    print("=" * 60)
    print()

    tools = extract_all_semantic_kernel_tools()

    print()
    print(f"Extracted {len(tools)} unique tools")
    print()

    output = {
        "metadata": {
            "source": "semantic_kernel",
            "extraction_date": datetime.now(timezone.utc).isoformat(),
            "tool_count": len(tools),
            "extractor_version": "1.0.0",
            "notes": "Extracted from semantic-kernel core_plugins via Python introspection",
        },
        "tools": [asdict(t) for t in tools],
    }

    script_dir = Path(__file__).parent
    output_dir = script_dir.parent / "data" / "raw"
    output_dir.mkdir(parents=True, exist_ok=True)
    output_path = output_dir / "semantic_kernel_tools.json"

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
