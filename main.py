"""
ProFeed Intelligence System - Main Entry Point

Orchestrates continuous monitoring of external content via Telegram,
AI analysis with Claude/OpenAI, and storage in Notion with Slack notifications.

Phase 1 Features:
- Two-stage analysis (quick triage + deep analysis)
- File upload support (PDF, images, audio, docs)
- Action-oriented Notion schema

Phase 2 Features:
- Research engine (HN + Twitter search)
- Slack Bot with slash commands (/research, /trends)
"""

import os
import time
import sys
import threading
import traceback
from datetime import datetime

# Set Playwright browsers path for Render.com deployment
# This must be set before importing any Playwright-related modules
if not os.environ.get('PLAYWRIGHT_BROWSERS_PATH'):
    os.environ['PLAYWRIGHT_BROWSERS_PATH'] = '/opt/render/.cache/ms-playwright'
from config import load_config, get_context_files
from collectors.telegram_handler import TelegramHandler
from processors.content_fetcher import ContentFetcher
from processors.file_processor import FileProcessor
from analyzers.quick_triage import QuickTriage
from analyzers.deep_analyzer import ContentAnalyzer
from outputs.profeed_notion import NotionClient
from outputs.slack_bot import SlackBot
from collectors.research_engine import ResearchEngine
from utils.reanalyze_handler import ReanalyzeHandler
from utils.health_server import start_health_server, update_last_poll


def log(message: str):
    """Log with timestamp and force flush for Render logs."""
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    print(f"[{timestamp}] {message}", flush=True)


def process_url(url: str, fetcher, triage, analyzer, notion, slack, config, use_triage: bool = True):
    """
    Process a single URL through the two-stage intelligence pipeline.

    Args:
        url: URL to process
        fetcher: ContentFetcher instance
        triage: QuickTriage instance
        analyzer: ContentAnalyzer instance
        notion: NotionClient instance
        slack: SlackNotifier instance
        config: Configuration dict
        use_triage: Whether to use two-stage triage (default True)
    """
    log(f"\n🔍 Processing URL: {url}")

    # 1. Fetch content
    log(f"  📥 Fetching content...")
    try:
        content = fetcher.fetch_content(url)
    except Exception as e:
        log(f"  ❌ FETCH FAILED: {e}")
        log(f"  Traceback: {traceback.format_exc()}")
        return

    if content.get('error'):
        log(f"  ⚠️  Failed to fetch: {content['error']}")
        return

    content_text = content.get('content', '')
    log(f"  ✅ Content fetched ({len(content_text)} chars)")

    # 2. Quick Triage (Stage 1) - Skip deep analysis if low value
    if use_triage and triage:
        log(f"  🎯 Running quick triage...")
        try:
            triage_result = triage.triage(
                content=content_text,
                url=url,
                content_type=content.get('type', 'unknown')
            )

            if not triage_result.get('worth_deep_analysis', True):
                log(f"  ⚪ Filtered: Score {triage_result.get('relevance_score', 0)}/10")
                log(f"     Reason: {triage_result.get('reasoning', 'Low relevance')}")
                # TODO: Store low-priority items in separate view
                return

            log(f"  🟢 High value ({triage_result.get('relevance_score', 0)}/10): Proceeding to deep analysis")

        except Exception as e:
            log(f"  ⚠️  Triage failed, proceeding with deep analysis: {e}")

    # 3. Deep Analysis (Stage 2)
    log(f"  🤖 Running deep analysis...")
    try:
        analysis = analyzer.analyze(content, config['BUILD_STAGE'])
    except Exception as e:
        log(f"  ❌ ANALYSIS FAILED: {e}")
        log(f"  Traceback: {traceback.format_exc()}")
        return

    log(f"  ✅ Analysis complete:")
    log(f"     Title: {analysis.get('one_liner', 'N/A')[:50]}...")
    log(f"     Priority: {analysis.get('priority')}")
    log(f"     Stage: {analysis.get('stage')}")
    log(f"     Action: {analysis.get('action', 'N/A')[:50]}...")

    # 4. Write to Notion
    log(f"  📝 Writing to Notion...")
    try:
        notion_url = notion.create_page(analysis)
        log(f"  ✅ Saved to Notion: {notion_url}")
    except Exception as e:
        log(f"  ❌ Failed to write to Notion: {e}")
        log(f"  Traceback: {traceback.format_exc()}")
        notion_url = "Error creating Notion page"

    # 5. Notify Slack if high priority
    if analysis.get('priority') in ['URGENT', 'HIGH']:
        log(f"  📢 Sending Slack notification...")
        try:
            slack.notify(analysis, notion_url)
            log(f"  ✅ Slack notification sent")
        except Exception as e:
            log(f"  ⚠️  Failed to send Slack notification: {e}")
            log(f"  Traceback: {traceback.format_exc()}")

    log(f"✅ Completed processing: {url}\n")


