"""
Quick triage module for ProFeed Intelligence System.

Uses Claude Haiku for fast, cheap filtering of content before deep analysis.
Reduces API costs by ~70% by filtering out low-value content early.
"""

import json
import time
from typing import Dict, Optional


class QuickTriage:
    """Fast content triage using Claude Haiku."""

    # Haiku model for fast, cheap triage
    HAIKU_MODEL = "claude-3-5-haiku-20241022"

    # Minimum score to proceed to deep analysis
    TRIAGE_THRESHOLD = 7

    # Max content length for triage (~3K tokens)
    # Full content used for better accuracy, only cap extremely long content
    MAX_CONTENT_CHARS = 12000

    def __init__(self, api_key: str, context_summary: str = ""):
        """
        Initialize quick triage with Anthropic API key.

        Args:
            api_key: Anthropic API key
            context_summary: Brief summary of ProFeed context for relevance scoring
        """
        from anthropic import Anthropic
        self.client = Anthropic(api_key=api_key)
        self.context_summary = context_summary or self._default_context()
        print(f"✅ Quick triage initialized with {self.HAIKU_MODEL}")

    def _default_context(self) -> str:
        """Default ProFeed context for triage scoring."""
        return """ProFeed is a career OS that transforms private journal reflections into LinkedIn content.
Key areas of interest:
- LinkedIn publishing, content strategy, professional branding
- AI writing assistants, content generation, voice-to-text
- SaaS pricing models, onboarding, user retention
- Competitor analysis (LinkedIn tools, content platforms)
- Marketing distribution, growth tactics
- Security, privacy, data handling
Current stage: Marketing/Distribution focus"""

    def triage(self, content: str, url: str = "", content_type: str = "unknown") -> Dict:
        """
        Quick triage of content to determine if it's worth deep analysis.

        Uses full content for better accuracy, only caps at extremely long content.
        Cost difference is negligible (~$0.05/month extra vs 500 char limit).

        Args:
            content: Content text (capped at 12,000 chars for very long content)
            url: Source URL for logging
            content_type: Type of content (tweet, article, etc.)

        Returns:
            Dict with triage results:
            {
                "relevance_score": int (0-10),
                "primary_category": str,
                "one_sentence": str,
                "worth_deep_analysis": bool,
                "reasoning": str
            }
        """
        # Use full content for better accuracy, only cap extremely long content
        # 12K chars ≈ 3K tokens, keeps costs reasonable for very long reports
        excerpt = content[:self.MAX_CONTENT_CHARS] if len(content) > self.MAX_CONTENT_CHARS else content

        system_prompt = self._build_triage_prompt()
        user_prompt = f"""Quickly assess this content for relevance to ProFeed:

CONTENT TYPE: {content_type}
URL: {url}

CONTENT:
{excerpt}

Respond with JSON only."""

        # Call Haiku with retry
        for attempt in range(3):
            try:
                response = self.client.messages.create(
                    model=self.HAIKU_MODEL,
                    max_tokens=500,  # Slightly more room for reasoning with full content
                    temperature=0.1,
                    system=system_prompt,
                    messages=[{"role": "user", "content": user_prompt}]
                )
                result = self._parse_response(response.content[0].text)

                # Log the triage result
                self._log_result(result, url)
                return result

            except Exception as e:
                if attempt == 2:
                    print(f"❌ Triage failed after 3 attempts: {e}")
                    return self._error_result(str(e))
                time.sleep(1)

        return self._error_result("Triage failed after retries")

    def _build_triage_prompt(self) -> str:
        """Build the triage system prompt."""
        return f"""You are a fast content filter for ProFeed intelligence gathering.

PROFEED CONTEXT:
{self.context_summary}

YOUR TASK: Quickly score content relevance (0-10) and decide if it needs deep analysis.

SCORING GUIDE:
- 9-10: Direct competitor, critical security, or exact feature match
- 7-8: Highly relevant marketing, pricing, or product insight
- 5-6: Somewhat relevant, tangential connection
- 3-4: Loosely related, mostly noise
- 0-2: Completely irrelevant

RESPONSE FORMAT (JSON only):
{{
  "relevance_score": <0-10>,
  "primary_category": "<Product|Pricing|Marketing|Technical|Security|Competitor|Other>",
  "one_sentence": "<Single sentence: what is this about?>",
  "worth_deep_analysis": <true if score >= 7, else false>,
  "reasoning": "<Why this score? 1-2 sentences max>"
}}

Be fast and decisive. Err on the side of including content (score slightly higher if uncertain)."""

    def _parse_response(self, response_text: str) -> Dict:
        """Parse the Haiku response into structured dict."""
        # Extract JSON from potential markdown wrapping
        text = response_text.strip()
        if "```json" in text:
            start = text.find("```json") + 7
            end = text.find("```", start)
            text = text[start:end].strip()
        elif "```" in text:
            start = text.find("```") + 3
            end = text.find("```", start)
            text = text[start:end].strip()

        try:
            result = json.loads(text)

            # Ensure required fields
            result.setdefault("relevance_score", 5)
            result.setdefault("primary_category", "Other")
            result.setdefault("one_sentence", "Unknown content")
            result.setdefault("reasoning", "No reasoning provided")

            # Enforce threshold logic
            score = result.get("relevance_score", 5)
            result["worth_deep_analysis"] = score >= self.TRIAGE_THRESHOLD

            return result

        except json.JSONDecodeError as e:
            print(f"⚠️ Triage JSON parse error: {e}")
            return self._error_result(f"JSON parse error: {e}")

    def _error_result(self, error_msg: str) -> Dict:
        """Return error result that defaults to allowing deep analysis."""
        return {
            "relevance_score": 5,
            "primary_category": "Error",
            "one_sentence": f"Triage error: {error_msg}",
            "worth_deep_analysis": True,  # Default to allowing deep analysis on error
            "reasoning": f"Error during triage: {error_msg}. Defaulting to deep analysis."
        }

    def _log_result(self, result: Dict, url: str):
        """Log triage result with appropriate emoji."""
        score = result.get("relevance_score", 0)
        title = result.get("one_sentence", "Unknown")[:60]

        if score >= self.TRIAGE_THRESHOLD:
            print(f"🟢 High value ({score}/10): {title}... → Deep analysis")
        else:
            print(f"⚪ Filtered ({score}/10): {title}... → Stored as low-priority")


