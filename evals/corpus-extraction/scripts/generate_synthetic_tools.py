#!/usr/bin/env python3
"""
Generate synthetic tool definitions to stress-test collision detection.

This script creates tools designed to expose collision scenarios:
- Exact name collisions from different "sources"
- Semantic equivalents (web_search vs search_web vs google_search)
- Case variants (ReadFile vs readFile vs read_file)
- Action-object permutations (create_user vs user_create vs add_user)
- Prefix collisions (read vs read_file vs read_lines)
"""

import json
import random
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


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
    synthetic_scenario: str  # Added field for synthetic tools


# Synthetic sources to simulate different frameworks/providers
SYNTHETIC_SOURCES = [
    "provider_alpha",
    "provider_beta",
    "provider_gamma",
    "provider_delta",
    "provider_epsilon",
]

# Categories for tool generation
CATEGORIES = [
    "filesystem",
    "database",
    "web",
    "communication",
    "code_execution",
    "search",
    "ai",
    "cloud",
]


def generate_exact_collision_tools() -> list[ToolDefinition]:
    """
    Generate tools with exact same names from different sources.

    This tests collision detection for flat namespaces.
    """
    tools = []

    # Common tool names that would appear across frameworks
    collision_names = [
        ("search", "Execute a search query", "search"),
        ("read", "Read data from a source", "filesystem"),
        ("write", "Write data to a destination", "filesystem"),
        ("execute", "Execute a command or code", "code_execution"),
        ("send", "Send a message or request", "communication"),
        ("get", "Retrieve a resource", "general"),
        ("create", "Create a new resource", "general"),
        ("delete", "Delete a resource", "general"),
        ("list", "List available resources", "general"),
        ("fetch", "Fetch data from a URL", "web"),
    ]

    for name, desc, category in collision_names:
        for source in SYNTHETIC_SOURCES:
            tools.append(
                ToolDefinition(
                    name=name,
                    description=f"{desc} ({source} implementation)",
                    source="synthetic",
                    module_path=f"synthetic/{source}/{name}",
                    category=category,
                    parameters=[{"name": "input", "type": "string", "required": True, "description": "Input data"}],
                    return_type="string",
                    tags=[category, "collision_test"],
                    synthetic_scenario="exact_collision",
                )
            )

    return tools


def generate_semantic_equivalent_tools() -> list[ToolDefinition]:
    """
    Generate semantically equivalent tools with different naming conventions.

    These should map to the same capability but have different names.
    """
    tools = []

    # Groups of semantically equivalent names
    equivalents = [
        # Search variants
        (["web_search", "search_web", "google_search", "internet_search", "online_search"], "search", "Search the web"),
        # File read variants
        (["read_file", "file_read", "load_file", "get_file_contents", "read_text"], "filesystem", "Read file contents"),
        # File write variants
        (["write_file", "file_write", "save_file", "put_file_contents", "write_text"], "filesystem", "Write to a file"),
        # HTTP request variants
        (["http_get", "get_request", "fetch_url", "http_fetch", "web_get"], "web", "Make HTTP GET request"),
        # Database query variants
        (["sql_query", "query_database", "execute_sql", "run_query", "db_query"], "database", "Execute database query"),
        # Send message variants
        (["send_message", "message_send", "post_message", "dispatch_message", "transmit"], "communication", "Send a message"),
        # Create resource variants
        (["create_resource", "resource_create", "add_resource", "new_resource", "make_resource"], "general", "Create a resource"),
    ]

    for names, category, desc in equivalents:
        for i, name in enumerate(names):
            tools.append(
                ToolDefinition(
                    name=name,
                    description=f"{desc} (variant {i + 1})",
                    source="synthetic",
                    module_path=f"synthetic/semantic/{name}",
                    category=category,
                    parameters=[{"name": "input", "type": "string", "required": True, "description": "Input"}],
                    return_type="string",
                    tags=[category, "semantic_equivalent"],
                    synthetic_scenario="semantic_equivalent",
                )
            )

    return tools


