"""
Re-analysis handler for ProFeed Intelligence System.

Polls Notion database for entries marked for re-analysis,
re-runs analysis with user feedback, and updates the entry.
"""

import time
from datetime import datetime
from typing import Dict, List
from notion_client import Client
from analyzers.deep_analyzer import ContentAnalyzer


class ReanalyzeHandler:
    """Handles re-analysis of Notion entries based on user feedback."""

    def __init__(self, notion_api_key: str, notion_database_id: str, analyzer: ContentAnalyzer, build_stage: str = "Marketing/Distribution"):
        """
        Initialize re-analysis handler.

        Args:
            notion_api_key: Notion API key
            notion_database_id: Notion database ID
            analyzer: ContentAnalyzer instance for running analysis
            build_stage: Current build stage for analysis context
        """
        self.notion = Client(auth=notion_api_key)
        self.database_id = notion_database_id
        self.analyzer = analyzer
        self.build_stage = build_stage

        print("✅ Re-analysis handler initialized")

    def poll_for_reanalysis(self) -> List[str]:
        """
        Poll Notion for entries marked for re-analysis.

        Returns:
            List of page IDs that need re-analysis
        """
        try:
            # Query database for entries with "Re-analyze" checkbox checked
            response = self.notion.databases.query(
                database_id=self.database_id,
                filter={
                    "property": "Re-analyze",
                    "checkbox": {
                        "equals": True
                    }
                }
            )

            page_ids = [page['id'] for page in response.get('results', [])]

            if page_ids:
                print(f"🔄 Found {len(page_ids)} entries marked for re-analysis")

            return page_ids

        except Exception as e:
            print(f"❌ Error polling for re-analysis: {e}")
            return []

    def reanalyze_entry(self, page_id: str):
        """
        Re-analyze a single Notion entry with user feedback.

        Args:
            page_id: Notion page ID to re-analyze
        """
        try:
            # Fetch current entry
            page = self.notion.pages.retrieve(page_id=page_id)
            properties = page.get('properties', {})

            # Extract current data
            url = properties.get('Source URL', {}).get('url', 'unknown')
            original_content = self._extract_rich_text(properties.get('Full Content', {}))
            user_feedback = self._extract_rich_text(properties.get('User Feedback', {}))
            current_count = properties.get('Re-analysis Count', {}).get('number', 0)

            print(f"\n{'='*60}")
            print(f"🔄 Re-analyzing entry: {url}")
            print(f"📝 User feedback: {user_feedback[:100]}..." if user_feedback else "📝 No user feedback provided")
            print(f"{'='*60}\n")

            if not original_content:
                print(f"❌ Cannot re-analyze: Original content missing")
                return

            # Re-run analysis with feedback as additional context
            content_data = {
                'content': original_content,
                'url': url,
                'author': 'unknown',
                'type': 'unknown'
            }

            # Call analyzer with feedback using configured build stage
            analysis_result = self.analyzer.analyze_with_feedback(
                content_data=content_data,
                build_stage=self.build_stage,
                user_feedback=user_feedback
            )

            # Update Notion entry
            self._update_notion_entry(
                page_id=page_id,
                analysis=analysis_result,
                reanalysis_count=current_count + 1
            )

            print(f"✅ Re-analysis complete for {url}")
            print(f"   Updated: Priority, Recommendation, Gap Analysis")
            print(f"   Re-analysis count: {current_count + 1}")

        except Exception as e:
            print(f"❌ Error re-analyzing entry {page_id}: {e}")

    def _extract_rich_text(self, rich_text_property: Dict) -> str:
        """Extract plain text from Notion rich text property."""
        rich_text = rich_text_property.get('rich_text', [])
        return ''.join([block.get('plain_text', '') for block in rich_text])

    def _update_notion_entry(self, page_id: str, analysis: Dict, reanalysis_count: int):
        """
        Update Notion entry with re-analysis results.

        Args:
            page_id: Notion page ID
            analysis: Analysis result dict
            reanalysis_count: New re-analysis count
        """
        try:
            # Build properties to update
            properties = {
                # Update analysis fields
                "Priority": {
                    "select": {"name": analysis.get('priority', 'MEDIUM')}
                },
                "Recommendation": {
                    "rich_text": [{
                        "text": {"content": analysis.get('recommendation', '')[:2000]}
                    }]
                },
                "Gap Analysis": {
                    "rich_text": [{
                        "text": {"content": analysis.get('gap_analysis', '')[:2000]}
                    }]
                },
                "Summary": {
                    "rich_text": [{
                        "text": {"content": analysis.get('summary', '')[:2000]}
                    }]
                },
                # Uncheck "Re-analyze" checkbox
                "Re-analyze": {
                    "checkbox": False
                },
                # Increment re-analysis count
                "Re-analysis Count": {
                    "number": reanalysis_count
                },
                # Update timestamp
                "Last Re-analyzed": {
                    "date": {
                        "start": datetime.now().isoformat()
                    }
                }
            }

            self.notion.pages.update(
                page_id=page_id,
                properties=properties
            )
            print(f"✅ Notion entry updated: {page_id}")

        except Exception as e:
            print(f"❌ Failed to update Notion entry: {e}")

    def run_polling_loop(self, interval_seconds: int = 1800):
        """
        Run continuous polling loop for re-analysis.

        Args:
            interval_seconds: Polling interval (default: 1800s = 30 minutes)
        """
        print(f"\n🔄 Starting re-analysis polling loop (interval: {interval_seconds}s)")

        while True:
            try:
                # Check for entries marked for re-analysis
                page_ids = self.poll_for_reanalysis()

                # Re-analyze each entry
                for page_id in page_ids:
                    self.reanalyze_entry(page_id)

                # Sleep until next poll
                if page_ids:
                    print(f"\n✅ Re-analyzed {len(page_ids)} entries")

                print(f"⏸️  Sleeping for {interval_seconds}s until next poll...")
                time.sleep(interval_seconds)

            except KeyboardInterrupt:
                print("\n⛔ Re-analysis polling stopped by user")
                break
            except Exception as e:
                print(f"❌ Error in polling loop: {e}")
                print(f"⏸️  Backing off for 60s before retry...")
                time.sleep(60)
