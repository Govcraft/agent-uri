#!/usr/bin/env python3
"""
Merge all extracted tool corpora into a unified corpus.

This script combines tools from all sources into a single JSON file,
deduplicating by name and preserving source attribution.
"""

import json
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path


def load_corpus(filepath: Path) -> dict:
    """Load a corpus JSON file."""
    with open(filepath) as f:
        return json.load(f)


def merge_corpora(raw_dir: Path) -> dict:
    """Merge all raw corpora into a unified corpus."""
    all_tools = []
    source_counts = defaultdict(int)
    sources_metadata = {}

    # Find all JSON files in raw directory
    corpus_files = sorted(raw_dir.glob("*.json"))

    print(f"Found {len(corpus_files)} corpus files")
    print()

    for filepath in corpus_files:
        print(f"Loading {filepath.name}...")

        try:
            corpus = load_corpus(filepath)
        except json.JSONDecodeError as e:
            print(f"  Error: Invalid JSON: {e}")
            continue

        metadata = corpus.get("metadata", {})
        tools = corpus.get("tools", [])

        source = metadata.get("source", filepath.stem)
        sources_metadata[source] = {
            "file": filepath.name,
            "extraction_date": metadata.get("extraction_date"),
            "tool_count": metadata.get("tool_count", len(tools)),
            "notes": metadata.get("notes", ""),
        }

        for tool in tools:
            # Ensure source is set correctly
            tool["source"] = source
            all_tools.append(tool)
            source_counts[source] += 1

        print(f"  Loaded {len(tools)} tools from {source}")

    print()
    print(f"Total tools before deduplication: {len(all_tools)}")

    # Deduplicate by (name, source) - keep all unique combinations
    # For unified corpus, we want to show collisions exist
    seen = set()
    unique_tools = []
    duplicate_count = 0

    for tool in all_tools:
        key = (tool["name"], tool["source"])
        if key not in seen:
            seen.add(key)
            unique_tools.append(tool)
        else:
            duplicate_count += 1

    print(f"Removed {duplicate_count} duplicates (same name+source)")
    print(f"Total unique tools: {len(unique_tools)}")

    # Compute collision statistics
    name_counts = defaultdict(int)
    for tool in unique_tools:
        name_counts[tool["name"]] += 1

    collisions = {name: count for name, count in name_counts.items() if count > 1}
    collision_rate = len(collisions) / len(name_counts) if name_counts else 0

    print()
    print(f"Name collisions: {len(collisions)} names appear in multiple sources")
    print(f"Collision rate: {collision_rate:.1%}")

    # Build unified corpus
    unified = {
        "metadata": {
            "corpus_type": "unified",
            "creation_date": datetime.now(timezone.utc).isoformat(),
            "total_tools": len(unique_tools),
            "unique_names": len(name_counts),
            "collision_count": len(collisions),
            "collision_rate": collision_rate,
            "sources": sources_metadata,
            "source_counts": dict(source_counts),
        },
        "tools": unique_tools,
        "collisions": {
            "names_with_collisions": list(collisions.keys()),
            "collision_details": {
                name: [t for t in unique_tools if t["name"] == name]
                for name in list(collisions.keys())[:20]  # First 20 for readability
            },
        },
    }

    return unified


def main() -> None:
    """Main entry point."""
    print("=" * 60)
    print("Corpus Merger")
    print("=" * 60)
    print()

    script_dir = Path(__file__).parent
    raw_dir = script_dir.parent / "data" / "raw"
    processed_dir = script_dir.parent / "data" / "processed"

    if not raw_dir.exists():
        print(f"Error: Raw data directory not found: {raw_dir}")
        return

    processed_dir.mkdir(parents=True, exist_ok=True)

    unified = merge_corpora(raw_dir)

    output_path = processed_dir / "unified_corpus.json"
    with open(output_path, "w") as f:
        json.dump(unified, f, indent=2)

    print()
    print(f"Output written to: {output_path}")

    # Print summary
    metadata = unified["metadata"]
    print()
    print("=" * 60)
    print("Unified Corpus Summary")
    print("=" * 60)
    print()
    print(f"Total tools: {metadata['total_tools']}")
    print(f"Unique names: {metadata['unique_names']}")
    print(f"Collision count: {metadata['collision_count']}")
    print(f"Collision rate: {metadata['collision_rate']:.1%}")
    print()
    print("Tools by source:")
    for source, count in sorted(metadata["source_counts"].items(), key=lambda x: -x[1]):
        print(f"  {source}: {count}")

    if unified["collisions"]["names_with_collisions"]:
        print()
        print("Sample collisions (first 10):")
        for name in unified["collisions"]["names_with_collisions"][:10]:
            sources = [t["source"] for t in unified["tools"] if t["name"] == name]
            print(f"  '{name}': {', '.join(sources)}")


if __name__ == "__main__":
    main()