def generate_case_variant_tools() -> list[ToolDefinition]:
    """
    Generate tools with same name but different casing.

    Tests case-insensitive collision detection.
    """
    tools = []

    # Base names with case variants
    case_variants = [
        ("ReadFile", "readFile", "read_file", "READFILE", "Readfile"),
        ("WriteData", "writeData", "write_data", "WRITEDATA", "Writedata"),
        ("GetUser", "getUser", "get_user", "GETUSER", "Getuser"),
        ("CreateTask", "createTask", "create_task", "CREATETASK", "Createtask"),
        ("SendEmail", "sendEmail", "send_email", "SENDEMAIL", "Sendemail"),
    ]

    categories = ["filesystem", "filesystem", "general", "general", "communication"]

    for variants, category in zip(case_variants, categories):
        for name in variants:
            tools.append(
                ToolDefinition(
                    name=name,
                    description=f"Tool with case variant naming: {name}",
                    source="synthetic",
                    module_path=f"synthetic/case/{name}",
                    category=category,
                    parameters=[{"name": "input", "type": "string", "required": True, "description": "Input"}],
                    return_type="string",
                    tags=[category, "case_variant"],
                    synthetic_scenario="case_variant",
                )
            )

    return tools


def generate_action_object_permutation_tools() -> list[ToolDefinition]:
    """
    Generate tools with action-object name permutations.

    Tests verb-noun vs noun-verb naming convention collisions.
    """
    tools = []

    # Action-object pairs with permutations
    permutations = [
        # (action_object, object_action, alternative)
        ("create_user", "user_create", "add_user", "new_user", "make_user"),
        ("delete_file", "file_delete", "remove_file", "unlink_file", "erase_file"),
        ("update_record", "record_update", "modify_record", "change_record", "edit_record"),
        ("fetch_data", "data_fetch", "get_data", "retrieve_data", "load_data"),
        ("validate_input", "input_validate", "check_input", "verify_input", "test_input"),
        ("parse_json", "json_parse", "decode_json", "read_json", "load_json"),
        ("format_output", "output_format", "render_output", "stringify_output", "serialize_output"),
    ]

    categories = ["general", "filesystem", "database", "web", "general", "general", "general"]

    for variants, category in zip(permutations, categories):
        for name in variants:
            tools.append(
                ToolDefinition(
                    name=name,
                    description=f"Action-object permutation: {name}",
                    source="synthetic",
                    module_path=f"synthetic/permutation/{name}",
                    category=category,
                    parameters=[{"name": "input", "type": "string", "required": True, "description": "Input"}],
                    return_type="string",
                    tags=[category, "action_object_permutation"],
                    synthetic_scenario="action_object_permutation",
                )
            )

    return tools


def generate_prefix_collision_tools() -> list[ToolDefinition]:
    """
    Generate tools where one name is a prefix of another.

    Tests hierarchical namespace handling of prefix relationships.
    """
    tools = []

    # Prefix chains
    prefix_chains = [
        (["read", "read_file", "read_file_text", "read_file_text_utf8"], "filesystem"),
        (["write", "write_file", "write_file_binary", "write_file_binary_sync"], "filesystem"),
        (["search", "search_web", "search_web_images", "search_web_images_hd"], "search"),
        (["get", "get_user", "get_user_profile", "get_user_profile_photo"], "general"),
        (["send", "send_message", "send_message_async", "send_message_async_batch"], "communication"),
        (["list", "list_files", "list_files_recursive", "list_files_recursive_filtered"], "filesystem"),
    ]

    for names, category in prefix_chains:
        for name in names:
            tools.append(
                ToolDefinition(
                    name=name,
                    description=f"Prefix chain tool: {name}",
                    source="synthetic",
                    module_path=f"synthetic/prefix/{name}",
                    category=category,
                    parameters=[{"name": "input", "type": "string", "required": True, "description": "Input"}],
                    return_type="string",
                    tags=[category, "prefix_collision"],
                    synthetic_scenario="prefix_collision",
                )
            )

    return tools


