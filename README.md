# ProFeed Intelligence System

An AI-powered intelligence system that monitors external content (Twitter, TikTok, Instagram, articles) via Telegram, analyzes relevance to ProFeed using Claude or OpenAI, and stores insights in Notion with Slack notifications for high-priority items.

## 🎯 Overview

**Flow:**
1. Send URLs (Twitter, TikTok, Instagram, articles) to your Telegram bot
2. System automatically detects platform and fetches content
3. AI analyzes content using ProFeed's business + technical context
4. System stores structured analysis in Notion
5. System sends Slack notification for HIGH/URGENT priorities
6. Continuous polling loop (30s interval by default)

**Key Features:**
- ✅ Modular architecture (swap LLM providers easily)
- ✅ Offline-first design (no cloud storage dependencies)
- ✅ Graceful error handling (retry logic, no crashes)
- ✅ Health check endpoint for monitoring (UptimeRobot compatible)
- ✅ Comprehensive logging for debugging
- ✅ **Multi-platform support** (Twitter, TikTok, Instagram, articles)

---

## 🌐 Multi-Platform Support

The intelligence system automatically detects and fetches content from multiple platforms:

| Platform | Detection | Service Used | Cost | Rate Limits |
|----------|-----------|--------------|------|-------------|
| **Twitter/X** | `twitter.com`, `x.com` | Twitter API or Playwright scraping | Free (1,500/mo) or $0 | API: 1,500 tweets/mo<br>Scraping: ~100 req/day before blocks |
| **TikTok** | `tiktok.com` | TikWM API | Free | Unknown (generous) |
| **Instagram** | `instagram.com/p/`, `/reel/` | InflactAPI | Free | 50 requests/day |
| **Articles/Blogs** | All other URLs | Jina AI Reader | Free | Unknown (generous) |

**Supported content types:**
- Twitter: Tweets, threads, replies, quote tweets
- TikTok: Video captions/descriptions
- Instagram: Photos, videos, carousels (captions)
- Generic: Articles (TechCrunch, Medium, YouTube, Reddit, etc.)

**How it works:**
1. Send any supported URL to your Telegram bot
2. System automatically detects the platform
3. Fetches content using the appropriate free API
4. AI analyzes the content with your business context
5. Results saved to Notion automatically

**Example URLs you can send:**
```
https://twitter.com/elonmusk/status/1234567890
https://www.tiktok.com/@username/video/1234567890
https://www.instagram.com/p/ABC123xyz/
https://techcrunch.com/2026/01/14/some-article/
```

**Logging:** The system logs which service is being used:
- `📱 Detected TikTok URL, using TikWM API...`
- `📸 Detected Instagram URL, using InflactAPI...`
- `📄 Generic URL, using Jina AI Reader...`
- `✅ Content fetched from [service] (XXX characters)`

**Error handling:** All platforms handle common errors gracefully:
- Content deleted/private → Clear error message
- Rate limits (429) → Retry with backoff (3 attempts)
- Network errors → Exponential backoff
- Service down → Logs error and continues

**No additional configuration required!** All APIs work out of the box without API keys (except Twitter, which is optional).

---

## 📋 Prerequisites

You'll need accounts and API keys for the following services:

