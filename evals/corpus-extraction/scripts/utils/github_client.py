"""
GitHub client using the gh CLI for fetching repository content.

Uses the already-authenticated gh CLI for API access.
"""

import hashlib
import json
import subprocess
import sys
from pathlib import Path
from typing import Any


class GitHubClient:
    """GitHub client using gh CLI with caching."""

    def __init__(self, cache_dir: Path | None = None):
        """Initialize the client.

        Args:
            cache_dir: Directory for caching responses.
                       Defaults to data/cache/ relative to scripts directory.
        """
        # Verify gh is available
        try:
            result = subprocess.run(
                ["gh", "auth", "status"],
                capture_output=True,
                text=True,
                check=False,
            )
            if result.returncode != 0:
                print("Warning: gh CLI not authenticated", file=sys.stderr)
        except FileNotFoundError:
            print("Error: gh CLI not found. Install from https://cli.github.com/", file=sys.stderr)
            sys.exit(1)

        # Set up cache directory
        if cache_dir is None:
            scripts_dir = Path(__file__).parent.parent
            cache_dir = scripts_dir.parent / "data" / "cache"
        self.cache_dir = cache_dir
        self.cache_dir.mkdir(parents=True, exist_ok=True)

    def _cache_key(self, url: str) -> str:
        """Generate a cache key for a URL."""
        return hashlib.sha256(url.encode()).hexdigest()[:16]

    def _get_cached(self, key: str) -> str | None:
        """Get cached response if available."""
        cache_file = self.cache_dir / f"{key}.cache"
        if cache_file.exists():
            return cache_file.read_text()
        return None

    def _set_cached(self, key: str, content: str) -> None:
        """Cache a response."""
        cache_file = self.cache_dir / f"{key}.cache"
        cache_file.write_text(content)

    def fetch_raw(
        self,
        owner: str,
        repo: str,
        path: str,
        branch: str = "main",
        use_cache: bool = True,
    ) -> str | None:
        """
        Fetch raw file content from a GitHub repository.

        Args:
            owner: Repository owner
            repo: Repository name
            path: File path within the repository
            branch: Branch name (default: main)
            use_cache: Whether to use caching (default: True)

        Returns:
            File content as string, or None if not found
        """
        cache_key = self._cache_key(f"{owner}/{repo}/{branch}/{path}")

        if use_cache:
            cached = self._get_cached(cache_key)
            if cached:
                return cached

        try:
            result = subprocess.run(
                [
                    "gh", "api",
                    f"/repos/{owner}/{repo}/contents/{path}",
                    "-q", ".content",
                    "--header", f"Accept: application/vnd.github.raw+json",
                ],
                capture_output=True,
                text=True,
                timeout=30,
            )

            if result.returncode == 0 and result.stdout:
                content = result.stdout
                if use_cache:
                    self._set_cached(cache_key, content)
                return content

            # Try alternate approach - direct raw fetch
            result = subprocess.run(
                [
                    "gh", "api",
                    f"https://raw.githubusercontent.com/{owner}/{repo}/{branch}/{path}",
                ],
                capture_output=True,
                text=True,
                timeout=30,
            )

            if result.returncode == 0 and result.stdout:
                content = result.stdout
                if use_cache:
                    self._set_cached(cache_key, content)
                return content

        except subprocess.TimeoutExpired:
            print(f"  Timeout fetching {owner}/{repo}/{path}", file=sys.stderr)
        except Exception as e:
            print(f"  Error fetching {owner}/{repo}/{path}: {e}", file=sys.stderr)

        return None

    def fetch_api(self, endpoint: str, use_cache: bool = True) -> dict[str, Any] | None:
        """
        Fetch JSON from GitHub API.

        Args:
            endpoint: API endpoint (e.g., /repos/owner/repo)
            use_cache: Whether to use caching (default: True)

        Returns:
            Parsed JSON response, or None if failed
        """
        cache_key = self._cache_key(endpoint)

        if use_cache:
            cached = self._get_cached(cache_key)
            if cached:
                return json.loads(cached)

        try:
            result = subprocess.run(
                ["gh", "api", endpoint],
                capture_output=True,
                text=True,
                timeout=30,
            )

            if result.returncode == 0 and result.stdout:
                if use_cache:
                    self._set_cached(cache_key, result.stdout)
                return json.loads(result.stdout)

        except subprocess.TimeoutExpired:
            print(f"  Timeout fetching {endpoint}", file=sys.stderr)
        except json.JSONDecodeError:
            print(f"  Invalid JSON from {endpoint}", file=sys.stderr)
        except Exception as e:
            print(f"  Error fetching {endpoint}: {e}", file=sys.stderr)

        return None

    def fetch_readme(
        self, owner: str, repo: str, branch: str = "main"
    ) -> str | None:
        """Fetch README.md from a repository."""
        for readme_path in ["README.md", "readme.md", "Readme.md"]:
            content = self.fetch_raw(owner, repo, readme_path, branch)
            if content:
                return content
        return None

    def get_repo_contents(
        self, owner: str, repo: str, path: str = "", branch: str = "main"
    ) -> list[dict[str, Any]] | None:
        """Get directory listing from a repository."""
        endpoint = f"/repos/{owner}/{repo}/contents/{path}"
        if branch != "main":
            endpoint += f"?ref={branch}"

        result = self.fetch_api(endpoint)
        if isinstance(result, list):
            return result
        return None

    def clear_cache(self) -> int:
        """Clear all cached responses. Returns number of files deleted."""
        count = 0
        for cache_file in self.cache_dir.glob("*.cache"):
            cache_file.unlink()
            count += 1
        return count