def generate_namespace_collision_tools() -> list[ToolDefinition]:
    """
    Generate tools that would collide in hierarchical namespaces.

    These have the same capability path but different sources.
    """
    tools = []

    # Tools that would map to same hierarchical path
    # (name, category, description) - multiple entries with same effective path
    namespace_collisions = [
        # All map to filesystem/read
        ("filesystem_read", "filesystem", "Read from filesystem"),
        ("fs_read", "filesystem", "FS read operation"),
        ("file_reader", "filesystem", "File reader utility"),
        # All map to database/query
        ("database_query", "database", "Query database"),
        ("db_query", "database", "DB query"),
        ("sql_execute", "database", "Execute SQL"),
        # All map to web/fetch
        ("web_fetch", "web", "Fetch from web"),
        ("http_request", "web", "HTTP request"),
        ("url_fetch", "web", "Fetch URL"),
    ]

    for name, category, desc in namespace_collisions:
        for source in SYNTHETIC_SOURCES[:3]:  # Use 3 sources
            tools.append(
                ToolDefinition(
                    name=f"{name}_{source}",
                    description=f"{desc} ({source})",
                    source="synthetic",
                    module_path=f"synthetic/namespace/{source}/{name}",
                    category=category,
                    parameters=[{"name": "input", "type": "string", "required": True, "description": "Input"}],
                    return_type="string",
                    tags=[category, "namespace_collision"],
                    synthetic_scenario="namespace_collision",
                )
            )

    return tools


def generate_all_synthetic_tools() -> list[ToolDefinition]:
    """Generate all synthetic tools for collision testing."""
    all_tools = []

    print("Generating exact collision tools...")
    exact = generate_exact_collision_tools()
    print(f"  Generated {len(exact)} tools")
    all_tools.extend(exact)

    print("Generating semantic equivalent tools...")
    semantic = generate_semantic_equivalent_tools()
    print(f"  Generated {len(semantic)} tools")
    all_tools.extend(semantic)

    print("Generating case variant tools...")
    case = generate_case_variant_tools()
    print(f"  Generated {len(case)} tools")
    all_tools.extend(case)

    print("Generating action-object permutation tools...")
    permutation = generate_action_object_permutation_tools()
    print(f"  Generated {len(permutation)} tools")
    all_tools.extend(permutation)

    print("Generating prefix collision tools...")
    prefix = generate_prefix_collision_tools()
    print(f"  Generated {len(prefix)} tools")
    all_tools.extend(prefix)

    print("Generating namespace collision tools...")
    namespace = generate_namespace_collision_tools()
    print(f"  Generated {len(namespace)} tools")
    all_tools.extend(namespace)

    return all_tools


def main() -> None:
    """Main entry point."""
    print("=" * 60)
    print("Synthetic Tool Generation for Collision Testing")
    print("=" * 60)
    print()

    tools = generate_all_synthetic_tools()

    print()
    print(f"Generated {len(tools)} total synthetic tools")
    print()

    # Convert to dict for JSON serialization
    tools_data = []
    for tool in tools:
        d = asdict(tool)
        # Move synthetic_scenario to a separate field in output
        tools_data.append(d)

    output = {
        "metadata": {
            "source": "synthetic",
            "extraction_date": datetime.now(timezone.utc).isoformat(),
            "tool_count": len(tools),
            "extractor_version": "1.0.0",
            "notes": "Synthetically generated tools for collision testing",
            "scenarios": [
                "exact_collision",
                "semantic_equivalent",
                "case_variant",
                "action_object_permutation",
                "prefix_collision",
                "namespace_collision",
            ],
        },
        "tools": tools_data,
    }

    script_dir = Path(__file__).parent
    output_dir = script_dir.parent / "data" / "raw"
    output_dir.mkdir(parents=True, exist_ok=True)
    output_path = output_dir / "synthetic_tools.json"

    with open(output_path, "w") as f:
        json.dump(output, f, indent=2)

    print(f"Output written to: {output_path}")

    # Scenario summary
    scenarios: dict[str, int] = {}
    for tool in tools:
        scenario = tool.synthetic_scenario
        scenarios[scenario] = scenarios.get(scenario, 0) + 1

    print()
    print("Tools by scenario:")
    for scenario, count in sorted(scenarios.items(), key=lambda x: -x[1]):
        print(f"  {scenario}: {count}")


if __name__ == "__main__":
    main()
