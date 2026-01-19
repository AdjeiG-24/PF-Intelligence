"""
Twitter search module for ProFeed Intelligence System.

Uses Twitter API v2 with existing bearer token.
Endpoint: GET /2/tweets/search/recent

Rate limits: 450 requests/15min (App-only auth)
Limitation: Only searches last 7 days of tweets
"""

import requests
from typing import List, Dict, Optional
from datetime import datetime, timedelta


class TwitterSearch:
    """Search Twitter via API v2 (uses existing bearer token)."""

    BASE_URL = "https://api.twitter.com/2"

    def __init__(self, bearer_token: str):
        """
        Initialize Twitter search client.

        Args:
            bearer_token: Twitter API v2 bearer token
        """
        self.bearer_token = bearer_token
        self.headers = {
            "Authorization": f"Bearer {bearer_token}",
            "Content-Type": "application/json"
        }
        print("✅ Twitter search initialized (API v2)")

    def search_recent(self, query: str, max_results: int = 10) -> List[Dict]:
        """
        Search recent tweets (last 7 days).

        Args:
            query: Search query (supports Twitter search operators)
            max_results: Maximum results (10-100, default 10)

        Returns:
            List of dicts with: id, text, author_id, author_username, created_at, url, metrics
        """
        endpoint = f"{self.BASE_URL}/tweets/search/recent"

        # Ensure max_results is within bounds
        max_results = max(10, min(100, max_results))

        # Add filters to reduce noise
        # -is:retweet removes retweets
        # lang:en for English only
        enhanced_query = f"{query} -is:retweet lang:en"

        params = {
            "query": enhanced_query,
            "max_results": max_results,
            "tweet.fields": "created_at,public_metrics,author_id",
            "expansions": "author_id",
            "user.fields": "username,name,verified"
        }

        try:
            response = requests.get(
                endpoint,
                headers=self.headers,
                params=params,
                timeout=15
            )

            if response.status_code == 401:
                print("❌ Twitter auth error: Invalid bearer token")
                return []

            if response.status_code == 429:
                print("⚠️ Twitter rate limited - please wait before retrying")
                return []

            response.raise_for_status()
            data = response.json()

            # Build user lookup for author info
            users = {}
            for user in data.get("includes", {}).get("users", []):
                users[user["id"]] = {
                    "username": user.get("username", ""),
                    "name": user.get("name", ""),
                    "verified": user.get("verified", False)
                }

            results = []
            for tweet in data.get("data", []):
                results.append(self._format_result(tweet, users))

            print(f"🔍 Twitter search '{query}': Found {len(results)} results")
            return results

        except requests.exceptions.Timeout:
            print("❌ Twitter search timeout")
            return []
        except Exception as e:
            print(f"❌ Twitter search error: {e}")
            return []

    def search_with_filters(
        self,
        query: str,
        min_likes: int = 0,
        min_retweets: int = 0,
        verified_only: bool = False,
        max_results: int = 10
    ) -> List[Dict]:
        """
        Search with engagement filters.

        Args:
            query: Search query
            min_likes: Minimum likes filter (applied post-fetch)
            min_retweets: Minimum retweets filter (applied post-fetch)
            verified_only: Only verified accounts
            max_results: Maximum results

        Returns:
            Filtered list of tweets
        """
        # Fetch more to account for filtering
        fetch_count = min(100, max_results * 3)

        # Add verified filter to query if needed
        enhanced_query = query
        if verified_only:
            enhanced_query = f"{query} is:verified"

        results = self.search_recent(enhanced_query, max_results=fetch_count)

        # Apply engagement filters
        filtered = []
        for tweet in results:
            metrics = tweet.get("metrics", {})
            likes = metrics.get("like_count", 0)
            retweets = metrics.get("retweet_count", 0)

            if likes >= min_likes and retweets >= min_retweets:
                filtered.append(tweet)

            if len(filtered) >= max_results:
                break

        print(f"🔍 Filtered to {len(filtered)} tweets (min_likes={min_likes}, min_rt={min_retweets})")
        return filtered

    def _format_result(self, tweet: Dict, users: Dict) -> Dict:
        """
        Format Twitter API response into standardized result dict.

        Args:
            tweet: Raw tweet object from API
            users: User lookup dict from expansions

        Returns:
            Standardized result dict
        """
        tweet_id = tweet.get("id", "")
        author_id = tweet.get("author_id", "")
        author_info = users.get(author_id, {})
        metrics = tweet.get("public_metrics", {})

        return {
            "id": tweet_id,
            "text": tweet.get("text", ""),
            "author_id": author_id,
            "author_username": author_info.get("username", ""),
            "author_name": author_info.get("name", ""),
            "author_verified": author_info.get("verified", False),
            "created_at": tweet.get("created_at", ""),
            "url": f"https://twitter.com/{author_info.get('username', 'i')}/status/{tweet_id}",
            "metrics": {
                "like_count": metrics.get("like_count", 0),
                "retweet_count": metrics.get("retweet_count", 0),
                "reply_count": metrics.get("reply_count", 0),
                "quote_count": metrics.get("quote_count", 0)
            },
            "source": "twitter"
        }


if __name__ == "__main__":
    # Test the Twitter search
    import os
    import sys
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    from config import load_config

    config = load_config()
    bearer_token = config.get("TWITTER_BEARER_TOKEN")

    if not bearer_token:
        print("❌ TWITTER_BEARER_TOKEN not found in config")
        exit(1)

    twitter = TwitterSearch(bearer_token=bearer_token)

    print("\n" + "="*60)
    print("TWITTER SEARCH TEST")
    print("="*60)

    # Test basic search
    print("\n1. Basic search: 'LinkedIn content strategy'")
    results = twitter.search_recent("LinkedIn content strategy", max_results=5)
    for r in results:
        text_preview = r['text'][:60].replace('\n', ' ')
        print(f"   - @{r['author_username']}: {text_preview}...")
        print(f"     Likes: {r['metrics']['like_count']}, RT: {r['metrics']['retweet_count']}")

    # Test filtered search
    print("\n2. Filtered search: 'SaaS pricing' (min 5 likes)")
    results = twitter.search_with_filters("SaaS pricing", min_likes=5, max_results=5)
    for r in results:
        text_preview = r['text'][:60].replace('\n', ' ')
        print(f"   - @{r['author_username']}: {text_preview}...")
        print(f"     Likes: {r['metrics']['like_count']}, RT: {r['metrics']['retweet_count']}")

    print("\n" + "="*60)
    print("TEST COMPLETE")
    print("="*60)
