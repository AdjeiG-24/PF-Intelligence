"""
Telegram bot handler for ProFeed Intelligence System.

Polls Telegram for new messages and extracts URLs and files.
Supports: URLs, documents (PDF, DOCX), photos, and audio files.
"""

import re
import time
from typing import List, Dict, Tuple, Optional


class TelegramHandler:
    """Handler for Telegram bot polling, URL extraction, and file handling."""

    def __init__(self, bot_token: str, chat_id: str):
        """
        Initialize Telegram handler.

        Args:
            bot_token: Telegram bot token from BotFather
            chat_id: Chat ID to monitor (your user ID)
        """
        self.bot_token = bot_token
        self.chat_id = chat_id
        self.last_update_id = 0  # Track last processed message
        self.processed_urls = set()  # Deduplicate URLs within session
        self.processed_files = set()  # Deduplicate file IDs within session

        print(f"✅ Telegram handler initialized for chat_id: {chat_id}")

    def poll_messages(self) -> Tuple[List[str], List[Dict]]:
        """
        Poll Telegram for new messages and extract URLs and files.

        Returns:
            Tuple of (urls, files) where:
            - urls: List of URL strings
            - files: List of file dicts with 'file_id', 'mime_type', 'caption', 'file_name'
        """
        urls = []
        files = []

        try:
            # Use synchronous polling with requests
            import requests

            # Get updates using getUpdates
            api_url = f"https://api.telegram.org/bot{self.bot_token}/getUpdates"
            params = {
                "offset": self.last_update_id + 1,
                "timeout": 30,
                "allowed_updates": ["message"]
            }

            response = requests.get(api_url, params=params, timeout=35)

            if response.status_code == 200:
                data = response.json()
                if data.get('ok'):
                    updates = data.get('result', [])

                    for update in updates:
                        # Update last_update_id
                        self.last_update_id = max(self.last_update_id, update['update_id'])

                        # Extract message
                        message = update.get('message', {})
                        chat_id = str(message.get('chat', {}).get('id', ''))

                        # Only process messages from the specified chat
                        if chat_id != self.chat_id:
                            continue

                        # Get caption (used for both URLs and files)
                        caption = message.get('caption', '')

                        # Check for document (PDF, DOCX, etc.)
                        document = message.get('document')
                        if document:
                            file_info = self._extract_file_info(document, caption, 'document')
                            if file_info and file_info['file_id'] not in self.processed_files:
                                files.append(file_info)
                                self.processed_files.add(file_info['file_id'])
                                print(f"📎 New document from Telegram: {file_info.get('file_name', 'unknown')}")

                        # Check for photo (take largest size)
                        photo = message.get('photo')
                        if photo:
                            # Photos come as array of sizes, take the largest
                            largest_photo = max(photo, key=lambda p: p.get('file_size', 0))
                            file_info = self._extract_file_info(largest_photo, caption, 'photo')
                            if file_info and file_info['file_id'] not in self.processed_files:
                                files.append(file_info)
                                self.processed_files.add(file_info['file_id'])
                                print(f"🖼️ New photo from Telegram")

                        # Check for audio/voice
                        audio = message.get('audio') or message.get('voice')
                        if audio:
                            file_info = self._extract_file_info(audio, caption, 'audio')
                            if file_info and file_info['file_id'] not in self.processed_files:
                                files.append(file_info)
                                self.processed_files.add(file_info['file_id'])
                                print(f"🎵 New audio from Telegram")

                        # Extract URLs from message text or caption
                        text = message.get('text', '') or caption
                        if text:
                            found_urls = self._extract_urls(text)
                            for url in found_urls:
                                if url not in self.processed_urls:
                                    urls.append(url)
                                    self.processed_urls.add(url)
                                    print(f"📥 New URL from Telegram: {url}")

                else:
                    print(f"⚠️  Telegram API error: {data.get('description')}")

            elif response.status_code == 429:
                # Rate limited
                retry_after = int(response.headers.get('Retry-After', 60))
                print(f"⚠️  Rate limited by Telegram, waiting {retry_after}s...")
                time.sleep(retry_after)

            else:
                print(f"⚠️  Telegram HTTP error: {response.status_code}")

        except Exception as e:
            print(f"❌ Error polling Telegram: {e}")

        return urls, files

    def _extract_file_info(self, file_obj: Dict, caption: str, file_type: str) -> Optional[Dict]:
        """
        Extract file information from Telegram file object.

        Args:
            file_obj: Telegram file object (document, photo, or audio)
            caption: Caption from message
            file_type: Type of file ('document', 'photo', 'audio')

        Returns:
            Dict with file info or None
        """
        if not file_obj:
            return None

        file_id = file_obj.get('file_id')
        if not file_id:
            return None

        # Determine MIME type
        mime_type = file_obj.get('mime_type', '')
        if not mime_type:
            # Guess from file type
            if file_type == 'photo':
                mime_type = 'image/jpeg'
            elif file_type == 'audio':
                mime_type = 'audio/mpeg'

        return {
            'file_id': file_id,
            'file_unique_id': file_obj.get('file_unique_id', ''),
            'file_name': file_obj.get('file_name', f'{file_type}_{file_id[:8]}'),
            'mime_type': mime_type,
            'file_size': file_obj.get('file_size', 0),
            'caption': caption,
            'type': file_type
        }

    def _extract_urls(self, text: str) -> List[str]:
        """
        Extract URLs from message text.

        Args:
            text: Message text

        Returns:
            List of URLs found
        """
        # Regex pattern for URLs
        url_pattern = r'https?://[^\s]+'
        urls = re.findall(url_pattern, text)

        # Return all URLs (multi-platform support: Twitter, TikTok, Instagram, articles, etc.)
        return urls

    def send_confirmation(self, message_id: int, status: str):
        """
        Send confirmation reaction to message.

        Args:
            message_id: ID of the message to react to
            status: "success" or "error"
        """
        # Note: Reactions require bot API support
        # For V1, we'll skip this feature
        # Can be implemented in V2 with proper bot setup
        pass


if __name__ == '__main__':
    # Test Telegram handler
    import os
    import sys
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    from config import load_config

    config = load_config()

    handler = TelegramHandler(
        bot_token=config['TELEGRAM_BOT_TOKEN'],
        chat_id=config['TELEGRAM_CHAT_ID']
    )

    print("\n🔄 Polling Telegram (press Ctrl+C to stop)...")
    print("📎 Send URLs, documents, photos, or audio files to test")
    try:
        while True:
            urls, files = handler.poll_messages()

            if urls:
                print(f"\n✅ Found {len(urls)} new URLs:")
                for url in urls:
                    print(f"  🔗 {url}")

            if files:
                print(f"\n✅ Found {len(files)} new files:")
                for f in files:
                    print(f"  📄 {f['file_name']} ({f['mime_type']})")
                    if f.get('caption'):
                        print(f"     Caption: {f['caption'][:50]}...")

            if not urls and not files:
                print(".", end="", flush=True)

            time.sleep(5)  # Poll every 5 seconds for testing

    except KeyboardInterrupt:
        print("\n\n⛔ Stopped polling")
