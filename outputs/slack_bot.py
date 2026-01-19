"""
Slack Bot for ProFeed Intelligence System.

Phase 2 upgrade: Full Slack App with Socket Mode using slack-bolt.
Supports slash commands for research management.

Backward compatible: Falls back to webhook-only mode if bot tokens not available.
"""

import os
import time
import threading
import requests
from typing import Dict, Optional, Callable


class SlackBot:
    """
    Full Slack bot with slash commands and notifications.

    Supports both:
    - Socket Mode (with SLACK_BOT_TOKEN + SLACK_APP_TOKEN)
    - Webhook-only mode (with SLACK_WEBHOOK_URL)
    """

    def __init__(
        self,
        bot_token: str = None,
        app_token: str = None,
        channel_id: str = None,
        webhook_url: str = None,
        research_engine=None
    ):
        """
        Initialize Slack bot.

        Args:
            bot_token: Slack Bot User OAuth Token (xoxb-xxx)
            app_token: Slack App-Level Token for Socket Mode (xapp-xxx)
            channel_id: Default channel ID for messages
            webhook_url: Webhook URL (fallback for notifications)
            research_engine: ResearchEngine instance for /research commands
        """
        self.bot_token = bot_token
        self.app_token = app_token
        self.channel_id = channel_id
        self.webhook_url = webhook_url
        self.research_engine = research_engine

        # Track if bot mode is available
        self.bot_mode = bool(bot_token and app_token)

        # Slack Bolt app (only if bot mode)
        self.app = None
        self._socket_handler = None

        if self.bot_mode:
            self._init_bolt_app()
            print("✅ Slack bot initialized (Socket Mode)")
        else:
            print("✅ Slack notifier initialized (Webhook only)")

    def _init_bolt_app(self):
        """Initialize Slack Bolt app with slash commands."""
        try:
            from slack_bolt import App
            from slack_bolt.adapter.socket_mode import SocketModeHandler

            self.app = App(token=self.bot_token)

            # Register slash commands
            self._register_commands()

            print("   - Slash commands registered")

        except ImportError:
            print("⚠️ slack-bolt not installed, falling back to webhook mode")
            self.bot_mode = False
            self.app = None

    def _register_commands(self):
        """Register slash commands with the Bolt app."""
        if not self.app:
            return

        @self.app.command("/research")
        def handle_research(ack, command, respond):
            """Handle /research command."""
            ack()  # Acknowledge immediately

            text = command.get("text", "").strip()

            if not text:
                respond(self._research_help())
                return

            if text == "list":
                respond(self._research_list())
                return

            if text.startswith("stop "):
                try:
                    question_id = int(text.replace("stop ", "").strip())
                    respond(self._research_stop(question_id))
                except ValueError:
                    respond("Usage: `/research stop [number]`")
                return

            if text.startswith("resume "):
                try:
                    question_id = int(text.replace("resume ", "").strip())
                    respond(self._research_resume(question_id))
                except ValueError:
                    respond("Usage: `/research resume [number]`")
                return

            # Otherwise, it's a new research question
            respond(self._research_add(text))

        @self.app.command("/trends")
        def handle_trends(ack, respond):
            """Handle /trends command (placeholder for Phase 3)."""
            ack()
            respond({
                "response_type": "ephemeral",
                "text": "🔮 Pattern detection coming in Phase 3!\n\nThis will show:\n- Trending topics this week\n- Emerging keywords\n- Week-over-week comparisons"
            })

        @self.app.command("/research_test")
        def handle_research_test(ack, command, respond):
            """Handle /research_test command for dev testing."""
            ack()
            query = command.get("text", "").strip() or "LinkedIn content tools"
            respond(f"🔍 Running test search for: {query}")

            if self.research_engine:
                results = self.research_engine.search_all_sources(query, max_per_source=3)
                formatted = self.research_engine.format_results_for_slack(results["combined"], max_items=5)
                respond(f"*Results for '{query}':*\n\n{formatted}")
            else:
                respond("⚠️ Research engine not initialized")

    def _research_help(self) -> Dict:
        """Return help message for /research command."""
        return {
            "response_type": "ephemeral",
            "blocks": [
                {
                    "type": "section",
                    "text": {
                        "type": "mrkdwn",
                        "text": "*📚 Research Commands*"
                    }
                },
                {
                    "type": "section",
                    "text": {
                        "type": "mrkdwn",
                        "text": (
                            "`/research [question]` - Add a new research question\n"
                            "`/research list` - Show all research questions\n"
                            "`/research stop [#]` - Pause a research question\n"
                            "`/research resume [#]` - Resume a paused question"
                        )
                    }
                },
                {
                    "type": "section",
                    "text": {
                        "type": "mrkdwn",
                        "text": (
                            "*Example:*\n"
                            "`/research LinkedIn scheduling tools with AI`"
                        )
                    }
                }
            ]
        }

    def _research_add(self, question: str) -> Dict:
        """Add a new research question."""
        if not self.research_engine:
            return {
                "response_type": "ephemeral",
                "text": "⚠️ Research engine not available"
            }

        result = self.research_engine.add_question(question)

        return {
            "response_type": "in_channel",
            "blocks": [
                {
                    "type": "section",
                    "text": {
                        "type": "mrkdwn",
                        "text": f"✅ *Added research question #{result['id']}*"
                    }
                },
                {
                    "type": "section",
                    "text": {
                        "type": "mrkdwn",
                        "text": f"_{question}_"
                    }
                },
                {
                    "type": "context",
                    "elements": [
                        {
                            "type": "mrkdwn",
                            "text": "🔍 Will search HN and Twitter for matching content"
                        }
                    ]
                }
            ]
        }

    def _research_list(self) -> Dict:
        """List active research questions."""
        if not self.research_engine:
            return {
                "response_type": "ephemeral",
                "text": "⚠️ Research engine not available"
            }

        questions = self.research_engine.list_questions()

        if not questions:
            return {
                "response_type": "ephemeral",
                "text": "📭 No research questions yet.\n\nAdd one with `/research [your question]`"
            }

        blocks = [
            {
                "type": "section",
                "text": {
                    "type": "mrkdwn",
                    "text": "*📚 Research Questions*"
                }
            }
        ]

        for q in questions:
            status_emoji = "🟢" if q["status"] == "active" else "⏸️"
            results_text = f"{q['results_count']} results" if q['results_count'] > 0 else "No results yet"

            blocks.append({
                "type": "section",
                "text": {
                    "type": "mrkdwn",
                    "text": f"{status_emoji} *#{q['id']}* {q['question']}\n_{results_text}_"
                }
            })

        return {
            "response_type": "ephemeral",
            "blocks": blocks
        }

    def _research_stop(self, question_id: int) -> Dict:
        """Stop a research question."""
        if not self.research_engine:
            return {
                "response_type": "ephemeral",
                "text": "⚠️ Research engine not available"
            }

        success = self.research_engine.stop_question(question_id)

        if success:
            return {
                "response_type": "in_channel",
                "text": f"⏸️ Paused research question #{question_id}"
            }
        else:
            return {
                "response_type": "ephemeral",
                "text": f"❌ Research question #{question_id} not found"
            }

    def _research_resume(self, question_id: int) -> Dict:
        """Resume a paused research question."""
        if not self.research_engine:
            return {
                "response_type": "ephemeral",
                "text": "⚠️ Research engine not available"
            }

        success = self.research_engine.resume_question(question_id)

        if success:
            return {
                "response_type": "in_channel",
                "text": f"▶️ Resumed research question #{question_id}"
            }
        else:
            return {
                "response_type": "ephemeral",
                "text": f"❌ Research question #{question_id} not found"
            }

    def start(self):
        """Start Socket Mode handler in background thread."""
        if not self.bot_mode or not self.app:
            print("⚠️ Cannot start bot: not in bot mode")
            return False

        try:
            from slack_bolt.adapter.socket_mode import SocketModeHandler

            self._socket_handler = SocketModeHandler(self.app, self.app_token)

            # Start in background thread
            thread = threading.Thread(target=self._socket_handler.start, daemon=True)
            thread.start()

            print("🚀 Slack bot started (Socket Mode)")
            return True

        except Exception as e:
            print(f"❌ Failed to start Slack bot: {e}")
            return False

    def stop(self):
        """Stop the Socket Mode handler."""
        if self._socket_handler:
            try:
                self._socket_handler.close()
                print("⏹️ Slack bot stopped")
            except Exception as e:
                print(f"⚠️ Error stopping Slack bot: {e}")

    def notify(self, analysis: Dict, notion_url: str):
        """
        Send Slack notification if priority is HIGH or URGENT.

        Backward compatible: Works in both bot mode and webhook-only mode.

        Args:
            analysis: Analysis dict from analyzer
            notion_url: URL of the Notion page
        """
        priority = analysis.get('priority', 'LOW')

        # Only notify for HIGH or URGENT
        if priority not in ['HIGH', 'URGENT']:
            return

        # Format the message
        message = self._format_notification(analysis, notion_url)

        # Send via webhook (works in both modes)
        if self.webhook_url:
            self._send_webhook(message)

    def _send_webhook(self, message: Dict):
        """Send message via webhook."""
        for attempt in range(3):
            try:
                response = requests.post(
                    self.webhook_url,
                    json=message,
                    timeout=10
                )

                if response.status_code == 200:
                    print(f"📢 Slack notification sent")
                    return
                else:
                    # Log the error response for debugging
                    error_text = response.text[:200] if response.text else "(empty)"
                    print(f"⚠️ Slack notification failed: {response.status_code} - {error_text}")

            except Exception as e:
                if attempt == 2:
                    print(f"❌ Failed to send Slack notification after 3 attempts: {e}")
                    return
                time.sleep(2 ** attempt)

    def _format_notification(self, analysis: Dict, notion_url: str) -> Dict:
        """
        Format Slack message using Block Kit.

        Args:
            analysis: Analysis dict
            notion_url: Notion page URL

        Returns:
            Dict with Slack message payload
        """
        priority = analysis.get('priority', 'MEDIUM')

        # Support both new and legacy field names
        summary = analysis.get('why_it_matters', analysis.get('summary', ''))
        recommendation = analysis.get('action', analysis.get('recommendation', ''))
        content_type = analysis.get('content_type', 'Unknown')
        stage = analysis.get('stage', 'FUTURE')
        source_url = analysis.get('source_url', '')

        # Map priority to emoji
        priority_emoji = {
            "URGENT": "🚨",
            "HIGH": "🔴",
            "MEDIUM": "🟡",
            "LOW": "🔵"
        }

        emoji = priority_emoji.get(priority, "🔵")
        header_text = f"{emoji} {priority} Priority Intelligence Alert"

        # Build blocks list
        blocks = [
            {
                "type": "header",
                "text": {
                    "type": "plain_text",
                    "text": header_text[:150]  # Slack header max is 150 chars
                }
            },
            {
                "type": "section",
                "fields": [
                    {
                        "type": "mrkdwn",
                        "text": f"*Content Type:* {content_type}"
                    },
                    {
                        "type": "mrkdwn",
                        "text": f"*Stage:* {stage}"
                    },
                    {
                        "type": "mrkdwn",
                        "text": f"*Priority:* {emoji} {priority}"
                    }
                ]
            },
            {
                "type": "section",
                "text": {
                    "type": "mrkdwn",
                    "text": f"*Why It Matters:*\n{summary[:500] if summary else 'N/A'}"
                }
            },
            {
                "type": "section",
                "text": {
                    "type": "mrkdwn",
                    "text": f"*Action:*\n{recommendation[:500] if recommendation else 'N/A'}"
                }
            }
        ]

        # Only add action buttons if URLs are valid (non-empty)
        action_buttons = []
        if notion_url and notion_url.startswith('http'):
            action_buttons.append({
                "type": "button",
                "text": {
                    "type": "plain_text",
                    "text": "View in Notion"
                },
                "url": notion_url
            })
        if source_url and source_url.startswith('http'):
            action_buttons.append({
                "type": "button",
                "text": {
                    "type": "plain_text",
                    "text": "View Source"
                },
                "url": source_url
            })

        # Only add actions block if there are valid buttons
        if action_buttons:
            blocks.append({
                "type": "actions",
                "elements": action_buttons
            })

        return {"blocks": blocks}

    def send_research_results(self, results: Dict, question: str):
        """
        Send research results to Slack channel.

        Args:
            results: Results from research engine
            question: The research question
        """
        if not self.bot_mode or not self.app:
            print("⚠️ Cannot send results: not in bot mode")
            return

        if not self.channel_id:
            print("⚠️ Cannot send results: no channel_id configured")
            return

        try:
            combined = results.get("combined", [])

            if not combined:
                return

            formatted = self.research_engine.format_results_for_slack(combined, max_items=5) if self.research_engine else "Results available"

            self.app.client.chat_postMessage(
                channel=self.channel_id,
                text=f"🔍 New results for: {question}",
                blocks=[
                    {
                        "type": "section",
                        "text": {
                            "type": "mrkdwn",
                            "text": f"*🔍 Research Results*\n_{question}_"
                        }
                    },
                    {
                        "type": "divider"
                    },
                    {
                        "type": "section",
                        "text": {
                            "type": "mrkdwn",
                            "text": formatted
                        }
                    }
                ]
            )
            print(f"📤 Sent research results to Slack")

        except Exception as e:
            print(f"❌ Failed to send research results: {e}")


