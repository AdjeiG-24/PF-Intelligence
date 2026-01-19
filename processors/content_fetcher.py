"""
Content fetcher for Twitter/X URLs.

V1: Text-only tweet fetching
V2: Will add video transcription support
"""

import os
import re
import requests
import time
import json
import datetime
from typing import Dict, Optional
from bs4 import BeautifulSoup
from playwright.sync_api import sync_playwright, TimeoutError as PlaywrightTimeout


class ContentFetcher:
    """Fetch content from Twitter/X URLs."""

    # Rate limit tracking for Twitter API
    TWITTER_RATE_LIMIT = 15  # requests per 15 min window (free tier)
    TWITTER_WINDOW_SECONDS = 900  # 15 minutes

    def __init__(self, twitter_bearer_token: Optional[str] = None):
        """
        Initialize content fetcher.

        Args:
            twitter_bearer_token: Optional Twitter API bearer token for better fetching
        """
        self.twitter_bearer_token = twitter_bearer_token
        self.session = requests.Session()

        # Rate limit queue for retrying rate-limited requests
        self.rate_limit_queue = []  # List of {url, retry_at, attempts}
        self.twitter_request_timestamps = []  # Track request times for rate limiting

    def _check_twitter_rate_limit(self) -> bool:
        """
        Check if we're within Twitter rate limits.

        Returns:
            True if we can make a request, False if rate limited
        """
        now = time.time()
        # Remove timestamps older than the window
        self.twitter_request_timestamps = [
            ts for ts in self.twitter_request_timestamps
            if now - ts < self.TWITTER_WINDOW_SECONDS
        ]
        return len(self.twitter_request_timestamps) < self.TWITTER_RATE_LIMIT

    def _record_twitter_request(self):
        """Record a Twitter API request timestamp and clean old timestamps."""
        now = time.time()
        # Clean timestamps older than the window to prevent memory leak
        self.twitter_request_timestamps = [
            ts for ts in self.twitter_request_timestamps
            if now - ts < self.TWITTER_WINDOW_SECONDS
        ]
        self.twitter_request_timestamps.append(now)

    def queue_for_retry(self, url: str, retry_after: int = 60):
        """
        Add URL to retry queue for rate-limited requests.

        Args:
            url: URL to retry later
            retry_after: Seconds to wait before retry
        """
        # Check if URL already in queue
        for item in self.rate_limit_queue:
            if item['url'] == url:
                item['retry_at'] = time.time() + retry_after
                item['attempts'] += 1
                print(f"⏳ Updated retry queue: {url} (attempt {item['attempts']}, retry in {retry_after}s)")
                return

        self.rate_limit_queue.append({
            'url': url,
            'retry_at': time.time() + retry_after,
            'attempts': 1
        })
        print(f"⏳ Queued for retry in {retry_after}s: {url}")

    def process_retry_queue(self) -> Dict:
        """
        Get URLs ready for retry from the queue.

        For Twitter URLs that have exhausted retries, attempts Playwright fallback.

        IMPORTANT: Items stay in the queue until explicitly removed via remove_from_queue()
        after successful processing. This prevents the bug where URLs get re-added as new
        items with attempts=1 when they fail again.

        Returns:
            Dict with:
            - ready: List of URLs ready to be retried via API
            - fallback_results: List of {url, result} for URLs fetched via Playwright fallback
            - abandoned: List of URLs that failed completely (these ARE removed from queue)
        """
        now = time.time()
        ready = []
        fallback_results = []
        abandoned = []
        remaining = []

        for item in self.rate_limit_queue:
            if now >= item['retry_at']:
                if item['attempts'] < 5:  # Max 5 retry attempts
                    # Increment attempts BEFORE returning as ready
                    item['attempts'] += 1
                    # Update retry_at in case it fails again (60s backoff)
                    item['retry_at'] = now + 60
                    ready.append(item['url'])
                    # KEEP in queue until successful - will be removed via remove_from_queue()
                    remaining.append(item)
                    print(f"🔄 Retry attempt {item['attempts']}/5 for: {item['url']}")
                else:
                    # Exhausted retries - try Playwright fallback for Twitter URLs
                    url = item['url']
                    url_lower = url.lower()

                    if 'twitter.com' in url_lower or 'x.com' in url_lower:
                        print(f"⚠️ Twitter API exhausted for {url}, trying Playwright fallback...")
                        tweet_id = self._extract_tweet_id(url)
                        if tweet_id:
                            result = self._fetch_with_scraping(url, tweet_id)
                            if result.get('content'):
                                print(f"✅ Playwright fallback succeeded: {len(result['content'])} chars")
                                fallback_results.append({'url': url, 'result': result})
                                # Successfully fetched - don't add to remaining
                            else:
                                print(f"❌ Playwright fallback failed: {result.get('error', 'Unknown error')}")
                                abandoned.append(url)
                                # Failed completely - don't add to remaining
                        else:
                            print(f"❌ Could not extract tweet ID from {url}")
                            abandoned.append(url)
                            # Failed completely - don't add to remaining
                    else:
                        print(f"❌ Giving up on {url} after {item['attempts']} attempts")
                        abandoned.append(url)
                        # Failed completely - don't add to remaining
            else:
                # Not ready yet - keep waiting
                remaining.append(item)

        self.rate_limit_queue = remaining
        return {
            'ready': ready,
            'fallback_results': fallback_results,
            'abandoned': abandoned
        }

    def remove_from_queue(self, url: str) -> bool:
        """
        Remove a URL from the retry queue after successful processing.

        Call this after successfully processing a URL that was returned as 'ready'
        from process_retry_queue().

        Args:
            url: The URL to remove from the queue

        Returns:
            True if URL was found and removed, False otherwise
        """
        original_len = len(self.rate_limit_queue)
        self.rate_limit_queue = [item for item in self.rate_limit_queue if item['url'] != url]
        removed = len(self.rate_limit_queue) < original_len
        if removed:
            print(f"✅ Removed from retry queue: {url}")
        return removed

    def get_queue_status(self) -> Dict:
        """Get status of the retry queue."""
        return {
            'queued_count': len(self.rate_limit_queue),
            'twitter_requests_in_window': len(self.twitter_request_timestamps),
            'twitter_rate_limit': self.TWITTER_RATE_LIMIT,
            'items': [{'url': item['url'], 'attempts': item['attempts']} for item in self.rate_limit_queue]
        }

    def fetch_content(self, url: str) -> Dict:
        """
        Main entry point: fetch content from a URL.

        Supports multiple platforms:
        - Twitter/X (via Twitter API v2 or Playwright scraping)
        - TikTok (via TikWM API)
        - Instagram (via InflactAPI)
        - Generic URLs/articles (via Jina AI Reader)

        Args:
            url: The URL to fetch from any supported platform

        Returns:
            Dict with keys: url, content, type, author, date, error (if failed)
        """
        # Detect platform FIRST before any processing
        url_lower = url.lower()
        if 'twitter.com' in url_lower or 'x.com' in url_lower:
            platform = 'twitter'
        elif 'tiktok.com' in url_lower or 'vm.tiktok.com' in url_lower:
            platform = 'tiktok'
        elif 'instagram.com' in url_lower:
            platform = 'instagram'
        else:
            platform = 'generic'  # Articles, blogs, etc.

        print(f"🔍 Detected platform: {platform}")

        # Route to appropriate fetcher
        if platform == 'twitter':
            return self._fetch_twitter(url)
        elif platform == 'tiktok':
            return self._fetch_tiktok(url)
        elif platform == 'instagram':
            return self._fetch_instagram(url)
        else:
            return self._fetch_with_jina(url)

    def _fetch_twitter(self, url: str) -> Dict:
        """
        Fetch content from Twitter/X URL.

        Args:
            url: Twitter/X URL

        Returns:
            Dict with content and metadata
        """
        # Extract tweet ID
        tweet_id = self._extract_tweet_id(url)
        if not tweet_id:
            return {
                "url": url,
                "content": None,
                "error": "Could not extract tweet ID from Twitter URL"
            }

        # Try API first if token available, otherwise scrape
        if self.twitter_bearer_token:
            return self._fetch_with_api(url, tweet_id)
        else:
            print(f"⚠️  No Twitter API token - using fallback scraper (less reliable)")
            return self._fetch_with_scraping(url, tweet_id)

    def _extract_tweet_id(self, url: str) -> Optional[str]:
        """
        Extract tweet ID from Twitter/X URL.

        Supports formats:
        - https://twitter.com/username/status/1234567890
        - https://x.com/username/status/1234567890
        - https://twitter.com/i/web/status/1234567890

        Args:
            url: Twitter/X URL

        Returns:
            Tweet ID or None if not found
        """
        patterns = [
            r'/status/(\d+)',
            r'/web/status/(\d+)',
        ]

        for pattern in patterns:
            match = re.search(pattern, url)
            if match:
                return match.group(1)

        return None

    def _fetch_with_api(self, url: str, tweet_id: str) -> Dict:
        """
        Fetch tweet content using Twitter API v2.

        Args:
            url: Original URL
            tweet_id: Extracted tweet ID

        Returns:
            Dict with content and metadata
        """
        api_url = f"https://api.twitter.com/2/tweets/{tweet_id}"
        params = {
            "expansions": "author_id,referenced_tweets.id",
            "tweet.fields": "created_at,text,conversation_id,public_metrics",
            "user.fields": "username,name"
        }
        headers = {
            "Authorization": f"Bearer {self.twitter_bearer_token}"
        }

        print(f"🐦 Twitter API: Starting fetch for tweet {tweet_id}")
        print(f"  📡 API URL: {api_url}")

        for attempt in range(3):
            print(f"  🔄 Attempt {attempt + 1}/3")
            try:
                print(f"    ⏳ Sending request with 10s timeout...")
                start_time = datetime.datetime.now()

                response = self.session.get(api_url, params=params, headers=headers, timeout=10)

                # Record API request REGARDLESS of response status
                # Failed requests (429, 401, etc.) still count toward Twitter's rate limit
                self._record_twitter_request()

                elapsed = (datetime.datetime.now() - start_time).total_seconds()
                print(f"    ✅ Response received in {elapsed:.2f}s")
                print(f"    📊 HTTP Status: {response.status_code}")

                if response.status_code == 200:
                    print(f"    ✅ Success - parsing JSON...")
                    data = response.json()
                    print(f"    📦 Response keys: {list(data.keys())}")
                    tweet = data.get('data', {})
                    includes = data.get('includes', {})
                    users = {u['id']: u for u in includes.get('users', [])}

                    author_id = tweet.get('author_id')
                    author = users.get(author_id, {}).get('username', 'unknown') if author_id else 'unknown'

                    content = tweet.get('text', '')
                    date = tweet.get('created_at', '')

                    print(f"    ✅ Tweet extracted: {len(content)} chars, author: @{author}")

                    # Check if this is part of a thread
                    conversation_id = tweet.get('conversation_id')
                    is_thread_candidate = conversation_id and conversation_id != tweet_id
                    got_full_thread = False

                    # If it's a thread, try to fetch the full conversation
                    if is_thread_candidate:
                        print(f"    🧵 Thread detected! conversation_id: {conversation_id}")
                        thread_content = self._fetch_thread_context(conversation_id, author)
                        if thread_content:
                            content = thread_content
                            got_full_thread = True
                            print(f"    ✅ Full thread fetched: {len(content)} chars")
                        else:
                            print(f"    ⚠️ Thread fetch failed - using single tweet content")

                    return {
                        "url": url,
                        "content": content,
                        "type": "thread" if got_full_thread else "tweet",
                        "author": author,
                        "date": date,
                        "raw_data": tweet  # For future reference
                    }
                elif response.status_code == 429:
                    # Rate limited - queue for retry instead of blocking
                    retry_after = int(response.headers.get('Retry-After', 60))
                    print(f"    ⚠️  Rate limited (429) - queuing for retry in {retry_after}s")
                    self.queue_for_retry(url, retry_after)
                    return {
                        "url": url,
                        "content": None,
                        "error": f"Rate limited - queued for retry in {retry_after}s",
                        "queued": True
                    }
                elif response.status_code == 401:
                    # Unauthorized - likely invalid/expired token, fall back to scraping
                    response_preview = response.text[:200] if response.text else "(empty)"
                    print(f"    ❌ 401 Unauthorized: {response_preview}")
                    print(f"    🔄 Falling back to Playwright scraping...")
                    return self._fetch_with_scraping(url, tweet_id)
                else:
                    # Non-200, non-429, non-401 response
                    response_preview = response.text[:200] if response.text else "(empty)"
                    print(f"    ❌ Error response: {response.status_code}")
                    print(f"    📄 Body preview: {response_preview}")
                    return {
                        "url": url,
                        "content": None,
                        "error": f"Twitter API error: {response.status_code} - {response.text[:500]}"
                    }

            except requests.Timeout as e:
                print(f"    ⏱️  Timeout after 10s: {str(e)}")
                if attempt == 2:  # Last attempt
                    print(f"  ❌ GIVING UP after 3 timeouts")
                    return {
                        "url": url,
                        "content": None,
                        "error": f"Twitter API timeout after 3 attempts (10s each)"
                    }
                backoff = 2 ** attempt
                print(f"    ⏸️  Backing off for {backoff}s before retry {attempt + 2}...")
                time.sleep(backoff)
            except Exception as e:
                print(f"    ❌ Unexpected error: {type(e).__name__}: {str(e)}")
                if attempt == 2:  # Last attempt
                    print(f"  ❌ GIVING UP after 3 errors")
                    return {
                        "url": url,
                        "content": None,
                        "error": f"Failed to fetch tweet: {str(e)}"
                    }
                backoff = 2 ** attempt
                print(f"    ⏸️  Backing off for {backoff}s before retry {attempt + 2}...")
                time.sleep(backoff)

        # If we reach here, all 3 attempts failed
        print(f"  ❌ GIVING UP - All 3 attempts exhausted")
        return {
            "url": url,
            "content": None,
            "error": "Failed to fetch tweet after 3 attempts"
        }

    def _fetch_thread_context(self, conversation_id: str, author: str) -> Optional[str]:
        """
        Fetch all tweets in a thread/conversation.

        Uses Twitter API v2 search endpoint to get all tweets in the conversation.

        Args:
            conversation_id: The conversation ID from the original tweet
            author: The author's username to filter to their tweets only

        Returns:
            Formatted thread content or None if fetch fails
        """
        # Check rate limit before making request
        if not self._check_twitter_rate_limit():
            print(f"    ⚠️  Rate limit reached, skipping thread fetch")
            return None

        api_url = "https://api.twitter.com/2/tweets/search/recent"
        params = {
            "query": f"conversation_id:{conversation_id} from:{author}",
            "tweet.fields": "created_at,text,author_id,in_reply_to_user_id",
            "max_results": 100,  # Get full thread
            "sort_order": "recency"  # Oldest first after we reverse
        }
        headers = {
            "Authorization": f"Bearer {self.twitter_bearer_token}"
        }

        try:
            print(f"    🧵 Fetching thread tweets for conversation {conversation_id}")
            response = self.session.get(api_url, params=params, headers=headers, timeout=15)
            self._record_twitter_request()

            if response.status_code == 200:
                data = response.json()
                tweets = data.get('data', [])

                if not tweets:
                    print(f"    ⚠️  No thread tweets found")
                    return None

                # Sort by created_at (oldest first for proper thread order)
                tweets.sort(key=lambda t: t.get('created_at', ''))

                # Format the thread
                return self._format_thread(tweets)

            elif response.status_code == 429:
                retry_after = int(response.headers.get('Retry-After', 60))
                print(f"    ⚠️  Rate limited during thread fetch, continuing with single tweet")
                return None

            else:
                print(f"    ❌ Thread fetch failed: {response.status_code}")
                return None

        except Exception as e:
            print(f"    ❌ Thread fetch error: {e}")
            return None

    def _format_thread(self, tweets: list) -> str:
        """
        Format thread tweets with markers.

        Args:
            tweets: List of tweet objects sorted chronologically

        Returns:
            Formatted string with tweet markers
        """
        total = len(tweets)
        formatted = []

        for i, tweet in enumerate(tweets, 1):
            text = tweet.get('text', '')
            formatted.append(f"[Tweet {i}/{total}]\n{text}")

        return "\n\n".join(formatted)

    def _extract_from_meta_tags(self, soup: BeautifulSoup) -> Optional[Dict[str, str]]:
        """
        Extract tweet content from meta tags (most reliable method).

        Args:
            soup: BeautifulSoup parsed HTML

        Returns:
            Dict with 'content' and 'author' keys, or None if extraction fails
        """
        content = None
        author = None

        # Try twitter:description first (often most complete)
        twitter_desc = soup.find('meta', {'property': 'twitter:description'})
        if twitter_desc and twitter_desc.get('content'):
            content = twitter_desc['content']

        # Fallback to og:description
        if not content:
            og_desc = soup.find('meta', {'property': 'og:description'})
            if og_desc and og_desc.get('content'):
                content = og_desc['content']

        # Extract author from twitter:title (format: "Name (@handle)")
        twitter_title = soup.find('meta', {'property': 'twitter:title'})
        if twitter_title and twitter_title.get('content'):
            title_text = twitter_title['content']
            # Extract handle from "Name (@handle)" format
            handle_match = re.search(r'@(\w+)', title_text)
            if handle_match:
                author = handle_match.group(1)

        if content:
            return {'content': content, 'author': author}
        return None

    def _extract_from_json_ld(self, soup: BeautifulSoup) -> Optional[Dict[str, str]]:
        """
        Extract tweet content from JSON-LD structured data.

        Args:
            soup: BeautifulSoup parsed HTML

        Returns:
            Dict with 'content' and 'author' keys, or None if extraction fails
        """
        json_ld_scripts = soup.find_all('script', {'type': 'application/ld+json'})
        for script in json_ld_scripts:
            try:
                if not script.string:
                    continue
                data = json.loads(script.string)
                if isinstance(data, dict):
                    if data.get('@type') in ['SocialMediaPosting', 'NewsArticle']:
                        content = data.get('headline') or data.get('articleBody')
                        author_data = data.get('author', {})
                        author = author_data.get('name') if isinstance(author_data, dict) else None
                        if content:
                            return {'content': content, 'author': author}
            except (json.JSONDecodeError, AttributeError):
                continue
        return None

    def _extract_from_html(self, soup: BeautifulSoup) -> Optional[Dict[str, str]]:
        """
        Extract tweet content from HTML structure (fragile, last resort).

        Args:
            soup: BeautifulSoup parsed HTML

        Returns:
            Dict with 'content' and 'author' keys, or None if extraction fails
        """
        # Look for tweet article elements
        tweet_articles = soup.find_all('article', {'data-testid': 'tweet'})
        if not tweet_articles:
            # Try broader search
            tweet_articles = soup.find_all('article')

        for article in tweet_articles:
            # Find text containers
            text_divs = article.find_all('div', {'dir': 'auto'})
            for div in text_divs:
                text = div.get_text(strip=True)
                if text and len(text) > 20:  # Likely tweet content, not metadata
                    return {'content': text, 'author': None}

        return None

    def _fetch_with_scraping(self, url: str, tweet_id: str) -> Dict:
        """
        Fallback: Fetch tweet content via web scraping with JavaScript rendering.

        Uses Playwright to render JavaScript and extract content via multiple methods:
        1. Meta tags (og:description, twitter:description)
        2. JSON-LD structured data
        3. HTML parsing (fragile, last resort)

        Note: Less reliable than API, may fail if X changes HTML structure.

        Args:
            url: Original URL
            tweet_id: Extracted tweet ID

        Returns:
            Dict with content and metadata (or error)
        """
        for attempt in range(3):
            try:
                # Use Playwright to render JavaScript
                with sync_playwright() as p:
                    # Try to launch browser with graceful fallback
                    try:
                        browser = p.chromium.launch(headless=True)
                    except Exception as launch_error:
                        error_msg = str(launch_error)
                        # Check if this is a missing Chromium installation error
                        if 'Executable' in error_msg or "doesn't exist" in error_msg:
                            print(f"  ❌ Chromium not installed: {error_msg}")
                            return {
                                "url": url,
                                "content": None,
                                "error": "Playwright Chromium not installed. Run: playwright install --with-deps chromium"
                            }
                        # Re-raise if it's a different error
                        raise

                    context = browser.new_context(
                        user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
                        locale="en-US"
                    )
                    page = context.new_page()

                    # Navigate and wait for content to load
                    try:
                        # Use domcontentloaded instead of networkidle (less strict)
                        page.goto(url, wait_until='domcontentloaded', timeout=30000)

                        # Wait for article element (tweet content) to appear
                        try:
                            page.wait_for_selector('article[data-testid="tweet"]', timeout=10000)
                        except PlaywrightTimeout:
                            # If specific selector times out, continue anyway - meta tags might be present
                            pass

                        # Additional wait for dynamic content
                        time.sleep(2)

                        # Get rendered HTML
                        html = page.content()
                        browser.close()

                    except PlaywrightTimeout:
                        browser.close()
                        if attempt < 2:
                            time.sleep(2 ** attempt)
                            continue
                        return {
                            "url": url,
                            "content": None,
                            "error": "Page load timeout after 3 attempts"
                        }

                # Parse HTML with BeautifulSoup
                soup = BeautifulSoup(html, 'html.parser')

                # Try extraction methods in order of reliability
                result = None
                result = self._extract_from_meta_tags(soup)
                if not result:
                    result = self._extract_from_json_ld(soup)
                if not result:
                    result = self._extract_from_html(soup)

                if result and result.get('content'):
                    return {
                        "url": url,
                        "content": result['content'],
                        "type": "tweet",  # Thread detection not implemented in V1
                        "author": result.get('author', 'unknown'),
                        "date": "",  # Date extraction is best-effort, may be empty
                        "raw_data": {"scraped": True, "method": "playwright_scraping"}
                    }
                else:
                    # If all extraction methods fail, try one more time with longer wait
                    if attempt < 2:
                        time.sleep(2 ** attempt)
                        continue
                    return {
                        "url": url,
                        "content": None,
                        "error": "Unable to extract tweet content from rendered HTML"
                    }

            except Exception as e:
                # Catch all errors (Playwright errors, parsing errors, etc.)
                if attempt < 2:
                    time.sleep(2 ** attempt)
                    continue
                return {
                    "url": url,
                    "content": None,
                    "error": f"Scraping error: {str(e)}"
                }

        return {
            "url": url,
            "content": None,
            "error": "Failed after 3 attempts"
        }

    def _fetch_tiktok(self, url: str) -> Dict:
        """
        Fetch content from TikTok URL using TikWM API.

        TikWM is a free API (no key required) for fetching TikTok metadata.
        Endpoint: https://www.tikwm.com/api/

        Args:
            url: TikTok URL (https://vm.tiktok.com/... or https://www.tiktok.com/@user/video/...)

        Returns:
            Dict with url, content (description + title), type, author, date
        """
        print(f"🎵 TikTok: Fetching via TikWM API")

        api_url = "https://www.tikwm.com/api/"

        for attempt in range(3):
            try:
                print(f"  🔄 Attempt {attempt + 1}/3")

                response = self.session.get(
                    api_url,
                    params={"url": url},
                    timeout=10
                )

                if response.status_code == 200:
                    data = response.json()

                    # TikWM returns: {code: 0, msg: "success", data: {...}}
                    if data.get('code') == 0 and 'data' in data:
                        video_data = data['data']

                        # Combine title + description for content
                        title = video_data.get('title', '')
                        description = video_data.get('description', '')
                        content = f"{title}\n\n{description}".strip()

                        author = video_data.get('author', {}).get('unique_id', 'unknown')
                        date = video_data.get('create_time', '')

                        if not content:
                            return {
                                "url": url,
                                "content": None,
                                "error": "TikTok video has no text content (title/description empty)"
                            }

                        return {
                            "url": url,
                            "content": content,
                            "type": "tiktok_video",
                            "author": author,
                            "date": str(date),
                            "raw_data": {"platform": "tiktok", "api": "tikwm"}
                        }
                    else:
                        error_msg = data.get('msg', 'Unknown error')
                        return {
                            "url": url,
                            "content": None,
                            "error": f"TikWM API error: {error_msg}"
                        }

                elif response.status_code == 429:
                    # Rate limited - queue for retry instead of blocking
                    retry_after = int(response.headers.get('Retry-After', 60))
                    print(f"    ⚠️  Rate limited (429) - queuing for retry in {retry_after}s")
                    self.queue_for_retry(url, retry_after)
                    return {
                        "url": url,
                        "content": None,
                        "error": f"Rate limited - queued for retry in {retry_after}s",
                        "queued": True
                    }

                else:
                    return {
                        "url": url,
                        "content": None,
                        "error": f"TikWM HTTP error: {response.status_code}"
                    }

            except requests.Timeout:
                print(f"    ⏱️  Timeout")
                if attempt == 2:
                    return {
                        "url": url,
                        "content": None,
                        "error": "TikWM API timeout after 3 attempts"
                    }
                time.sleep(2 ** attempt)

            except Exception as e:
                print(f"    ❌ Error: {e}")
                if attempt == 2:
                    return {
                        "url": url,
                        "content": None,
                        "error": f"TikTok fetch error: {str(e)}"
                    }
                time.sleep(2 ** attempt)

        return {
            "url": url,
            "content": None,
            "error": "TikTok fetch failed after 3 attempts"
        }

    def _fetch_instagram(self, url: str) -> Dict:
        """
        Fetch content from Instagram URL using InflactAPI.

        InflactAPI free tier: 50 requests/day (no credit card required).
        Endpoint: https://api.inflact.com/v1/posts/by-url

        Note: Requires INFLACT_API_KEY environment variable.

        Args:
            url: Instagram post URL (https://www.instagram.com/p/...)

        Returns:
            Dict with url, content (caption), type, author, date
        """
        print(f"📸 Instagram: Fetching via InflactAPI")

        # Check for API key
        inflact_api_key = os.getenv('INFLACT_API_KEY')
        if not inflact_api_key:
            return {
                "url": url,
                "content": None,
                "error": "INFLACT_API_KEY not set - cannot fetch Instagram posts (get free key at inflact.com)"
            }

        api_url = "https://api.inflact.com/v1/posts/by-url"
        headers = {
            "Authorization": f"Bearer {inflact_api_key}"
        }

        for attempt in range(3):
            try:
                print(f"  🔄 Attempt {attempt + 1}/3")

                response = self.session.get(
                    api_url,
                    params={"url": url},
                    headers=headers,
                    timeout=10
                )

                if response.status_code == 200:
                    data = response.json()

                    if 'post' in data:
                        post = data['post']
                        caption = post.get('caption', '')
                        author = post.get('owner', {}).get('username', 'unknown')
                        date = post.get('taken_at', '')

                        if not caption:
                            return {
                                "url": url,
                                "content": None,
                                "error": "Instagram post has no caption"
                            }

                        return {
                            "url": url,
                            "content": caption,
                            "type": "instagram_post",
                            "author": author,
                            "date": str(date),
                            "raw_data": {"platform": "instagram", "api": "inflact"}
                        }
                    else:
                        return {
                            "url": url,
                            "content": None,
                            "error": "InflactAPI returned no post data"
                        }

                elif response.status_code == 401:
                    return {
                        "url": url,
                        "content": None,
                        "error": "InflactAPI unauthorized - check INFLACT_API_KEY"
                    }

                elif response.status_code == 429:
                    # Rate limited (free tier: 50/day) - queue for retry
                    retry_after = int(response.headers.get('Retry-After', 3600))
                    print(f"    ⚠️  Rate limited (429) - queuing for retry in {retry_after}s")
                    self.queue_for_retry(url, retry_after)
                    return {
                        "url": url,
                        "content": None,
                        "error": f"Rate limited - queued for retry in {retry_after}s",
                        "queued": True
                    }

                else:
                    return {
                        "url": url,
                        "content": None,
                        "error": f"InflactAPI HTTP error: {response.status_code}"
                    }

            except requests.Timeout:
                print(f"    ⏱️  Timeout")
                if attempt == 2:
                    return {
                        "url": url,
                        "content": None,
                        "error": "InflactAPI timeout after 3 attempts"
                    }
                time.sleep(2 ** attempt)

            except Exception as e:
                print(f"    ❌ Error: {e}")
                if attempt == 2:
                    return {
                        "url": url,
                        "content": None,
                        "error": f"Instagram fetch error: {str(e)}"
                    }
                time.sleep(2 ** attempt)

        return {
            "url": url,
            "content": None,
            "error": "Instagram fetch failed after 3 attempts"
        }

    def _fetch_with_jina(self, url: str) -> Dict:
        """
        Fetch content from generic URL using Jina AI Reader.

        Jina AI Reader is a FREE service (no key required) that extracts
        article content from any URL and returns clean markdown.

        Endpoint: https://r.jina.ai/{url}

        Args:
            url: Any article URL (TechCrunch, Medium, blogs, etc.)

        Returns:
            Dict with url, content (markdown), type, author, date
        """
        print(f"📰 Generic URL: Fetching via Jina AI Reader")

        # Jina AI Reader endpoint
        jina_url = f"https://r.jina.ai/{url}"

        for attempt in range(3):
            try:
                print(f"  🔄 Attempt {attempt + 1}/3")

                response = self.session.get(jina_url, timeout=15)

                if response.status_code == 200:
                    # Jina returns clean markdown text
                    content = response.text.strip()

                    if not content or len(content) < 50:
                        return {
                            "url": url,
                            "content": None,
                            "error": "Jina AI Reader returned empty or very short content"
                        }

                    # Extract title from first line (usually # Title in markdown)
                    lines = content.split('\n', 1)
                    title = lines[0].replace('#', '').strip() if lines else 'Unknown'

                    return {
                        "url": url,
                        "content": content,
                        "type": "article",
                        "author": "unknown",  # Jina doesn't extract author
                        "date": "",  # Jina doesn't extract date
                        "raw_data": {
                            "platform": "generic",
                            "api": "jina_ai_reader",
                            "title": title
                        }
                    }

                elif response.status_code == 429:
                    # Rate limited (rare for Jina) - queue for retry
                    retry_after = int(response.headers.get('Retry-After', 60))
                    print(f"    ⚠️  Rate limited (429) - queuing for retry in {retry_after}s")
                    self.queue_for_retry(url, retry_after)
                    return {
                        "url": url,
                        "content": None,
                        "error": f"Rate limited - queued for retry in {retry_after}s",
                        "queued": True
                    }

                else:
                    return {
                        "url": url,
                        "content": None,
                        "error": f"Jina AI Reader HTTP error: {response.status_code}"
                    }

            except requests.Timeout:
                print(f"    ⏱️  Timeout")
                if attempt == 2:
                    return {
                        "url": url,
                        "content": None,
                        "error": "Jina AI Reader timeout after 3 attempts"
                    }
                time.sleep(2 ** attempt)

            except Exception as e:
                print(f"    ❌ Error: {e}")
                if attempt == 2:
                    return {
                        "url": url,
                        "content": None,
                        "error": f"Generic URL fetch error: {str(e)}"
                    }
                time.sleep(2 ** attempt)

        return {
            "url": url,
            "content": None,
            "error": "Generic URL fetch failed after 3 attempts"
        }

    def _fetch_video_transcript(self, url: str) -> Dict:
        """
        Placeholder for V2: Fetch video transcript.

        This will be implemented in V2 with video transcription service integration.

        Args:
            url: Video URL

        Returns:
            Dict with transcript and metadata
        """
        return {
            "url": url,
            "content": None,
            "error": "Video transcription not yet implemented (coming in V2)"
        }


if __name__ == '__main__':
    # Test content fetcher
    import os
    fetcher = ContentFetcher(os.getenv('TWITTER_BEARER_TOKEN'))

    # Test URL
    test_url = "https://twitter.com/example/status/1234567890"
    result = fetcher.fetch_content(test_url)

    print("Result:")
    print(result)