def process_file(file_info: dict, telegram, file_processor, triage, analyzer, notion, slack, config):
    """
    Process a file upload through the intelligence pipeline.

    Args:
        file_info: Dict with file_id, mime_type, caption, file_name
        telegram: TelegramHandler instance (for bot token)
        file_processor: FileProcessor instance
        triage: QuickTriage instance
        analyzer: ContentAnalyzer instance
        notion: NotionClient instance
        slack: SlackNotifier instance
        config: Configuration dict
    """
    file_name = file_info.get('file_name', 'unknown')
    log(f"\n📎 Processing file: {file_name}")

    # 1. Download file from Telegram
    log(f"  📥 Downloading from Telegram...")
    try:
        local_path, mime_type = file_processor.download_telegram_file(
            bot_token=telegram.bot_token,
            file_id=file_info['file_id']
        )
        log(f"  ✅ Downloaded to {local_path}")
    except Exception as e:
        log(f"  ❌ DOWNLOAD FAILED: {e}")
        log(f"  Traceback: {traceback.format_exc()}")
        return

    try:
        # 2. Extract content from file
        log(f"  📄 Extracting content ({mime_type})...")
        result = file_processor.process_file(
            file_path=local_path,
            mime_type=mime_type,
            user_caption=file_info.get('caption', '')
        )

        if result.get('error'):
            log(f"  ⚠️  Extraction warning: {result['error']}")

        content_text = result.get('content', '')
        log(f"  ✅ Extracted {len(content_text)} chars")

        if not content_text:
            log(f"  ⚠️  No content extracted from file")
            return

        # 3. Quick Triage
        if triage:
            log(f"  🎯 Running quick triage...")
            try:
                triage_result = triage.triage(
                    content=content_text,
                    url=f"file://{file_name}",
                    content_type=result.get('type', 'file')
                )

                if not triage_result.get('worth_deep_analysis', True):
                    log(f"  ⚪ Filtered: Score {triage_result.get('relevance_score', 0)}/10")
                    return

                log(f"  🟢 High value: Proceeding to deep analysis")

            except Exception as e:
                log(f"  ⚠️  Triage failed, proceeding: {e}")

        # 4. Deep Analysis
        log(f"  🤖 Running deep analysis...")
        content_data = {
            'content': content_text,
            'url': f"file://{file_name}",
            'author': 'uploaded',
            'type': result.get('type', 'file')
        }

        analysis = analyzer.analyze(content_data, config['BUILD_STAGE'])

        log(f"  ✅ Analysis complete:")
        log(f"     Title: {analysis.get('one_liner', 'N/A')[:50]}...")
        log(f"     Priority: {analysis.get('priority')}")

        # 5. Write to Notion
        log(f"  📝 Writing to Notion...")
        try:
            notion_url = notion.create_page(analysis)
            log(f"  ✅ Saved to Notion: {notion_url}")
        except Exception as e:
            log(f"  ❌ Failed to write to Notion: {e}")
            notion_url = "Error"

        # 6. Notify Slack if high priority
        if analysis.get('priority') in ['URGENT', 'HIGH']:
            log(f"  📢 Sending Slack notification...")
            try:
                slack.notify(analysis, notion_url)
                log(f"  ✅ Slack notification sent")
            except Exception as e:
                log(f"  ⚠️  Slack notification failed: {e}")

        log(f"✅ Completed processing: {file_name}\n")

    finally:
        # Always cleanup temp file
        file_processor.cleanup_file(local_path)


