"""
Notion API client for ProFeed Intelligence System.

Writes analysis results to Notion database.
"""

import time
from datetime import datetime
from typing import Dict
from notion_client import Client


class NotionClient:
    """Client for writing analysis results to Notion database."""

    def __init__(self, api_key: str, database_id: str):
        """
        Initialize Notion client.

        Args:
            api_key: Notion integration API key
            database_id: ID of the database to write to
        """
        self.client = Client(auth=api_key)
        self.database_id = database_id
        print(f"✅ Notion client initialized")

    def create_page(self, analysis: Dict) -> str:
        """
        Create a new page in the Notion database with analysis results.

        Args:
            analysis: Analysis dict from analyzer

        Returns:
            URL of the created Notion page
        """
        # Extract title from summary
        title = self._extract_title(analysis.get('full_content', ''), analysis.get('summary', ''))

        # Format properties for Notion
        properties = self._format_notion_properties(analysis, title)

        # Retry logic for API calls
        for attempt in range(3):
            try:
                response = self.client.pages.create(
                    parent={"database_id": self.database_id},
                    properties=properties
                )

                page_url = response['url']
                print(f"✅ Created Notion page: {page_url}")
                return page_url

            except Exception as e:
                if attempt == 2:  # Last attempt
                    print(f"❌ Failed to create Notion page after 3 attempts: {e}")
                    raise
                # Exponential backoff
                time.sleep(2 ** attempt)

    def _extract_title(self, content: str, summary: str) -> str:
        """
        Extract title from content or summary.

        Args:
            content: Original content text
            summary: Analysis summary

        Returns:
            Title string (max 100 chars)
        """
        # Prefer first sentence of summary
        if summary:
            # Take first sentence (up to first period or 100 chars)
            first_sentence = summary.split('.')[0].strip()
            if first_sentence:
                return first_sentence[:100]

        # Fallback: first line of content
        if content:
            first_line = content.split('\n')[0].strip()
            if first_line:
                return first_line[:100]

        # Last fallback
        return "Untitled Intelligence Item"

    def _format_notion_properties(self, analysis: Dict, title: str) -> Dict:
        """
        Format analysis results as Notion properties.

        Uses ADDITIVE MIGRATION approach:
        - Writes to NEW columns (Why It Matters, Key Insight, Action)
        - Also writes to OLD columns (Summary, Recommendation) for backward compatibility
        - Both old and new columns get populated during transition period

        Args:
            analysis: Analysis dict with both new and legacy fields
            title: Title for the page (from one_liner or extracted)

        Returns:
            Dict of Notion properties
        """
        # Map priority to emoji
        priority_map = {
            "URGENT": "🚨 URGENT",
            "HIGH": "🔴 HIGH",
            "MEDIUM": "🟡 MEDIUM",
            "LOW": "🔵 LOW"
        }

        priority_value = priority_map.get(analysis.get('priority', 'MEDIUM'), '🟡 MEDIUM')

        # Use one_liner as title if available, otherwise use extracted title
        display_title = analysis.get('one_liner', title)[:100]

        # Extract context for Full Context field
        context = analysis.get('context', {})
        full_context = self._format_full_context(context, analysis)

        properties = {
            # === CORE FIELDS ===
            "Content Title": {
                "title": [
                    {
                        "text": {
                            "content": display_title
                        }
                    }
                ]
            },
            "Source URL": {
                "url": analysis.get('source_url', '')
            },
            "Date Added": {
                "date": {
                    "start": datetime.now().isoformat()
                }
            },
            "Content Type": {
                "select": {
                    "name": analysis.get('content_type', 'Unknown')
                }
            },
            "Stage Relevance": {
                "select": {
                    "name": analysis.get('stage', 'FUTURE')
                }
            },
            "Priority": {
                "select": {
                    "name": priority_value
                }
            },
            "Status": {
                "select": {
                    "name": "New"
                }
            },
            "Category": {
                "multi_select": [
                    {"name": cat} for cat in analysis.get('categories', [])
                ]
            },

            # === NEW ANALYSIS FIELDS (confirmed to exist in Notion) ===
            "Why It Matters": {
                "rich_text": [
                    {
                        "text": {
                            "content": (analysis.get('why_it_matters') or analysis.get('summary', ''))[:2000]
                        }
                    }
                ]
            },
            "Key Insight": {
                "rich_text": [
                    {
                        "text": {
                            "content": analysis.get('key_insight', '')[:2000]
                        }
                    }
                ]
            },
            "Action": {
                "rich_text": [
                    {
                        "text": {
                            "content": (analysis.get('action') or analysis.get('recommendation', ''))[:2000]
                        }
                    }
                ]
            },
            "Full Context": {
                "rich_text": [
                    {
                        "text": {
                            "content": full_context[:2000]
                        }
                    }
                ]
            },

            # === LEGACY FIELDS (kept for backward compatibility) ===
            "Summary": {
                "rich_text": [
                    {
                        "text": {
                            # Prefer why_it_matters (new field), fall back to summary (legacy)
                            # Also include key_insight if available
                            "content": self._build_summary_text(analysis)[:2000]
                        }
                    }
                ]
            },
            "Gap Analysis": {
                "rich_text": [
                    {
                        "text": {
                            "content": analysis.get('gap_analysis', '')[:2000]
                        }
                    }
                ]
            },
            "Recommendation": {
                "rich_text": [
                    {
                        "text": {
                            # Prefer action (new field), fall back to recommendation (legacy)
                            "content": (analysis.get('action') or analysis.get('recommendation', ''))[:2000]
                        }
                    }
                ]
            },
            "Full Content": {
                "rich_text": [
                    {
                        "text": {
                            "content": analysis.get('full_content', '')[:2000]
                        }
                    }
                ]
            },
            "Next Steps": {
                "rich_text": [
                    {
                        "text": {
                            "content": self._format_next_steps(analysis.get('next_steps', []))[:2000]
                        }
                    }
                ]
            }
        }

        return properties

    def _format_full_context(self, context: Dict, analysis: Dict) -> str:
        """
        Format the context dict into a readable string for Notion.

        Args:
            context: Nested context dict from analysis
            analysis: Full analysis dict for fallbacks

        Returns:
            Formatted context string
        """
        parts = []

        if context.get('full_summary'):
            parts.append(f"SUMMARY:\n{context['full_summary']}")

        if context.get('gap_analysis'):
            parts.append(f"\nGAP ANALYSIS:\n{context['gap_analysis']}")

        if context.get('context_match'):
            parts.append(f"\nCONTEXT MATCH:\n{context['context_match']}")

        if context.get('reasoning'):
            parts.append(f"\nREASONING:\n{context['reasoning']}")

        return "\n".join(parts) if parts else "No detailed context available"

    def _format_next_steps(self, next_steps: list) -> str:
        """
        Format next steps as bulleted list.

        Args:
            next_steps: List of action items

        Returns:
            Formatted string with bullets
        """
        if not next_steps:
            return "No action items specified"

        return "\n".join([f"• {step}" for step in next_steps])

    def _build_summary_text(self, analysis: Dict) -> str:
        """
        Build summary text from available fields.

        Combines why_it_matters (new) or summary (legacy) with key_insight if available.

        Args:
            analysis: Analysis dict

        Returns:
            Combined summary text
        """
        parts = []

        # Primary summary: prefer why_it_matters, fall back to summary
        primary = analysis.get('why_it_matters') or analysis.get('summary', '')
        if primary:
            parts.append(primary)

        # Add key insight if available
        key_insight = analysis.get('key_insight', '')
        if key_insight:
            parts.append(f"\nKey Insight: {key_insight}")

        return "\n".join(parts) if parts else "No summary available"


if __name__ == '__main__':
    # Test Notion client
    import os
    from config import load_config

    config = load_config()

    client = NotionClient(
        api_key=config['NOTION_API_KEY'],
        database_id=config['NOTION_DATABASE_ID']
    )

    # Test with sample analysis
    test_analysis = {
        "source_url": "https://example.com/test",
        "content_type": "Marketing",
        "summary": "This is a test analysis for the intelligence system.",
        "context_match": "Maps to LinkedIn content strategy features.",
        "relevance": "MEDIUM",
        "stage": "NOW",
        "gap_analysis": "No gaps identified in this test.",
        "recommendation": "Continue monitoring similar content.",
        "priority": "MEDIUM",
        "next_steps": ["Review test results", "Validate Notion integration", "Deploy to production"],
        "categories": ["Testing", "Integration"],
        "full_content": "This is sample content for testing the Notion client integration."
    }

    try:
        page_url = client.create_page(test_analysis)
        print(f"\n✅ Test successful! Page created: {page_url}")
    except Exception as e:
        print(f"\n❌ Test failed: {e}")