1. **LLM Provider (choose one):**
   - [Anthropic Claude](https://console.anthropic.com/) - Recommended for best analysis
   - [OpenAI](https://platform.openai.com/) - Alternative option

2. **[Telegram](https://telegram.org/):**
   - Create a bot via [@BotFather](https://t.me/botfather)
   - Get your user Chat ID (instructions below)

3. **[Notion](https://www.notion.so/):**
   - Create an integration
   - Create a database with specific properties (instructions below)

4. **[Slack](https://slack.com/):**
   - Create an incoming webhook

5. **[Twitter API](https://developer.twitter.com/)** (optional but recommended):
   - Bearer token for reliable tweet fetching via API
   - Free tier: 1,500 tweets/month
   - **Optional:** System falls back to web scraping if no token provided (less reliable)

---

## 🚀 Setup Instructions

### Step 1: Clone Repository

```bash
# Navigate to the profeed project root
cd profeed

# The intelligence-system directory is already created
cd intelligence-system
```

### Step 2: Create Virtual Environment

```bash
# Create virtual environment
python3 -m venv venv

# Activate it
# On macOS/Linux:
source venv/bin/activate

# On Windows:
# venv\Scripts\activate
```

### Step 3: Install Dependencies

```bash
pip install -r requirements.txt
```

### Step 4: Set Up Telegram Bot

1. **Create Bot:**
   - Open Telegram and search for [@BotFather](https://t.me/botfather)
   - Send `/newbot` and follow instructions
   - Save the **bot token** (looks like `1234567890:ABCdefGHIjklMNOpqrsTUVwxyz`)

2. **Get Your Chat ID:**
   - Send a message to your bot
   - Visit: `https://api.telegram.org/bot<YOUR_BOT_TOKEN>/getUpdates`
   - Find your `chat.id` in the JSON response
   - Save this **chat ID** (looks like `123456789`)

### Step 5: Create Notion Integration & Database

1. **Create Integration:**
   - Go to [https://www.notion.so/my-integrations](https://www.notion.so/my-integrations)
   - Click "New integration"
   - Name it "ProFeed Intelligence"
   - Copy the **Internal Integration Token**

2. **Create Database:**
   - Create a new page in Notion
   - Add a database (full page)
   - Name it "Intelligence Feed"

3. **Add These Properties:**
   | Property Name | Type | Options |
   |--------------|------|---------|
   | Content Title | Title | - |
   | Source URL | URL | - |
   | Date Added | Date | - |
   | Content Type | Select | Technical, Marketing, Business, Design, Security, Product |
   | Stage Relevance | Select | NOW, NEXT, FUTURE, ARCHIVED |
   | Priority | Select | 🚨 URGENT, 🔴 HIGH, 🟡 MEDIUM, 🔵 LOW |
   | Status | Select | New, Reviewed, Actioned, Dismissed |
   | Category | Multi-select | Onboarding, Pricing, Distribution, Security, Design, Product, Testing, etc. |
   | Summary | Text | - |
   | Gap Analysis | Text | - |
   | Recommendation | Text | - |
   | Full Content | Text | - |
   | Next Steps | Text | - |

4. **Connect Integration:**
   - Click "..." menu in top-right of database
   - Select "Connections"
   - Add your "ProFeed Intelligence" integration

5. **Get Database ID:**
   - Copy database URL: `https://notion.so/workspace/abc123?v=def456`
   - Database ID is the part after the last `/` and before `?`: `abc123`

### Step 6: Create Slack Webhook

1. Go to [https://api.slack.com/messaging/webhooks](https://api.slack.com/messaging/webhooks)
2. Click "Create your Slack app"
3. Choose "From scratch"
4. Name it "ProFeed Intelligence"
5. Select your workspace
6. Go to "Incoming Webhooks" and activate it
7. Click "Add New Webhook to Workspace"
8. Choose the channel for notifications
9. Copy the **Webhook URL** (looks like `https://hooks.slack.com/services/...`)

### Step 7: Configure Environment Variables

```bash
# Copy the example file
cp .env.example .env

# Edit .env file with your actual values
nano .env
```

Fill in your actual values:

```bash
# LLM Provider
LLM_PROVIDER=anthropic  # or "openai"
ANTHROPIC_API_KEY=sk-ant-...

# Notion
NOTION_API_KEY=secret_...
NOTION_DATABASE_ID=abc123...

# Telegram
TELEGRAM_BOT_TOKEN=1234567890:ABCdef...
TELEGRAM_CHAT_ID=123456789

# Slack
SLACK_WEBHOOK_URL=https://hooks.slack.com/services/...

# Optional: Twitter API
TWITTER_BEARER_TOKEN=AAAA...

# System Configuration (optional, has defaults)
BUILD_STAGE=Marketing/Distribution
POLLING_INTERVAL=30

# Note: Health check server automatically uses PORT env var (set by Render)
# or defaults to 8080 for local development
```

### Step 8: Add Business Context Document

The system needs a business context file at `../docs/business-context.md`:

```bash
# From intelligence-system directory
cd ../docs
nano business-context.md
```

Add your business context (user will provide this separately).

---

## 🧪 Local Development

### Test Individual Modules

```bash
# Test configuration loading
python config.py

# Test Telegram handler
python telegram_handler.py

# Test content fetcher (requires Twitter API token)
python content_fetcher.py

# Test analyzer (requires LLM API key + context docs)
python analyzer.py

# Test Notion client
python profeed_notion.py

# Test Slack notifier
python slack_notifier.py

# Test health server
python health_server.py
```

### Run the System Locally

```bash
# Make sure virtual environment is activated
source venv/bin/activate

# Run the system
python main.py
```

You should see:
```
🚀 ProFeed Intelligence System
================================================================

📋 Loading configuration...
✅ Configuration loaded successfully
✅ Loaded technical context (xxxxx chars)
⚠️  Business context file not found (will use placeholder)

🔧 Initializing modules...
✅ Telegram handler initialized for chat_id: 123456789
✅ Initialized anthropic analyzer with model: claude-sonnet-4-5
✅ Notion client initialized
✅ Slack notifier initialized

🏥 Starting health check server...
🏥 Health check server started on port 8080
   Access at: http://localhost:8080/health

================================================================
🚀 System is running!
================================================================

📊 Configuration:
   LLM Provider: anthropic
   Build Stage: Marketing/Distribution
   Polling Interval: 30s
   Chat ID: 123456789

💡 Send Twitter/X URLs to your Telegram bot to analyze them!
📝 Results will be saved to Notion automatically
🔔 HIGH/URGENT items will trigger Slack notifications

⏸️  Press Ctrl+C to stop

================================================================
```

### Test the System

1. Send a Twitter/X URL to your Telegram bot
2. Watch the console for processing logs
3. Check Notion for the new entry
4. Check Slack if it was HIGH/URGENT priority

---

## 🌐 Deployment to Render.com

### Step 1: Prepare for Deployment

```bash
# Make sure all files are committed
git add intelligence-system/
git commit -m "Add ProFeed intelligence system"
git push origin main
```

### Step 2: Create Render Service

1. Go to [https://dashboard.render.com/](https://dashboard.render.com/)
2. Click "New +" → "Background Worker"
3. Connect your GitHub repository
4. Configure:
   - **Name**: `profeed-intelligence`
   - **Region**: Choose closest to you
   - **Branch**: `main`
   - **Root Directory**: `intelligence-system`
   - **Runtime**: `Python 3`
   - **Build Command** (choose one):
     - **Option 1 (Recommended):** `bash build.sh`
     - **Option 2 (Simple):** `pip install -r requirements.txt && playwright install chromium`
     - **Option 3 (Full deps):** `pip install -r requirements.txt && playwright install --with-deps chromium`
   - **Start Command**: `python main.py`

   **Build Command Notes:**
   - **Option 1 (build.sh):** Most robust - includes fallback logic if Playwright installation fails
   - **Option 2:** Installs Chromium only (works in most containerized environments)
   - **Option 3:** Tries to install system dependencies (may fail on Render without sudo)
   - **If Playwright fails:** System will still work for TikTok, Instagram, and generic URLs
   - Chromium installation adds ~150MB to build size

### Step 3: Set Environment Variables

In Render dashboard, add all environment variables from your `.env` file:

- `LLM_PROVIDER`
- `ANTHROPIC_API_KEY` (mark as secret)
- `NOTION_API_KEY` (mark as secret)
- `NOTION_DATABASE_ID`
- `TELEGRAM_BOT_TOKEN` (mark as secret)
- `TELEGRAM_CHAT_ID`
- `SLACK_WEBHOOK_URL` (mark as secret)
- `TWITTER_BEARER_TOKEN` (optional, mark as secret)
- `BUILD_STAGE`
- `POLLING_INTERVAL`

**Note:** No need to set `PORT` - Render automatically sets this to 10000 for web services.

### Step 4: Deploy

1. Click "Create Background Worker"
2. Render will build and deploy automatically
3. Monitor logs to ensure it starts successfully

### Step 5: Set Up UptimeRobot Monitoring

1. Go to [https://uptimerobot.com/](https://uptimerobot.com/)
2. Add new monitor:
   - **Monitor Type**: HTTP(s)
   - **Friendly Name**: ProFeed Intelligence
   - **URL**: `https://profeed-intelligence.onrender.com/health`
   - **Monitoring Interval**: 5 minutes
3. Configure alerts (email, Slack, etc.)

The health endpoint returns:
- **200 OK** if system is healthy (polled within last 2 minutes)
- **503 Service Unavailable** if polling loop is stale or crashed

---

## 📊 Usage

### Analyzing Content

1. Find a Twitter/X URL you want to analyze
2. Send it to your Telegram bot
3. Wait 30-60 seconds for processing
4. Check Notion for the analysis
5. HIGH/URGENT items will trigger Slack notifications

### Analysis Output

The system provides structured analysis with:
- **Content Type**: Technical, Marketing, Business, Design, Security, Product
- **Summary**: 2-3 sentences explaining the content
- **Context Match**: How it maps to ProFeed's current features
- **Relevance**: HIGH/MEDIUM/LOW based on signal prioritization
- **Stage**: NOW/NEXT/FUTURE/ARCHIVED based on roadmap alignment
- **Gap Analysis**: What's missing in ProFeed
- **Recommendation**: Specific actionable steps
- **Priority**: URGENT/HIGH/MEDIUM/LOW
- **Next Steps**: Bulleted action items
- **Categories**: Auto-extracted tags

### Monitoring

- **Logs**: Check Render dashboard logs for processing activity
- **Health**: Monitor `/health` endpoint with UptimeRobot
- **Notion**: Review new entries in Intelligence Feed database
- **Slack**: Get notified of HIGH/URGENT items

---

## 🏗️ Architecture

### Modules

| Module | Purpose | Dependencies |
|--------|---------|--------------|
| `config.py` | Environment variable loading & validation | python-dotenv |
| `telegram_handler.py` | Poll Telegram for URLs | python-telegram-bot, requests |
| `content_fetcher.py` | Fetch Twitter/X content | requests |
| `analyzer.py` | AI analysis with Claude/OpenAI | anthropic or openai |
| `profeed_notion.py` | Write to Notion database | notion-client |
| `slack_notifier.py` | Send Slack notifications | requests |
| `health_server.py` | Health check HTTP endpoint | flask |
| `main.py` | Orchestration & polling loop | all above |

### Data Flow

```
Telegram Bot → URL Extraction
    ↓
Twitter/X API → Content Fetch
    ↓
Claude/OpenAI → AI Analysis (with ProFeed context)
    ↓
Notion API → Store Results
    ↓
Slack Webhook → Notify (if HIGH/URGENT)
```

---

## 🔮 Future Extensions (V2+)

### Video Transcription
- Add video detection in `content_fetcher.py`
- Integrate with Whisper API or AssemblyAI
- Update analysis prompt for video content

### Additional Platforms
- TikTok URL support
- Instagram URL support
- YouTube URL support
- Generic article/blog support

### Custom Analysis Prompts
- User-configurable analysis framework
- Per-category analysis templates
- Prompt A/B testing

### Analytics Dashboard
- Track metrics over time
- Visualize relevance distribution
- Export reports

---

## 🐛 Troubleshooting

### Configuration Errors

**Error:** `ANTHROPIC_API_KEY is required`
- **Solution:** Add your API key to `.env` file

**Error:** `Technical context file not found`
- **Solution:** Ensure `docs/intelligence/ProFeed_Context_For_Intelligence.md` exists

### Render Build Failures

**Error:** `Installation process exited with code: 1` or Playwright installation fails

**Common Causes:**
1. `playwright install --with-deps chromium` failing (requires sudo for system deps)
2. Insufficient memory/disk space during build
3. Network timeouts downloading Chromium

**Solutions (try in order):**

1. **Use build.sh script (Recommended):**
   - Build Command: `bash build.sh`
   - This script has built-in fallback logic

2. **Simplify Playwright installation:**
   - Build Command: `pip install -r requirements.txt && playwright install chromium`
   - Remove `--with-deps` flag (often fails in containers)

3. **Upgrade Render plan:**
   - Free tier (512MB RAM) may fail during Chromium install
   - Upgrade to Starter ($7/mo, 2GB RAM) for reliable builds

4. **Skip Playwright entirely:**
   - Build Command: `pip install -r requirements.txt`
   - System will work for TikTok, Instagram, generic URLs
   - Twitter/X will return "Chromium not installed" error (gracefully handled)

5. **Check build logs:**
   - Look for "playwright install" step
   - Check for "Download failed" or "Out of memory" messages
   - Verify all Python dependencies installed successfully

**Verification:**
- After deploy, check logs for: `✅ System is running!`
- Send a TikTok/Instagram URL to test (doesn't need Playwright)
- Twitter URLs will fail until Playwright is fixed

### Telegram Issues

**Error:** `No URLs found`
- **Solution:** Verify `TELEGRAM_CHAT_ID` matches your user ID
- **Solution:** Send URLs directly (not forwarded messages)

### Multi-Platform Fetch Failures

**Twitter/X:**
- **Note:** `TWITTER_BEARER_TOKEN` is optional. System falls back to Playwright scraping.
- **Error:** `Playwright Chromium not installed` → Build command missing Playwright installation
  - **Solution (Render):** Update build command to: `pip install -r requirements.txt && playwright install --with-deps chromium`
  - **Solution (Local):** Run `playwright install --with-deps chromium` in your virtual environment
  - **Note:** This error allows TikTok, Instagram, and generic URLs to continue working (only affects Twitter scraping)
- **Error:** `Unable to extract tweet content` → Tweet may be deleted/private
- **Error:** `Page load timeout` → X.com blocking or slow network. Retry usually works.
- **Recommended:** Add `TWITTER_BEARER_TOKEN` for 100% reliability (1,500 free tweets/month at [developer.twitter.com](https://developer.twitter.com/))

**TikTok:**
- **Service:** TikWM API (free, no key required)
- **Error:** `TikWM API error` → Video may be deleted or private
- **Error:** `TikWM API rate limited` → Wait a few minutes and retry
- **Note:** Only extracts captions/descriptions, not video transcripts (coming in V2)

**Instagram:**
- **Service:** InflactAPI (free, 50 requests/day)
- **Error:** `Instagram post not found (404)` → Post deleted or private account
- **Error:** `InflactAPI rate limited` → Hit daily limit (50 requests), wait 24 hours
- **Note:** Private posts cannot be accessed without login

**Generic URLs (Articles/Blogs):**
- **Service:** Jina AI Reader (free, no key required)
- **Error:** `URL not found (404)` → Page doesn't exist or requires login
- **Error:** `Jina AI rate limited` → Wait a few minutes and retry
- **Works great for:** TechCrunch, Medium, YouTube, Reddit, blogs, news articles

**Common Issues Across All Platforms:**
- Network errors → Automatic retry with exponential backoff (3 attempts)
- Rate limits → System logs and returns error, no crash
- Invalid URLs → Clear error message returned

### Notion Errors

**Error:** `Database not found`
- **Solution:** Verify `NOTION_DATABASE_ID` is correct
- **Solution:** Ensure integration is connected to database

**Error:** `Property not found`
- **Solution:** Verify all required properties exist in database
- **Solution:** Check property names match exactly (case-sensitive)

### Analysis Failures

**Error:** `JSON parse error`
- **Solution:** Check LLM API limits/quotas
- **Solution:** Verify API key is valid

---

## 📝 License

Proprietary & Confidential. All rights reserved.

---

## 🤝 Support

For issues or questions:
1. Check troubleshooting section above
2. Review Render logs for error messages
3. Test individual modules locally
4. Contact system administrator

---

**Built for ProFeed** | Version 1.0 | January 2026
