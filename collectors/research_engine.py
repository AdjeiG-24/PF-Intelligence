"""
Research Engine for ProFeed Intelligence System.

Orchestrates active research across multiple sources:
- Hacker News (Algolia API)
- Twitter (API v2)

Manages research questions, runs searches, and aggregates results.
Research questions are persisted to JSON file so they survive restarts.
"""

import hashlib
import json
import os
import shutil
import tempfile
import time
from pathlib import Path
from typing import List, Dict, Optional, Set
from datetime import datetime
from search_sources.hackernews_search import HackerNewsSearch
from search_sources.twitter_search import TwitterSearch

# File paths for persisting data
DATA_DIR = Path(__file__).parent.parent / "data"
QUESTIONS_FILE = DATA_DIR / "research_questions.json"
SEEN_RESULTS_FILE = DATA_DIR / "seen_results.json"


class ResearchEngine:
    """Orchestrates active research across multiple sources."""

    def __init__(self, twitter_token: str = None):
        """
        Initialize research engine with search sources.

        Args:
            twitter_token: Twitter bearer token (optional)
        """
        # Initialize search sources
        self.hn_search = HackerNewsSearch()
        self.twitter_search = TwitterSearch(twitter_token) if twitter_token else None

        # Load persisted research questions from JSON file
        self.active_questions: List[Dict] = []
        self._load_questions()

        # Track search history to avoid duplicates (persisted to disk)
        self.seen_results: Set[str] = set()
        self._load_seen_results()

        print("✅ Research engine initialized")
        if self.twitter_search:
            print("   - Twitter search: enabled")
        else:
            print("   - Twitter search: disabled (no token)")
        print("   - Hacker News search: enabled")

    def _load_questions(self):
        """Load research questions from JSON file on startup."""
        try:
            if QUESTIONS_FILE.exists():
                with open(QUESTIONS_FILE, 'r') as f:
                    self.active_questions = json.load(f)
                print(f"📚 Loaded {len(self.active_questions)} research question(s) from file")
            else:
                print("📚 No existing research questions file found (starting fresh)")
        except Exception as e:
            print(f"⚠️ Failed to load research questions: {e}")
            self.active_questions = []

    def _save_questions(self):
        """Save research questions to JSON file for persistence using atomic writes."""
        try:
            # Ensure data directory exists
            QUESTIONS_FILE.parent.mkdir(parents=True, exist_ok=True)

            # Use atomic write: write to temp file then move
            # This prevents corruption if process crashes during write
            temp_fd, temp_path = tempfile.mkstemp(
                dir=QUESTIONS_FILE.parent,
                prefix='research_questions_',
                suffix='.tmp'
            )
            try:
                with os.fdopen(temp_fd, 'w') as f:
                    json.dump(self.active_questions, f, indent=2)
                # Atomic move (on Unix) - replaces target atomically
                shutil.move(temp_path, QUESTIONS_FILE)
            except Exception:
                # Clean up temp file on error
                if os.path.exists(temp_path):
                    os.unlink(temp_path)
                raise

            print(f"💾 Saved {len(self.active_questions)} research question(s) to file")
        except Exception as e:
            print(f"⚠️ Failed to save research questions: {e}")

    def _load_seen_results(self):
        """Load seen result IDs from JSON file on startup."""
        try:
            if SEEN_RESULTS_FILE.exists():
                with open(SEEN_RESULTS_FILE, 'r') as f:
                    data = json.load(f)
                    self.seen_results = set(data.get('result_ids', []))
                print(f"📚 Loaded {len(self.seen_results)} seen result ID(s) from file")
            else:
                print("📚 No existing seen results file found (starting fresh)")
        except Exception as e:
            print(f"⚠️ Failed to load seen results: {e}")
            self.seen_results = set()

    def _save_seen_results(self):
        """Save seen result IDs to JSON file for persistence using atomic writes."""
        try:
            # Ensure data directory exists
            DATA_DIR.mkdir(parents=True, exist_ok=True)

            # Use atomic write: write to temp file then move
            temp_fd, temp_path = tempfile.mkstemp(
                dir=DATA_DIR,
                prefix='seen_results_',
                suffix='.tmp'
            )
            try:
                with os.fdopen(temp_fd, 'w') as f:
                    json.dump({'result_ids': list(self.seen_results)}, f, indent=2)
                shutil.move(temp_path, SEEN_RESULTS_FILE)
            except Exception:
                if os.path.exists(temp_path):
                    os.unlink(temp_path)
                raise

            print(f"💾 Saved {len(self.seen_results)} seen result ID(s) to file")
        except Exception as e:
            print(f"⚠️ Failed to save seen results: {e}")

    def add_question(self, question: str, keywords: List[str] = None) -> Dict:
        """
        Add a new research question.

        Args:
            question: The research question text
            keywords: Optional additional keywords for searching

        Returns:
            Dict with question details
        """
        # Generate ID based on highest existing ID to handle gaps from deletions
        existing_ids = [q.get('id', 0) for q in self.active_questions]
        question_id = max(existing_ids) + 1 if existing_ids else 1

        question_data = {
            "id": question_id,
            "question": question,
            "keywords": keywords or [],
            "status": "active",
            "created_at": datetime.now().isoformat(),
            "last_searched": None,
            "results_count": 0
        }

        self.active_questions.append(question_data)
        self._save_questions()  # Persist to file
        print(f"➕ Added research question #{question_id}: {question}")

        return question_data

    def list_questions(self, status: str = None) -> List[Dict]:
        """
        List research questions.

        Args:
            status: Filter by status ("active", "paused", "completed")

        Returns:
            List of question dicts
        """
        if status:
            return [q for q in self.active_questions if q["status"] == status]
        return self.active_questions

    def stop_question(self, question_id: int) -> bool:
        """
        Stop/pause a research question.

        Args:
            question_id: ID of question to stop

        Returns:
            True if stopped, False if not found
        """
        for question in self.active_questions:
            if question["id"] == question_id:
                question["status"] = "paused"
                self._save_questions()  # Persist to file
                print(f"⏸️ Paused research question #{question_id}")
                return True
        return False

    def resume_question(self, question_id: int) -> bool:
        """
        Resume a paused research question.

        Args:
            question_id: ID of question to resume

        Returns:
            True if resumed, False if not found
        """
        for question in self.active_questions:
            if question["id"] == question_id:
                question["status"] = "active"
                self._save_questions()  # Persist to file
                print(f"▶️ Resumed research question #{question_id}")
                return True
        return False

    def search_all_sources(self, query: str, max_per_source: int = 10) -> Dict:
        """
        Search all available sources for a query.

        Args:
            query: Search query
            max_per_source: Max results per source

        Returns:
            Dict with results from each source and combined list
        """
        results = {
            "query": query,
            "timestamp": datetime.now().isoformat(),
            "sources": {},
            "combined": []
        }

        # Search Hacker News
        print(f"🔍 Searching HN for: {query}")
        hn_results = self.hn_search.search(query, num_results=max_per_source)
        results["sources"]["hackernews"] = hn_results
        results["combined"].extend(hn_results)

        # Search Twitter if available
        if self.twitter_search:
            print(f"🔍 Searching Twitter for: {query}")
            twitter_results = self.twitter_search.search_recent(query, max_results=max_per_source)
            results["sources"]["twitter"] = twitter_results
            results["combined"].extend(twitter_results)
        else:
            results["sources"]["twitter"] = []
            print("⚠️ Twitter search skipped (no token)")

        # Sort combined results by relevance/engagement
        # HN by points, Twitter by likes
        results["combined"] = self._sort_by_engagement(results["combined"])

        print(f"✅ Total results: {len(results['combined'])}")
        return results

    def _sort_by_engagement(self, results: List[Dict]) -> List[Dict]:
        """
        Sort results by engagement metrics.

        Args:
            results: Combined results from all sources

        Returns:
            Sorted list (highest engagement first)
        """
        def get_score(item):
            source = item.get("source", "")
            if source == "hackernews":
                return item.get("points", 0)
            elif source == "twitter":
                metrics = item.get("metrics", {})
                return metrics.get("like_count", 0) + metrics.get("retweet_count", 0) * 2
            return 0

        return sorted(results, key=get_score, reverse=True)

    def run_research_cycle(self, max_per_source: int = 5) -> Dict:
        """
        Run one research cycle for all active questions.

        Args:
            max_per_source: Max results per source per question

        Returns:
            Dict with all new results found
        """
        cycle_results = {
            "timestamp": datetime.now().isoformat(),
            "questions_searched": 0,
            "new_results": []
        }

        active = [q for q in self.active_questions if q["status"] == "active"]

        if not active:
            print("📭 No active research questions")
            return cycle_results

        print(f"\n🔄 Running research cycle for {len(active)} question(s)")

        for question in active:
            print(f"\n📋 Question #{question['id']}: {question['question']}")

            # Build search query from question and keywords
            search_query = question["question"]
            if question.get("keywords"):
                search_query += " " + " ".join(question["keywords"])

            # Search all sources
            results = self.search_all_sources(search_query, max_per_source)

            # Filter out previously seen results
            new_results = []
            for result in results["combined"]:
                result_id = self._get_result_id(result)
                if result_id not in self.seen_results:
                    self.seen_results.add(result_id)
                    result["question_id"] = question["id"]
                    result["question"] = question["question"]
                    new_results.append(result)

            # Update question stats
            question["last_searched"] = datetime.now().isoformat()
            question["results_count"] += len(new_results)

            cycle_results["questions_searched"] += 1
            cycle_results["new_results"].extend(new_results)

            print(f"   Found {len(new_results)} new result(s)")

            # Small delay between questions to be nice to APIs
            if active.index(question) < len(active) - 1:
                time.sleep(1)

        # Save updated stats and seen results after cycle completes
        self._save_questions()
        self._save_seen_results()

        print(f"\n✅ Cycle complete: {len(cycle_results['new_results'])} new results")
        return cycle_results

    def _get_result_id(self, result: Dict) -> str:
        """
        Generate unique ID for a result to track duplicates.

        Uses hashlib.sha256 instead of Python's built-in hash() because:
        - hash() is randomized per process (different on each restart)
        - sha256 is deterministic and consistent across restarts

        Args:
            result: Result dict from any source

        Returns:
            Unique identifier string
        """
        source = result.get("source", "unknown")

        if source == "hackernews":
            return f"hn_{result.get('object_id', '')}"
        elif source == "twitter":
            return f"tw_{result.get('id', '')}"
        else:
            # Fallback to URL or title hash using deterministic SHA256
            content = result.get('url', result.get('title', ''))
            content_hash = hashlib.sha256(content.encode('utf-8')).hexdigest()[:16]
            return f"other_{content_hash}"

    def format_results_for_slack(self, results: List[Dict], max_items: int = 5) -> str:
        """
        Format results for Slack message.

        Args:
            results: List of result dicts
            max_items: Maximum items to include

        Returns:
            Formatted string for Slack
        """
        if not results:
            return "No results found."

        lines = []
        for i, result in enumerate(results[:max_items], 1):
            source = result.get("source", "unknown")
            source_emoji = "📰" if source == "hackernews" else "🐦"

            if source == "hackernews":
                title = result.get("title", "No title")[:60]
                points = result.get("points", 0)
                url = result.get("hn_url", "")
                lines.append(f"{i}. {source_emoji} *{title}*")
                lines.append(f"   {points} points | <{url}|View on HN>")

            elif source == "twitter":
                text = result.get("text", "")[:60].replace("\n", " ")
                username = result.get("author_username", "unknown")
                likes = result.get("metrics", {}).get("like_count", 0)
                url = result.get("url", "")
                lines.append(f"{i}. {source_emoji} @{username}: {text}...")
                lines.append(f"   {likes} likes | <{url}|View tweet>")

            lines.append("")  # Empty line between items

        if len(results) > max_items:
            lines.append(f"_...and {len(results) - max_items} more results_")

        return "\n".join(lines)


