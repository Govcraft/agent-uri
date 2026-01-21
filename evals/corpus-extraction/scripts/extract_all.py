#!/usr/bin/env python3
"""
Run all corpus extraction scripts in sequence.

This script orchestrates the extraction from all sources:
1. LangChain (existing)
2. smolagents (existing)
3. MCP Official (existing)
4. MCP Community (new)
5. CrewAI (new)
6. Semantic Kernel (new)
7. AutoGen (new)
8. Synthetic (new)
"""

import subprocess
import sys
from pathlib import Path


def run_extractor(script_name: str, args: list[str] | None = None) -> bool:
    """Run an extraction script and return success status."""
    script_path = Path(__file__).parent / script_name

    if not script_path.exists():
        print(f"  Error: Script not found: {script_path}")
        return False

    cmd = [sys.executable, str(script_path)]
    if args:
        cmd.extend(args)

    try:
        result = subprocess.run(cmd, check=False)
        return result.returncode == 0
    except Exception as e:
        print(f"  Error running {script_name}: {e}")
        return False


def main() -> None:
    """Run all extractors."""
    print("=" * 60)
    print("Unified Corpus Extraction")
    print("=" * 60)
    print()

    extractors = [
        ("extract_langchain.py", "LangChain", None),
        ("extract_smolagents.py", "smolagents", None),
        ("extract_mcp.py", "MCP Official", None),
        ("extract_mcp_community.py", "MCP Community", ["50"]),  # Limit to 50 repos by default
        ("extract_crewai.py", "CrewAI", None),
        ("extract_semantic_kernel.py", "Semantic Kernel", None),
        ("extract_autogen.py", "AutoGen", None),
        ("generate_synthetic_tools.py", "Synthetic", None),
    ]

    results = []

    for script, name, args in extractors:
        print(f"\n{'=' * 60}")
        print(f"Extracting: {name}")
        print("=" * 60)
        print()

        success = run_extractor(script, args)
        results.append((name, success))

        if success:
            print(f"\n{name}: SUCCESS")
        else:
            print(f"\n{name}: FAILED (continuing...)")

    # Summary
    print()
    print("=" * 60)
    print("Extraction Summary")
    print("=" * 60)
    print()

    success_count = sum(1 for _, success in results if success)
    for name, success in results:
        status = "✓" if success else "✗"
        print(f"  {status} {name}")

    print()
    print(f"Completed: {success_count}/{len(results)} extractors succeeded")

    # List output files
    output_dir = Path(__file__).parent.parent / "data" / "raw"
    if output_dir.exists():
        print()
        print("Output files:")
        for f in sorted(output_dir.glob("*.json")):
            size = f.stat().st_size
            print(f"  {f.name} ({size:,} bytes)")

    print()
    print("Next step: Run merge_corpus.py to create unified corpus")


if __name__ == "__main__":
    main()
