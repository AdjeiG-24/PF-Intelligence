#!/usr/bin/env python3
"""
Notion Database Schema Diagnostic Script

This script verifies your Notion database has all required columns
and tests creating a sample entry.

Run: python test_notion.py
"""

import os
import sys
from datetime import datetime

# Add parent directory to path for imports
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from config import load_config

try:
    from notion_client import Client
except ImportError:
    print("❌ notion-client not installed. Run: pip install notion-client")
    sys.exit(1)


# Required columns and their expected types
# These MUST match outputs/profeed_notion.py exactly
REQUIRED_COLUMNS = {
    # Core fields
    "Content Title": "title",
    "Source URL": "url",
    "Date Added": "date",
    "Content Type": "select",
    "Stage Relevance": "select",
    "Priority": "select",
    "Status": "select",
    "Category": "multi_select",

    # NEW analysis fields (these are likely missing)
    "Why It Matters": "rich_text",
    "Key Insight": "rich_text",
    "Action": "rich_text",
    "Full Context": "rich_text",

    # Legacy fields
    "Summary": "rich_text",
    "Gap Analysis": "rich_text",
    "Recommendation": "rich_text",
    "Full Content": "rich_text",
    "Next Steps": "rich_text",

    # Re-analysis fields
    "Re-analyze": "checkbox",
    "Re-analysis Count": "number",
    "Last Re-analyzed": "date",
    "User Feedback": "rich_text",
}


def get_database_schema(client: Client, database_id: str) -> dict:
    """Fetch the database schema from Notion."""
    try:
        response = client.databases.retrieve(database_id=database_id)
        return response.get("properties", {})
    except Exception as e:
        print(f"❌ Failed to retrieve database: {e}")
        return {}


def analyze_schema(properties: dict) -> tuple:
    """Compare actual schema against required columns."""
    existing = {}
    for name, prop in properties.items():
        existing[name] = prop.get("type", "unknown")

    missing = []
    type_mismatch = []

    for col_name, expected_type in REQUIRED_COLUMNS.items():
        if col_name not in existing:
            missing.append((col_name, expected_type))
        elif existing[col_name] != expected_type:
            type_mismatch.append((col_name, expected_type, existing[col_name]))

    extra = []
    for name, prop_type in existing.items():
        if name not in REQUIRED_COLUMNS:
            extra.append((name, prop_type))

    return missing, type_mismatch, extra, existing


def test_create_page(client: Client, database_id: str) -> bool:
    """Test creating a page with all required properties."""
    print("\n" + "="*60)
    print("TESTING PAGE CREATION")
    print("="*60)

    test_properties = {
        "Content Title": {
            "title": [{"text": {"content": "[TEST] Schema Verification Entry"}}]
        },
        "Source URL": {"url": "https://test.example.com/schema-check"},
        "Date Added": {"date": {"start": datetime.now().isoformat()}},
        "Content Type": {"select": {"name": "Testing"}},
        "Stage Relevance": {"select": {"name": "NOW"}},
        "Priority": {"select": {"name": "🟡 MEDIUM"}},
        "Status": {"select": {"name": "New"}},
        "Category": {"multi_select": [{"name": "Testing"}]},

        # New fields - these will fail if columns don't exist
        "Why It Matters": {
            "rich_text": [{"text": {"content": "Test value for Why It Matters column"}}]
        },
        "Key Insight": {
            "rich_text": [{"text": {"content": "Test value for Key Insight column"}}]
        },
        "Action": {
            "rich_text": [{"text": {"content": "Test value for Action column"}}]
        },
        "Full Context": {
            "rich_text": [{"text": {"content": "Test value for Full Context column"}}]
        },

        # Legacy fields
        "Summary": {
            "rich_text": [{"text": {"content": "Test summary content"}}]
        },
        "Gap Analysis": {
            "rich_text": [{"text": {"content": "Test gap analysis"}}]
        },
        "Recommendation": {
            "rich_text": [{"text": {"content": "Test recommendation"}}]
        },
        "Full Content": {
            "rich_text": [{"text": {"content": "Test full content"}}]
        },
        "Next Steps": {
            "rich_text": [{"text": {"content": "• Test step 1\n• Test step 2"}}]
        },
    }

    try:
        print("\n📤 Attempting to create test page...")
        response = client.pages.create(
            parent={"database_id": database_id},
            properties=test_properties
        )
        page_url = response.get("url", "Unknown")
        page_id = response.get("id", "Unknown")
        print(f"✅ SUCCESS! Test page created")
        print(f"   Page ID: {page_id}")
        print(f"   URL: {page_url}")
        print(f"\n⚠️  Remember to delete this test entry from Notion!")
        return True

    except Exception as e:
        error_msg = str(e)
        print(f"❌ FAILED to create page")
        print(f"\nError details:")
        print(f"   {error_msg}")

        # Parse common errors
        if "is not a property that exists" in error_msg:
            # Extract the missing property name
            import re
            match = re.search(r"(\w[\w\s]*) is not a property", error_msg)
            if match:
                missing_prop = match.group(1)
                print(f"\n🔧 FIX REQUIRED:")
                print(f"   Add column '{missing_prop}' to your Notion database")
                print(f"   Type: {REQUIRED_COLUMNS.get(missing_prop, 'rich_text (Text)')}")

        return False