if __name__ == "__main__":
    # Test the research engine
    import os
    import sys
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    from config import load_config

    config = load_config()
    twitter_token = config.get("TWITTER_BEARER_TOKEN")

    engine = ResearchEngine(twitter_token=twitter_token)

    print("\n" + "="*60)
    print("RESEARCH ENGINE TEST")
    print("="*60)

    # Add a test question
    print("\n1. Adding research question")
    q = engine.add_question(
        "LinkedIn content tools",
        keywords=["AI", "automation", "scheduling"]
    )
    print(f"   Added: {q}")

    # List questions
    print("\n2. Listing active questions")
    questions = engine.list_questions(status="active")
    for q in questions:
        print(f"   #{q['id']}: {q['question']} ({q['status']})")

    # Run a single search
    print("\n3. Running search for 'SaaS pricing strategy'")
    results = engine.search_all_sources("SaaS pricing strategy", max_per_source=3)
    print(f"   HN results: {len(results['sources']['hackernews'])}")
    print(f"   Twitter results: {len(results['sources']['twitter'])}")

    # Format for Slack
    print("\n4. Slack format preview:")
    slack_msg = engine.format_results_for_slack(results["combined"], max_items=3)
    print(slack_msg)

    print("\n" + "="*60)
    print("TEST COMPLETE")
    print("="*60)