if __name__ == '__main__':
    # Test triage
    import os
    from dotenv import load_dotenv

    load_dotenv()
    api_key = os.getenv('ANTHROPIC_API_KEY')

    if not api_key:
        print("❌ ANTHROPIC_API_KEY not found in environment")
        exit(1)

    triage = QuickTriage(api_key=api_key)

    # Test with sample content
    test_cases = [
        {
            "content": "Just launched a new LinkedIn post scheduling tool with AI suggestions. Free tier available. 50% faster than Buffer.",
            "url": "https://twitter.com/saastool/status/123",
            "content_type": "tweet"
        },
        {
            "content": "Here's my morning routine: wake up at 5am, meditate, drink green juice, journal for 20 minutes. #wellness",
            "url": "https://twitter.com/influencer/status/456",
            "content_type": "tweet"
        },
        {
            "content": "Pricing strategy for SaaS: We moved from $29/mo to usage-based pricing and saw 40% increase in conversions.",
            "url": "https://twitter.com/founder/status/789",
            "content_type": "tweet"
        }
    ]

    print("\n" + "="*60)
    print("QUICK TRIAGE TEST")
    print("="*60 + "\n")

    for test in test_cases:
        print(f"\nTesting: {test['url']}")
        result = triage.triage(
            content=test['content'],
            url=test['url'],
            content_type=test['content_type']
        )
        print(f"Result: {json.dumps(result, indent=2)}\n")