def main():
    print("="*60)
    print("NOTION DATABASE SCHEMA DIAGNOSTIC")
    print("="*60)
    print(f"Time: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")

    # Load config
    try:
        config = load_config()
    except Exception as e:
        print(f"❌ Failed to load config: {e}")
        print("   Make sure .env file exists with NOTION_API_KEY and NOTION_DATABASE_ID")
        sys.exit(1)

    api_key = config.get("NOTION_API_KEY")
    database_id = config.get("NOTION_DATABASE_ID")

    if not api_key:
        print("❌ NOTION_API_KEY not found in config")
        sys.exit(1)

    if not database_id:
        print("❌ NOTION_DATABASE_ID not found in config")
        sys.exit(1)

    print(f"\nDatabase ID: {database_id[:8]}...{database_id[-4:]}")

    # Initialize client
    client = Client(auth=api_key)
    print("✅ Notion client initialized")

    # Get schema
    print("\n" + "="*60)
    print("FETCHING DATABASE SCHEMA")
    print("="*60)

    properties = get_database_schema(client, database_id)

    if not properties:
        print("❌ Could not fetch database schema")
        print("   Check that:")
        print("   1. NOTION_DATABASE_ID is correct")
        print("   2. Notion integration has access to the database")
        sys.exit(1)

    print(f"\n📊 Found {len(properties)} columns in database:")

    # Analyze schema
    missing, type_mismatch, extra, existing = analyze_schema(properties)

    # Print existing columns
    print("\n" + "-"*40)
    print("EXISTING COLUMNS:")
    print("-"*40)
    for name, prop_type in sorted(existing.items()):
        required = "✓" if name in REQUIRED_COLUMNS else " "
        print(f"  [{required}] {name}: {prop_type}")

    # Print missing columns
    if missing:
        print("\n" + "-"*40)
        print("❌ MISSING COLUMNS (MUST ADD):")
        print("-"*40)
        for name, expected_type in missing:
            notion_type = {
                "rich_text": "Text",
                "checkbox": "Checkbox",
                "number": "Number",
                "date": "Date",
                "select": "Select",
                "multi_select": "Multi-select",
                "url": "URL",
                "title": "Title"
            }.get(expected_type, expected_type)
            print(f"  ⚠️  {name} (type: {notion_type})")
    else:
        print("\n✅ All required columns exist!")

    # Print type mismatches
    if type_mismatch:
        print("\n" + "-"*40)
        print("⚠️  TYPE MISMATCHES:")
        print("-"*40)
        for name, expected, actual in type_mismatch:
            print(f"  {name}: expected {expected}, got {actual}")

    # Print extra columns
    if extra:
        print("\n" + "-"*40)
        print("ℹ️  EXTRA COLUMNS (not used by code):")
        print("-"*40)
        for name, prop_type in extra:
            print(f"  {name}: {prop_type}")

    # Summary
    print("\n" + "="*60)
    print("SUMMARY")
    print("="*60)

    if missing:
        print(f"\n🚨 ACTION REQUIRED: Add {len(missing)} missing column(s):")
        print("\n   In Notion, open your database and add:")
        for name, expected_type in missing:
            notion_type = {
                "rich_text": "Text",
                "checkbox": "Checkbox",
                "number": "Number",
                "date": "Date",
                "select": "Select",
                "multi_select": "Multi-select"
            }.get(expected_type, "Text")
            print(f"   - \"{name}\" as {notion_type}")

        print("\n   After adding columns, run this script again to verify.")
    else:
        # Test page creation
        test_create_page(client, database_id)

    print("\n" + "="*60)
    print("DIAGNOSTIC COMPLETE")
    print("="*60)


if __name__ == "__main__":
    main()
