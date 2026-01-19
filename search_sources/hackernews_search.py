"""
Hacker News search module for ProFeed Intelligence System.

Uses the Algolia HN Search API (no authentication required).
Endpoint: https://hn.algolia.com/api/v1/search

Rate limits: Very generous (no stated limit)
"""

import requests
from typing import List, Dict, Optional
from datetime import datetime


class HackerNewsSearch:
    """Search Hacker News via Algolia API (no auth required)."""

    BASE_URL = "https://hn.algolia.com/api/v1"

    def __init__(self):
        """Initialize HN search client."""
        print("✅ Hacker News search initialized (Algolia API)")

    def search(self, query: str, num_results: int = 10, sort_by: str = "relevance") -> List[Dict]:
        """
        Search HN for stories matching query.

        Args:
            query: Search query string
            num_results: Maximum number of results (default 10)
            sort_by: "relevance" (default) or "date"

        Returns:
            List of dicts with: title, url, points, author, created_at, hn_url, num_comments
        """
        endpoint = f"{self.BASE_URL}/search" if sort_by == "relevance" else f"{self.BASE_URL}/search_by_date"

        params = {
            "query": query,
            "tags": "story",  # Only stories, not comments
            "hitsPerPage": num_results
        }

        try:
            response = requests.get(endpoint, params=params, timeout=10)
            response.raise_for_status()
            data = response.json()

            results = []
            for hit in data.get("hits", []):
                results.append(self._format_result(hit))

            print(f"🔍 HN search '{query}': Found {len(results)} results")
            return results

        except Exception as e:
            print(f"❌ HN search error: {e}")
            return []

    def search_show_hn(self, query: str = "", num_results: int = 10) -> List[Dict]:
        """
        Search only Show HN posts.

        Args:
            query: Optional search query (empty returns all Show HN)
            num_results: Maximum results

        Returns:
            List of Show HN posts
        """
        endpoint = f"{self.BASE_URL}/search"

        params = {
            "tags": "show_hn",
            "hitsPerPage": num_results
        }
        if query:
            params["query"] = query

        try:
            response = requests.get(endpoint, params=params, timeout=10)
            response.raise_for_status()
            data = response.json()

            results = []
            for hit in data.get("hits", []):
                results.append(self._format_result(hit))

            print(f"🔍 Show HN '{query}': Found {len(results)} results")
            return results

        except Exception as e:
            print(f"❌ Show HN search error: {e}")
            return []

    def search_ask_hn(self, query: str = "", num_results: int = 10) -> List[Dict]:
        """
        Search only Ask HN posts.

        Args:
            query: Optional search query
            num_results: Maximum results

        Returns:
            List of Ask HN posts
        """
        endpoint = f"{self.BASE_URL}/search"

        params = {
            "tags": "ask_hn",
            "hitsPerPage": num_results
        }
        if query:
            params["query"] = query

        try:
            response = requests.get(endpoint, params=params, timeout=10)
            response.raise_for_status()
            data = response.json()

            results = []
            for hit in data.get("hits", []):
                results.append(self._format_result(hit))

            print(f"🔍 Ask HN '{query}': Found {len(results)} results")
            return results

        except Exception as e:
            print(f"❌ Ask HN search error: {e}")
            return []

    def get_front_page(self, num_results: int = 30) -> List[Dict]:
        """
        Get current HN front page stories.

        Args:
            num_results: Number of stories to fetch

        Returns:
            List of front page stories sorted by points
        """
        endpoint = f"{self.BASE_URL}/search"

        params = {
            "tags": "front_page",
            "hitsPerPage": num_results
        }

        try:
            response = requests.get(endpoint, params=params, timeout=10)
            response.raise_for_status()
            data = response.json()

            results = []
            for hit in data.get("hits", []):
                results.append(self._format_result(hit))

            print(f"📰 HN front page: Retrieved {len(results)} stories")
            return results

        except Exception as e:
            print(f"❌ Front page fetch error: {e}")
            return []

    def _format_result(self, hit: Dict) -> Dict:
        """
        Format Algolia hit into standardized result dict.

        Args:
            hit: Raw Algolia hit object

        Returns:
            Standardized result dict
        """
        object_id = hit.get("objectID", "")

        return {
            "title": hit.get("title", ""),
            "url": hit.get("url", ""),
            "points": hit.get("points", 0),
            "author": hit.get("author", ""),
            "created_at": hit.get("created_at", ""),
            "hn_url": f"https://news.ycombinator.com/item?id={object_id}",
            "num_comments": hit.get("num_comments", 0),
            "object_id": object_id,
            "source": "hackernews"
        }


if __name__ == "__main__":
    # Test the HN search
    hn = HackerNewsSearch()

    print("\n" + "="*60)
    print("HACKER NEWS SEARCH TEST")
    print("="*60)

    # Test general search
    print("\n1. General search: 'LinkedIn'")
    results = hn.search("LinkedIn", num_results=5)
    for r in results:
        print(f"   - {r['title'][:60]}... ({r['points']} pts)")

    # Test Show HN
    print("\n2. Show HN: 'SaaS'")
    results = hn.search_show_hn("SaaS", num_results=5)
    for r in results:
        print(f"   - {r['title'][:60]}... ({r['points']} pts)")

    # Test Ask HN
    print("\n3. Ask HN: 'pricing'")
    results = hn.search_ask_hn("pricing", num_results=5)
    for r in results:
        print(f"   - {r['title'][:60]}... ({r['points']} pts)")

    # Test front page
    print("\n4. Front page (top 5)")
    results = hn.get_front_page(num_results=5)
    for r in results:
        print(f"   - {r['title'][:60]}... ({r['points']} pts)")

    print("\n" + "="*60)
    print("TEST COMPLETE")
    print("="*60)
