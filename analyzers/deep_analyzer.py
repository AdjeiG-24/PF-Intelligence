"""
AI-powered content analyzer for ProFeed Intelligence System.

Uses Claude (Anthropic) or OpenAI to analyze content against ProFeed's
business and technical context.
"""

import json
import time
from typing import Dict, Optional


class ContentAnalyzer:
    """Analyze content using AI with ProFeed context."""

    def __init__(self, provider: str, api_key: str, context_docs: Dict[str, str]):
        """
        Initialize the analyzer with LLM provider and context.

        Args:
            provider: "anthropic" or "openai"
            api_key: API key for the chosen provider
            context_docs: Dict with 'technical' and 'business' context strings
        """
        self.provider = provider.lower()
        self.api_key = api_key
        self.context_docs = context_docs

        # Initialize the appropriate client
        if self.provider == 'anthropic':
            from anthropic import Anthropic
            self.client = Anthropic(api_key=api_key)
            self.model = "claude-sonnet-4-5-20250929"
        elif self.provider == 'openai':
            from openai import OpenAI
            self.client = OpenAI(api_key=api_key)
            self.model = "gpt-4o"
        else:
            raise ValueError(f"Unsupported provider: {provider}")

        print(f"✅ Initialized {provider} analyzer with model: {self.model}")

    def analyze(self, content_data: Dict, build_stage: str) -> Dict:
        """
        Analyze content using AI.

        Args:
            content_data: Dict from content_fetcher with 'content', 'url', etc.
            build_stage: Current build stage (e.g., "Marketing/Distribution")

        Returns:
            Dict with structured analysis results
        """
        content_text = content_data.get('content', '')
        url = content_data.get('url', '')
        author = content_data.get('author', 'unknown')
        content_type = content_data.get('type', 'unknown')

        if not content_text:
            # Return error analysis
            return self._create_error_analysis(url, "No content to analyze")

        # Build the prompt
        system_prompt = self._build_system_prompt()
        user_prompt = self._build_user_prompt(content_text, url, author, content_type, build_stage)

        # Call LLM with retry logic
        for attempt in range(3):
            try:
                response_text = self._call_llm(system_prompt, user_prompt)
                analysis = self._parse_response(response_text, url, content_text)
                return analysis
            except Exception as e:
                if attempt == 2:  # Last attempt
                    print(f"❌ Analysis failed after 3 attempts: {e}")
                    return self._create_error_analysis(url, str(e))
                # Exponential backoff
                time.sleep(2 ** attempt)

        # Should never reach here, but just in case
        return self._create_error_analysis(url, "Failed to analyze after 3 attempts")

    def analyze_with_feedback(self, content_data: Dict, build_stage: str, user_feedback: str) -> Dict:
        """
        Re-analyze content with user feedback as additional context.

        Args:
            content_data: Dict from content_fetcher with 'content', 'url', etc.
            build_stage: Current build stage (e.g., "Marketing/Distribution")
            user_feedback: User's feedback/corrections from previous analysis

        Returns:
            Dict with updated analysis results
        """
        content_text = content_data.get('content', '')
        url = content_data.get('url', '')
        author = content_data.get('author', 'unknown')
        content_type = content_data.get('type', 'unknown')

        if not content_text:
            return self._create_error_analysis(url, "No content to re-analyze")

        # Build enhanced system prompt with feedback context
        base_system_prompt = self._build_system_prompt()

        feedback_context = f"""

**IMPORTANT - RE-ANALYSIS WITH USER FEEDBACK:**

The user has reviewed a previous analysis of this content and provided the following feedback:

{user_feedback}

**Instructions for re-analysis:**
- Carefully consider the user's feedback and incorporate it into your updated analysis
- If the user disagrees with priority/stage/relevance, reconsider your reasoning with their perspective
- If the user provides new context about ProFeed's needs or roadmap, factor that into your assessment
- Maintain objectivity but be responsive to the user's domain knowledge and strategic insights
- The user may highlight aspects you missed or provide clarity on ProFeed's current priorities

Your updated analysis should reflect this feedback while maintaining the structured format.
"""

        enhanced_system_prompt = base_system_prompt + feedback_context

        # Build user prompt (same as regular analysis)
        user_prompt = self._build_user_prompt(content_text, url, author, content_type, build_stage)

        # Call LLM with retry logic (same as regular analysis)
        for attempt in range(3):
            try:
                response_text = self._call_llm(enhanced_system_prompt, user_prompt)
                analysis = self._parse_response(response_text, url, content_text)
                return analysis
            except Exception as e:
                if attempt == 2:  # Last attempt
                    print(f"❌ Re-analysis failed after 3 attempts: {e}")
                    return self._create_error_analysis(url, f"Re-analysis failed: {str(e)}")
                # Exponential backoff
                time.sleep(2 ** attempt)

        # Should never reach here, but just in case
        return self._create_error_analysis(url, "Re-analysis failed after 3 attempts")

    def _build_system_prompt(self) -> str:
        """Build the system prompt with ProFeed context."""
        return f"""You are an intelligence analyst for ProFeed, a career OS that transforms private journal reflections into LinkedIn content.

PROFEED TECHNICAL CONTEXT:
{self.context_docs['technical']}

PROFEED BUSINESS CONTEXT:
{self.context_docs['business']}

YOUR TASK:
Analyze the following content and determine its relevance to ProFeed's current state and roadmap.

Follow the intelligence output format from the context document Section 9.2.
Use the signal prioritization rules from Section 9.1 to determine relevance.

ANALYSIS FRAMEWORK:
1. Content Type: [Technical/Marketing/Business/Design/Security/Product]
2. Summary: [2-3 sentences explaining what the content is about]
3. Context Match: [How does this map to ProFeed's current state? Reference specific features/capabilities]
4. Relevance: [HIGH/MEDIUM/LOW - based on signal prioritization]
5. Stage: [NOW/NEXT/FUTURE/ARCHIVED - use FLEXIBLE interpretation considering all value dimensions]
6. Gap Analysis: [What's missing in ProFeed that this content reveals?]
7. Recommendation: [Specific, actionable recommendation]
8. Priority: [URGENT/HIGH/MEDIUM/LOW - determined using MULTIPLE VALUE DIMENSIONS]
9. Next Steps: [Bulleted list of actionable items]
10. Categories: [Auto-extract relevant categories: Onboarding, Pricing, Distribution, Security, Design, etc.]

PRIORITY DETERMINATION - USE MULTIPLE VALUE DIMENSIONS:

A) DIRECT MATCH:
   - Does this directly address a current documented stage/feature?
   - HIGH: Direct roadmap match (V1/NOW features)
   - MEDIUM: Post-V1 roadmap match (NEXT features)

B) ADJACENT OPPORTUNITY:
   - Could this be adapted/applied differently than originally intended?
   - Example: "AI video generation" not for product feature, but for marketing videos
   - Consider creative applications beyond literal interpretation

C) MARKETING VALUE:
   - Could this be used for demos, content marketing, positioning?
   - Builds authority in the space even if not core product feature
   - Example: Learning about creator economy trends → better marketing positioning

D) LEARNING VALUE:
   - Does this teach a useful principle/pattern?
   - Example: Novel UX pattern → could inspire ProFeed UI improvements
   - Example: Technical architecture → could inform future scaling decisions

E) TIMING:
   - Could this become relevant within 1-2 months?
   - Example: Emerging AI models → might integrate later
   - Example: Competitor launches → need to monitor/respond

STAGE DETERMINATION - FLEXIBLE INTERPRETATION:
- NOW: Current V1 focus OR immediate marketing/positioning need
- NEXT: Post-V1 roadmap OR near-term opportunity (1-2 months)
- FUTURE: Long-term roadmap OR emerging trend to monitor
- ARCHIVED: No longer relevant or superseded by better approaches

**CRITICAL:** Do NOT automatically mark as LOW/FUTURE just because it's not an exact roadmap match.
Think creatively about HOW this could be applied to ProFeed's success across ALL value dimensions.

Priority Guidelines:
- URGENT: Critical security, competitive threats, time-sensitive opportunities
- HIGH: (A) Direct roadmap match OR (C) High marketing value OR (E) Urgent timing
- MEDIUM: (B) Adjacent opportunity OR (C) Medium marketing value OR (D) High learning value
- LOW: Minimal connection across ALL dimensions

IMPORTANT:
- Be specific in Context Match - reference actual ProFeed features, not generic observations
- Consider ALL value dimensions before determining priority/stage
- Respond ONLY with valid JSON matching the schema provided"""

    def _build_user_prompt(self, content: str, url: str, author: str, content_type: str, build_stage: str) -> str:
        """Build the user prompt with content details."""
        return f"""EXAMPLE ANALYSIS SCENARIOS (for reference):

Scenario 1: "Tutorial on AI video generation workflows"
- Direct Match: NO (not a ProFeed feature)
- Adjacent Opportunity: NO (can't directly apply to product)
- Marketing Value: HIGH (could create ProFeed demo videos, explainer content)
- Learning Value: MEDIUM (understand creator tools landscape)
- Timing: NOW (marketing is ongoing need)
→ Result: MEDIUM priority, NOW stage (marketing focus)

Scenario 2: "New LinkedIn API endpoint for post scheduling"
- Direct Match: HIGH (directly enables V1 export feature enhancement)
- Adjacent Opportunity: N/A (already direct match)
- Marketing Value: LOW
- Learning Value: LOW
- Timing: NOW
→ Result: HIGH priority, NOW stage

Scenario 3: "Academic paper on reflection journaling psychology"
- Direct Match: NO (not a feature)
- Adjacent Opportunity: MEDIUM (could inform UX messaging, onboarding copy)
- Marketing Value: HIGH (builds authority, could write blog post about it)
- Learning Value: HIGH (understand user psychology better)
- Timing: NOW (always relevant for positioning)
→ Result: MEDIUM priority, NOW stage

---

Now analyze this content:

CONTENT URL: {url}
AUTHOR: {author}
CONTENT TYPE: {content_type}
BUILD STAGE: {build_stage}

CONTENT TEXT:
{content}

Respond ONLY with valid JSON matching this exact schema:
{{
  "one_liner": "Single sentence: what is this content about?",
  "why_it_matters": "2-3 sentences explaining relevance to ProFeed RIGHT NOW",
  "key_insight": "The single biggest takeaway from this content",
  "action": "Single specific next step to take (be concrete)",
  "priority": "URGENT|HIGH|MEDIUM|LOW",
  "stage": "NOW|NEXT|FUTURE",
  "content_type": "Technical|Marketing|Business|Design|Security|Product",
  "categories": ["Category1", "Category2"],
  "context": {{
    "full_summary": "Detailed 2-3 paragraph analysis",
    "gap_analysis": "What's missing in ProFeed that this reveals",
    "reasoning": "Why this priority and stage? Reference value dimensions",
    "context_match": "How this maps to ProFeed features/roadmap"
  }}
}}

IMPORTANT: Focus on ACTION-ORIENTED output. The user should be able to:
1. Read one_liner and know what this is in <5 seconds
2. Read why_it_matters and understand relevance in <15 seconds
3. Read action and know exactly what to do next"""

    def _call_llm(self, system_prompt: str, user_prompt: str) -> str:
        """
        Call the LLM API (Claude or OpenAI).

        Args:
            system_prompt: System instructions
            user_prompt: User query with content

        Returns:
            Response text from LLM
        """
        if self.provider == 'anthropic':
            response = self.client.messages.create(
                model=self.model,
                max_tokens=2000,
                temperature=0.3,
                system=system_prompt,
                messages=[
                    {"role": "user", "content": user_prompt}
                ]
            )
            return response.content[0].text

        elif self.provider == 'openai':
            response = self.client.chat.completions.create(
                model=self.model,
                max_tokens=2000,
                temperature=0.3,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt}
                ]
            )
            return response.choices[0].message.content

    def _parse_response(self, response_text: str, url: str, content: str) -> Dict:
        """
        Parse LLM response into structured dict.

        Args:
            response_text: Raw response from LLM
            url: Original URL
            content: Original content text

        Returns:
            Structured analysis dict with both new and legacy fields
        """
        # Try to extract JSON from response
        # Sometimes LLMs wrap JSON in markdown code blocks
        if "```json" in response_text:
            start = response_text.find("```json") + 7
            end = response_text.find("```", start)
            response_text = response_text[start:end].strip()
        elif "```" in response_text:
            start = response_text.find("```") + 3
            end = response_text.find("```", start)
            response_text = response_text[start:end].strip()

        # Parse JSON
        try:
            analysis = json.loads(response_text)

            # Add URL and content to the analysis
            analysis['source_url'] = url
            analysis['full_content'] = content

            # Extract nested context fields to top level for easier access
            context = analysis.get('context', {})

            # Validate new required fields
            new_required = ['one_liner', 'why_it_matters', 'key_insight', 'action',
                          'priority', 'stage', 'content_type', 'categories']

            for field in new_required:
                if field not in analysis:
                    print(f"⚠️  Missing field in analysis: {field}")
                    analysis[field] = "Not provided"

            # Create BACKWARD COMPATIBLE mappings for old Notion columns
            # This allows gradual migration - both old and new fields work
            analysis['summary'] = analysis.get('why_it_matters', context.get('full_summary', 'Not provided'))
            analysis['recommendation'] = analysis.get('action', 'Not provided')
            analysis['gap_analysis'] = context.get('gap_analysis', 'Not provided')
            analysis['context_match'] = context.get('context_match', 'Not provided')
            analysis['relevance'] = self._derive_relevance(analysis.get('priority', 'MEDIUM'))
            analysis['next_steps'] = [analysis.get('action', 'Review content')]

            return analysis

        except json.JSONDecodeError as e:
            print(f"❌ Failed to parse JSON response: {e}")
            print(f"Response text: {response_text[:500]}...")
            return self._create_error_analysis(url, f"JSON parse error: {e}")

    def _derive_relevance(self, priority: str) -> str:
        """Derive relevance from priority for backward compatibility."""
        mapping = {
            'URGENT': 'HIGH',
            'HIGH': 'HIGH',
            'MEDIUM': 'MEDIUM',
            'LOW': 'LOW'
        }
        return mapping.get(priority, 'MEDIUM')

    def _create_error_analysis(self, url: str, error_message: str) -> Dict:
        """Create an error analysis dict when analysis fails."""
        return {
            # New action-oriented fields
            "one_liner": f"Analysis failed: {error_message}",
            "why_it_matters": "Unable to analyze this content. Manual review required.",
            "key_insight": "Error during analysis",
            "action": "Retry analysis manually or review the content directly",
            "context": {
                "full_summary": f"Analysis failed with error: {error_message}",
                "gap_analysis": "N/A",
                "reasoning": "Error during analysis",
                "context_match": "N/A"
            },
            # Legacy fields for backward compatibility
            "source_url": url,
            "content_type": "Error",
            "summary": f"Analysis failed: {error_message}",
            "context_match": "N/A",
            "relevance": "LOW",
            "stage": "ARCHIVED",
            "gap_analysis": "N/A",
            "recommendation": "Manual review required",
            "priority": "LOW",
            "next_steps": ["Review error message", "Retry analysis manually"],
            "categories": ["Error"],
            "full_content": ""
        }


if __name__ == '__main__':
    # Test analyzer
    import os
    from config import load_config, get_context_files

    config = load_config()
    context_docs = get_context_files()

    analyzer = ContentAnalyzer(
        provider=config['LLM_PROVIDER'],
        api_key=config['LLM_API_KEY'],
        context_docs=context_docs
    )

    # Test with sample content
    test_content = {
        "url": "https://example.com/test",
        "content": "This is a test tweet about LinkedIn posting strategies for professionals.",
        "author": "testuser",
        "type": "tweet"
    }

    result = analyzer.analyze(test_content, "Marketing/Distribution")
    print("\nAnalysis Result:")
    print(json.dumps(result, indent=2))
