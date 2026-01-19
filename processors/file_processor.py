"""
File processor for ProFeed Intelligence System.

Handles extraction of content from various file types:
- PDFs (PyPDF2)
- Images (Claude Vision OCR)
- Word documents (python-docx)
- Audio files (OpenAI Whisper)
"""

import os
import tempfile
import base64
from typing import Dict, Optional, Tuple
from pathlib import Path


class FileProcessor:
    """Process various file types and extract content for analysis."""

    # Supported MIME types and their handlers
    SUPPORTED_TYPES = {
        'application/pdf': 'pdf',
        'image/jpeg': 'image',
        'image/png': 'image',
        'image/webp': 'image',
        'image/gif': 'image',
        'application/vnd.openxmlformats-officedocument.wordprocessingml.document': 'docx',
        'application/msword': 'doc',
        'text/plain': 'text',
        'text/markdown': 'text',
        'audio/mpeg': 'audio',
        'audio/wav': 'audio',
        'audio/ogg': 'audio',
        'audio/mp4': 'audio',
        'audio/x-m4a': 'audio',
    }

    def __init__(self, anthropic_api_key: str, openai_api_key: Optional[str] = None):
        """
        Initialize file processor.

        Args:
            anthropic_api_key: Anthropic API key for Claude Vision
            openai_api_key: OpenAI API key for Whisper (optional, for audio)
        """
        self.anthropic_api_key = anthropic_api_key
        self.openai_api_key = openai_api_key

        # Lazy-load clients
        self._anthropic_client = None
        self._openai_client = None

        print("✅ File processor initialized")

    @property
    def anthropic_client(self):
        """Lazy-load Anthropic client."""
        if self._anthropic_client is None:
            from anthropic import Anthropic
            self._anthropic_client = Anthropic(api_key=self.anthropic_api_key)
        return self._anthropic_client

    @property
    def openai_client(self):
        """Lazy-load OpenAI client."""
        if self._openai_client is None and self.openai_api_key:
            from openai import OpenAI
            self._openai_client = OpenAI(api_key=self.openai_api_key)
        return self._openai_client

    def is_supported(self, mime_type: str) -> bool:
        """Check if a MIME type is supported."""
        return mime_type in self.SUPPORTED_TYPES

    def process_file(self, file_path: str, mime_type: str, user_caption: str = "") -> Dict:
        """
        Process a file and extract its content.

        Args:
            file_path: Path to the file
            mime_type: MIME type of the file
            user_caption: Optional caption from user

        Returns:
            Dict with 'content', 'type', 'source', and optional 'error'
        """
        if not self.is_supported(mime_type):
            return {
                'content': '',
                'type': 'unsupported',
                'source': file_path,
                'error': f"Unsupported file type: {mime_type}"
            }

        handler_type = self.SUPPORTED_TYPES[mime_type]

        try:
            if handler_type == 'pdf':
                content = self._extract_pdf(file_path)
            elif handler_type == 'image':
                content = self._extract_image(file_path, mime_type)
            elif handler_type == 'docx':
                content = self._extract_docx(file_path)
            elif handler_type == 'doc':
                content = self._extract_doc(file_path)
            elif handler_type == 'text':
                content = self._extract_text(file_path)
            elif handler_type == 'audio':
                content = self._transcribe_audio(file_path)
            else:
                content = ""

            # Combine with user caption if provided
            if user_caption:
                full_content = f"User notes: {user_caption}\n\n---\n\n{content}"
            else:
                full_content = content

            return {
                'content': full_content,
                'type': handler_type,
                'source': file_path,
                'mime_type': mime_type
            }

        except Exception as e:
            print(f"❌ Error processing file: {e}")
            return {
                'content': user_caption or '',
                'type': handler_type,
                'source': file_path,
                'error': str(e)
            }

    def _extract_pdf(self, file_path: str) -> str:
        """Extract text from PDF file."""
        try:
            from PyPDF2 import PdfReader
        except ImportError:
            return "[Error: PyPDF2 not installed. Run: pip install PyPDF2]"

        try:
            reader = PdfReader(file_path)
            text_parts = []

            for i, page in enumerate(reader.pages):
                page_text = page.extract_text()
                if page_text:
                    text_parts.append(f"[Page {i+1}]\n{page_text}")

            return "\n\n".join(text_parts)

        except Exception as e:
            return f"[Error extracting PDF: {e}]"

    def _extract_image(self, file_path: str, mime_type: str) -> str:
        """Extract text from image using Claude Vision."""
        try:
            # Read and encode image
            with open(file_path, 'rb') as f:
                image_data = base64.standard_b64encode(f.read()).decode('utf-8')

            # Map MIME type for Claude
            media_type = mime_type
            if media_type == 'image/jpg':
                media_type = 'image/jpeg'

            # Call Claude Vision
            response = self.anthropic_client.messages.create(
                model="claude-3-5-haiku-20241022",  # Use Haiku for speed
                max_tokens=2000,
                messages=[
                    {
                        "role": "user",
                        "content": [
                            {
                                "type": "image",
                                "source": {
                                    "type": "base64",
                                    "media_type": media_type,
                                    "data": image_data
                                }
                            },
                            {
                                "type": "text",
                                "text": """Extract and describe the content of this image.

If it contains text (screenshot, document, etc.):
- Extract all visible text
- Preserve formatting where possible

If it's a diagram, chart, or visual:
- Describe what it shows
- Extract any labels or data points

If it's a photo or illustration:
- Describe the subject matter
- Note any relevant text overlays

Provide a clean, structured output suitable for analysis."""
                            }
                        ]
                    }
                ]
            )

            return response.content[0].text

        except Exception as e:
            return f"[Error extracting image content: {e}]"

    def _extract_docx(self, file_path: str) -> str:
        """Extract text from Word document (.docx)."""
        try:
            from docx import Document
        except ImportError:
            return "[Error: python-docx not installed. Run: pip install python-docx]"

        try:
            doc = Document(file_path)
            paragraphs = [para.text for para in doc.paragraphs if para.text.strip()]
            return "\n\n".join(paragraphs)

        except Exception as e:
            return f"[Error extracting DOCX: {e}]"

    def _extract_doc(self, file_path: str) -> str:
        """Extract text from legacy Word document (.doc)."""
        # Legacy .doc format is harder to handle
        # For now, return a message suggesting conversion
        return "[Legacy .doc format detected. Please convert to .docx for best results. Some text may be extractable via alternative methods.]"

    def _extract_text(self, file_path: str) -> str:
        """Extract text from plain text or markdown file."""
        try:
            with open(file_path, 'r', encoding='utf-8') as f:
                return f.read()
        except UnicodeDecodeError:
            # Try with different encoding
            try:
                with open(file_path, 'r', encoding='latin-1') as f:
                    return f.read()
            except Exception as e:
                return f"[Error reading text file: {e}]"

    def _transcribe_audio(self, file_path: str) -> str:
        """Transcribe audio file using OpenAI Whisper."""
        if not self.openai_client:
            return "[Error: OpenAI API key not provided. Cannot transcribe audio.]"

        try:
            with open(file_path, 'rb') as audio_file:
                transcript = self.openai_client.audio.transcriptions.create(
                    model="whisper-1",
                    file=audio_file,
                    response_format="text"
                )

            return transcript

        except Exception as e:
            return f"[Error transcribing audio: {e}]"

    def download_telegram_file(self, bot_token: str, file_id: str) -> Tuple[str, str]:
        """
        Download a file from Telegram.

        Args:
            bot_token: Telegram bot token
            file_id: Telegram file ID

        Returns:
            Tuple of (local_file_path, mime_type)
        """
        import requests

        # Get file path from Telegram
        url = f"https://api.telegram.org/bot{bot_token}/getFile"
        response = requests.get(url, params={"file_id": file_id})
        response.raise_for_status()

        file_info = response.json()
        if not file_info.get('ok'):
            raise ValueError(f"Failed to get file info: {file_info}")

        file_path = file_info['result']['file_path']

        # Download the file
        download_url = f"https://api.telegram.org/file/bot{bot_token}/{file_path}"
        response = requests.get(download_url)
        response.raise_for_status()

        # Determine file extension from path
        extension = Path(file_path).suffix or '.bin'

        # Save to temp file
        with tempfile.NamedTemporaryFile(delete=False, suffix=extension) as tmp:
            tmp.write(response.content)
            local_path = tmp.name

        # Guess MIME type from extension
        mime_map = {
            '.pdf': 'application/pdf',
            '.jpg': 'image/jpeg',
            '.jpeg': 'image/jpeg',
            '.png': 'image/png',
            '.webp': 'image/webp',
            '.gif': 'image/gif',
            '.docx': 'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
            '.doc': 'application/msword',
            '.txt': 'text/plain',
            '.md': 'text/markdown',
            '.mp3': 'audio/mpeg',
            '.wav': 'audio/wav',
            '.ogg': 'audio/ogg',
            '.m4a': 'audio/x-m4a',
        }

        mime_type = mime_map.get(extension.lower(), 'application/octet-stream')

        return local_path, mime_type

    def cleanup_file(self, file_path: str):
        """Remove a temporary file."""
        try:
            if os.path.exists(file_path):
                os.remove(file_path)
                print(f"🗑️ Cleaned up temp file: {file_path}")
        except Exception as e:
            print(f"⚠️ Failed to cleanup file {file_path}: {e}")


if __name__ == '__main__':
    # Test file processor
    import os
    from dotenv import load_dotenv

    load_dotenv()

    anthropic_key = os.getenv('ANTHROPIC_API_KEY')
    openai_key = os.getenv('OPENAI_API_KEY')

    if not anthropic_key:
        print("❌ ANTHROPIC_API_KEY not found")
        exit(1)

    processor = FileProcessor(
        anthropic_api_key=anthropic_key,
        openai_api_key=openai_key
    )

    print("\nFile Processor Test")
    print("=" * 40)
    print(f"Supported types: {list(processor.SUPPORTED_TYPES.keys())}")

    # Test with a sample text file
    test_file = "/tmp/test_file.txt"
    with open(test_file, 'w') as f:
        f.write("This is a test file for the ProFeed Intelligence System.\n")
        f.write("It contains sample text for processing.")

    result = processor.process_file(test_file, 'text/plain', 'Test caption from user')
    print(f"\nTest result: {result}")

    processor.cleanup_file(test_file)
