#!/bin/bash
set -e  # Exit on error

echo "📦 Installing Python dependencies..."
pip install -r requirements.txt

echo "🌐 Installing Playwright Chromium..."
# On Render.com, --with-deps tries to use `su` which fails
# Install browser only (without system deps) - Render has most deps pre-installed
# Set PLAYWRIGHT_BROWSERS_PATH to ensure browsers go to a writable location
export PLAYWRIGHT_BROWSERS_PATH=/opt/render/.cache/ms-playwright

playwright install chromium || {
    echo "⚠️  Playwright browser installation failed"
    echo "⚠️  Twitter/X scraping fallback will not work"
    echo "⚠️  Use Twitter API (TWITTER_BEARER_TOKEN) for reliable tweet fetching"
    echo "✅ Continuing build (other features will work)..."
}

echo "✅ Build complete"