# Backward compatibility alias
SlackNotifier = SlackBot


if __name__ == '__main__':
    # Test Slack bot
    import sys
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    from config import load_config

    config = load_config()

    # Check for bot mode credentials
    bot_token = config.get('SLACK_BOT_TOKEN')
    app_token = config.get('SLACK_APP_TOKEN')
    channel_id = config.get('SLACK_CHANNEL_ID')
    webhook_url = config.get('SLACK_WEBHOOK_URL')

    print("\n" + "="*60)
    print("SLACK BOT TEST")
    print("="*60)

    if bot_token and app_token:
        print("\n✅ Bot mode credentials found")
        print(f"   Channel ID: {channel_id or 'Not set'}")

        bot = SlackBot(
            bot_token=bot_token,
            app_token=app_token,
            channel_id=channel_id,
            webhook_url=webhook_url
        )

        print("\nStarting bot (will run for 30 seconds)...")
        print("Try using /research in Slack!")

        bot.start()
        time.sleep(30)
        bot.stop()

    else:
        print("\n⚠️ Bot mode credentials not found")
        print("   Running in webhook-only mode")

        notifier = SlackBot(webhook_url=webhook_url)

        # Test with sample notification
        test_analysis = {
            "source_url": "https://example.com/test",
            "content_type": "Marketing",
            "why_it_matters": "Test notification for the ProFeed intelligence system.",
            "action": "Continue monitoring similar content for insights.",
            "priority": "HIGH",
            "stage": "NOW"
        }

        print("\n📤 Sending test notification...")
        notifier.notify(test_analysis, "https://notion.so/test-page")

    print("\n" + "="*60)
    print("TEST COMPLETE")
    print("="*60)