def main():
    """Main entry point for the intelligence system."""
    log("\n" + "="*60)
    log("🚀 ProFeed Intelligence System")
    log("="*60 + "\n")

    # 1. Load configuration
    log("📋 Loading configuration...")
    try:
        config = load_config()
        context_docs = get_context_files()
        log("✅ Configuration loaded successfully")
    except SystemExit as e:
        log(f"❌ Configuration validation failed: {e}")
        return
    except Exception as e:
        log(f"❌ Unexpected error loading config: {e}")
        log(f"Traceback: {traceback.format_exc()}")
        return

    # 2. Initialize modules
    log("\n🔧 Initializing modules...")
    try:
        telegram = TelegramHandler(
            bot_token=config['TELEGRAM_BOT_TOKEN'],
            chat_id=config['TELEGRAM_CHAT_ID']
        )
        log("✅ Telegram handler initialized")

        fetcher = ContentFetcher(
            twitter_bearer_token=config.get('TWITTER_BEARER_TOKEN')
        )
        log("✅ Content fetcher initialized")

        # Stage 1: Quick triage (Claude Haiku for cost optimization)
        triage = QuickTriage(
            api_key=config.get('ANTHROPIC_API_KEY') or config['LLM_API_KEY']
        )
        log("✅ Quick triage initialized (Stage 1)")

        # Stage 2: Deep analyzer (Claude Sonnet for comprehensive analysis)
        analyzer = ContentAnalyzer(
            provider=config['LLM_PROVIDER'],
            api_key=config['LLM_API_KEY'],
            context_docs=context_docs
        )
        log("✅ AI analyzer initialized (Stage 2)")

        # File processor for PDF, images, DOCX, audio
        file_processor = FileProcessor(
            anthropic_api_key=config.get('ANTHROPIC_API_KEY') or config['LLM_API_KEY'],
            openai_api_key=config.get('OPENAI_API_KEY')
        )
        log("✅ File processor initialized")

        notion = NotionClient(
            api_key=config['NOTION_API_KEY'],
            database_id=config['NOTION_DATABASE_ID']
        )
        log("✅ Notion client initialized")

        # Phase 2: Research Engine (HN + Twitter)
        research_engine = ResearchEngine(
            twitter_token=config.get('TWITTER_BEARER_TOKEN')
        )
        log("✅ Research engine initialized")

        # Phase 2: Slack Bot with slash commands (falls back to webhook if no bot credentials)
        slack = SlackBot(
            bot_token=config.get('SLACK_BOT_TOKEN'),
            app_token=config.get('SLACK_APP_TOKEN'),
            channel_id=config.get('SLACK_CHANNEL_ID'),
            webhook_url=config['SLACK_WEBHOOK_URL'],
            research_engine=research_engine
        )

        # Start Slack Bot Socket Mode if credentials available
        if slack.bot_mode:
            slack.start()
            log("✅ Slack bot started (Socket Mode with slash commands)")
        else:
            log("✅ Slack notifier initialized (webhook only)")

        # Initialize and start reanalyze handler for Notion-triggered re-analysis
        reanalyze = ReanalyzeHandler(
            notion_api_key=config['NOTION_API_KEY'],
            notion_database_id=config['NOTION_DATABASE_ID'],
            analyzer=analyzer,
            build_stage=config['BUILD_STAGE']
        )
        log("✅ Reanalyze handler initialized")

        # Start reanalyze polling in background thread (every 30 minutes)
        reanalyze_thread = threading.Thread(
            target=reanalyze.run_polling_loop,
            args=(1800,),  # Check every 30 minutes
            daemon=True
        )
        reanalyze_thread.start()
        log("✅ Reanalyze handler started (30 min polling)")

        # Start research cycle polling in background thread (every 30 minutes)
        def run_research_loop(engine, slack_bot, interval_seconds=1800):
            """Run research cycles periodically and send results to Slack."""
            log(f"🔬 Starting research cycle loop (interval: {interval_seconds}s)")
            while True:
                try:
                    # Run research cycle for all active questions
                    cycle_results = engine.run_research_cycle(max_per_source=5)

                    # Send new results to Slack
                    if cycle_results.get('new_results') and slack_bot.bot_mode:
                        for result in cycle_results['new_results']:
                            question = result.get('question', 'Unknown question')
                            slack_bot.send_research_results(question, [result])

                    time.sleep(interval_seconds)
                except Exception as e:
                    log(f"❌ Error in research cycle: {e}")
                    time.sleep(60)  # Back off on error

        research_thread = threading.Thread(
            target=run_research_loop,
            args=(research_engine, slack, 1800),  # Check every 30 minutes
            daemon=True
        )
        research_thread.start()
        log("✅ Research engine scheduler started (30 min cycles)")

    except Exception as e:
        log(f"\n❌ Failed to initialize modules: {e}")
        log(f"Traceback: {traceback.format_exc()}")
        sys.exit(1)

    # 3. Start health check server
    log(f"\n🏥 Starting health check server...")
    try:
        start_health_server()  # Uses PORT env var (Render) or defaults to 8080
        log("✅ Health check server started")
    except Exception as e:
        log(f"⚠️  Failed to start health server: {e}")
        log(f"Traceback: {traceback.format_exc()}")
        log(f"Continuing without health check endpoint...")

    # 4. Start main polling loop
    log(f"\n" + "="*60)
    log(f"🚀 System is running!")
    log(f"="*60)
    log(f"\n📊 Configuration:")
    log(f"   LLM Provider: {config['LLM_PROVIDER']}")
    log(f"   Build Stage: {config['BUILD_STAGE']}")
    log(f"   Polling Interval: {config['POLLING_INTERVAL']}s")
    log(f"   Chat ID: {config['TELEGRAM_CHAT_ID']}")
    log(f"\n💡 Send Twitter/X URLs to your Telegram bot to analyze them!")
    log(f"📝 Results will be saved to Notion automatically")
    log(f"🔔 HIGH/URGENT items will trigger Slack notifications")
    if slack.bot_mode:
        log(f"🤖 Slack slash commands available: /research, /trends")
    log(f"\n⏸️  Press Ctrl+C to stop\n")
    log("="*60 + "\n")

    # Update health check immediately
    update_last_poll()

    log("🔄 Entering main polling loop...")
    poll_count = 0

    while True:
        try:
            poll_count += 1
            log(f"📡 Poll #{poll_count}: Checking Telegram for new messages...")

            # Poll for new messages (returns tuple of urls and files)
            urls, files = telegram.poll_messages()

            if urls:
                log(f"✅ Found {len(urls)} URL(s) to process: {urls}")
            if files:
                log(f"📎 Found {len(files)} file(s) to process")
            if not urls and not files:
                log(f"⚪ No new content found")

            # Process each URL through two-stage analysis
            for url in urls:
                try:
                    process_url(url, fetcher, triage, analyzer, notion, slack, config)
                except Exception as e:
                    log(f"❌ Error processing {url}: {e}")
                    log(f"Traceback: {traceback.format_exc()}")
                    # Continue with next URL

            # Process each file through two-stage analysis
            for file_info in files:
                try:
                    process_file(file_info, telegram, file_processor, triage, analyzer, notion, slack, config)
                except Exception as e:
                    log(f"❌ Error processing file {file_info.get('file_name', 'unknown')}: {e}")
                    log(f"Traceback: {traceback.format_exc()}")
                    # Continue with next file

            # Process rate-limited URLs from retry queue
            retry_result = fetcher.process_retry_queue()

            # Process URLs ready for API retry
            if retry_result['ready']:
                log(f"🔄 Processing {len(retry_result['ready'])} URL(s) from retry queue (API retry)")
                for url in retry_result['ready']:
                    try:
                        process_url(url, fetcher, triage, analyzer, notion, slack, config)
                        # Remove from queue after successful processing
                        fetcher.remove_from_queue(url)
                    except Exception as e:
                        log(f"❌ Error processing retry URL {url}: {e}")
                        log(f"Traceback: {traceback.format_exc()}")
                        # URL stays in queue for next retry attempt

            # Process URLs that were successfully fetched via Playwright fallback
            if retry_result['fallback_results']:
                log(f"🎭 Processing {len(retry_result['fallback_results'])} URL(s) from Playwright fallback")
                for item in retry_result['fallback_results']:
                    try:
                        url = item['url']
                        content = item['result']
                        log(f"\n🔍 Processing fallback result: {url}")

                        content_text = content.get('content', '')
                        log(f"  ✅ Content from Playwright ({len(content_text)} chars)")

                        # Run triage
                        if triage:
                            log(f"  🎯 Running quick triage...")
                            triage_result = triage.triage(
                                content=content_text,
                                url=url,
                                content_type=content.get('type', 'unknown')
                            )
                            if not triage_result.get('worth_deep_analysis', True):
                                log(f"  ⚪ Filtered: Score {triage_result.get('relevance_score', 0)}/10")
                                continue
                            log(f"  🟢 High value ({triage_result.get('relevance_score', 0)}/10)")

                        # Deep analysis
                        log(f"  🤖 Running deep analysis...")
                        analysis = analyzer.analyze(content, config['BUILD_STAGE'])
                        log(f"  ✅ Analysis complete: {analysis.get('priority')} priority")

                        # Write to Notion
                        log(f"  📝 Writing to Notion...")
                        notion_url = notion.create_page(analysis)
                        log(f"  ✅ Saved to Notion")

                        # Slack notification if high priority
                        if analysis.get('priority') in ['URGENT', 'HIGH']:
                            slack.notify(analysis, notion_url)
                            log(f"  📢 Slack notification sent")

                    except Exception as e:
                        log(f"❌ Error processing fallback result {item.get('url', 'unknown')}: {e}")
                        log(f"Traceback: {traceback.format_exc()}")

            # Log abandoned URLs
            if retry_result['abandoned']:
                log(f"❌ {len(retry_result['abandoned'])} URL(s) abandoned after all retries")

            # Log queue status if there are items waiting
            queue_status = fetcher.get_queue_status()
            if queue_status['queued_count'] > 0:
                log(f"⏳ {queue_status['queued_count']} URL(s) still in retry queue")

            # Update health check timestamp after successful poll
            update_last_poll()

            # Sleep until next poll
            log(f"💤 Sleeping for {config['POLLING_INTERVAL']}s until next poll...\n")
            time.sleep(config['POLLING_INTERVAL'])

        except KeyboardInterrupt:
            log("\n⛔ Received shutdown signal (Ctrl+C)")
            print("\n" + "="*60, flush=True)
            print("⛔ Shutting down gracefully...", flush=True)
            print("="*60, flush=True)
            break

        except Exception as e:
            # Log error but don't crash
            log(f"❌ CRITICAL ERROR in main loop: {e}")
            log(f"Full traceback:\n{traceback.format_exc()}")
            log(f"Retrying in {config['POLLING_INTERVAL']}s...")
            time.sleep(config['POLLING_INTERVAL'])

    log("\n✅ System stopped.\n")


if __name__ == '__main__':
    main()
