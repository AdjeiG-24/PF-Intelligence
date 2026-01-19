"""
Configuration loader and validator for ProFeed Intelligence System.

This module loads environment variables and validates required configuration
before the system starts. It follows the fail-fast principle.
"""

import os
import sys
from pathlib import Path
from dotenv import load_dotenv

# Load environment variables from .env file
load_dotenv()


def load_config():
    """
    Load and validate all required environment variables.

    Returns:
        dict: Configuration dictionary with all settings

    Raises:
        SystemExit: If required environment variables are missing
    """
    config = {}
    errors = []

    # LLM Provider Configuration
    config['LLM_PROVIDER'] = os.getenv('LLM_PROVIDER', 'anthropic').lower()

    if config['LLM_PROVIDER'] not in ['anthropic', 'openai']:
        errors.append("LLM_PROVIDER must be either 'anthropic' or 'openai'")

    # LLM API Keys
    if config['LLM_PROVIDER'] == 'anthropic':
        config['ANTHROPIC_API_KEY'] = os.getenv('ANTHROPIC_API_KEY')
        if not config['ANTHROPIC_API_KEY']:
            errors.append("ANTHROPIC_API_KEY is required when LLM_PROVIDER='anthropic'")
        config['LLM_API_KEY'] = config['ANTHROPIC_API_KEY']
    else:  # openai
        config['OPENAI_API_KEY'] = os.getenv('OPENAI_API_KEY')
        if not config['OPENAI_API_KEY']:
            errors.append("OPENAI_API_KEY is required when LLM_PROVIDER='openai'")
        config['LLM_API_KEY'] = config['OPENAI_API_KEY']

    # Notion Configuration
    config['NOTION_API_KEY'] = os.getenv('NOTION_API_KEY')
    config['NOTION_DATABASE_ID'] = os.getenv('NOTION_DATABASE_ID')

    if not config['NOTION_API_KEY']:
        errors.append("NOTION_API_KEY is required")
    if not config['NOTION_DATABASE_ID']:
        errors.append("NOTION_DATABASE_ID is required")

    # Telegram Configuration
    config['TELEGRAM_BOT_TOKEN'] = os.getenv('TELEGRAM_BOT_TOKEN')
    config['TELEGRAM_CHAT_ID'] = os.getenv('TELEGRAM_CHAT_ID')

    if not config['TELEGRAM_BOT_TOKEN']:
        errors.append("TELEGRAM_BOT_TOKEN is required")
    if not config['TELEGRAM_CHAT_ID']:
        errors.append("TELEGRAM_CHAT_ID is required")

    # Slack Configuration (webhook for notifications - required)
    config['SLACK_WEBHOOK_URL'] = os.getenv('SLACK_WEBHOOK_URL')

    if not config['SLACK_WEBHOOK_URL']:
        errors.append("SLACK_WEBHOOK_URL is required")

    # Slack Bot Configuration (Phase 2 - optional, for slash commands)
    # If not set, system falls back to webhook-only mode
    config['SLACK_BOT_TOKEN'] = os.getenv('SLACK_BOT_TOKEN')  # xoxb-xxx
    config['SLACK_APP_TOKEN'] = os.getenv('SLACK_APP_TOKEN')  # xapp-xxx
    config['SLACK_CHANNEL_ID'] = os.getenv('SLACK_CHANNEL_ID')  # C0123456789

    # Optional: Twitter API (for research engine)
    config['TWITTER_BEARER_TOKEN'] = os.getenv('TWITTER_BEARER_TOKEN')

    # System Configuration
    config['BUILD_STAGE'] = os.getenv('BUILD_STAGE', 'Marketing/Distribution')
    config['POLLING_INTERVAL'] = int(os.getenv('POLLING_INTERVAL', '30'))
    config['HEALTH_CHECK_PORT'] = int(os.getenv('HEALTH_CHECK_PORT', '8080'))

    # If there are errors, print them and exit
    if errors:
        print("❌ Configuration Error: Missing required environment variables:\n")
        for error in errors:
            print(f"  - {error}")
        print("\nPlease set these environment variables in your .env file")
        print("See .env.example for template")
        sys.exit(1)

    print("✅ Configuration loaded successfully")
    return config


def get_context_files():
    """
    Load ProFeed context documents for AI analysis.

    Returns:
        dict: Dictionary with 'technical' and 'business' context strings

    Raises:
        SystemExit: If context files are missing
    """
    # Get the path to the docs directory (relative to this script)
    script_dir = Path(__file__).parent
    project_root = script_dir.parent

    # Path to context documents
    technical_context_path = project_root / 'docs' / 'intelligence' / 'ProFeed_Context_For_Intelligence.md'
    business_context_path = project_root / 'docs' / 'business-context.md'

    context = {}
    errors = []

    # Load technical context
    if technical_context_path.exists():
        with open(technical_context_path, 'r', encoding='utf-8') as f:
            context['technical'] = f.read()
        print(f"✅ Loaded technical context ({len(context['technical'])} chars)")
    else:
        errors.append(f"Technical context file not found: {technical_context_path}")

    # Load business context
    if business_context_path.exists():
        with open(business_context_path, 'r', encoding='utf-8') as f:
            context['business'] = f.read()
        print(f"✅ Loaded business context ({len(context['business'])} chars)")
    else:
        errors.append(f"Business context file not found: {business_context_path}")
        # For now, we'll continue without business context if it doesn't exist
        # User will provide it separately
        context['business'] = "Business context will be provided separately."
        print(f"⚠️  Business context file not found (will use placeholder)")

    # If technical context is missing, that's a fatal error
    if 'technical' not in context:
        print("❌ Configuration Error: Required context files missing:\n")
        for error in errors:
            print(f"  - {error}")
        sys.exit(1)

    return context


if __name__ == '__main__':
    # Test configuration loading
    print("Testing configuration...")
    config = load_config()
    print("\nConfiguration:")
    for key, value in config.items():
        if 'KEY' in key or 'TOKEN' in key:
            # Mask sensitive values
            print(f"  {key}: {'*' * 10}")
        else:
            print(f"  {key}: {value}")

    print("\nLoading context files...")
    context_docs = get_context_files()
    print(f"\nContext docs loaded:")
    print(f"  Technical: {len(context_docs['technical'])} chars")
    print(f"  Business: {len(context_docs['business'])} chars")
