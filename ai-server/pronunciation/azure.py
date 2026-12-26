"""Azure AI Speech pronunciation assessment over its REST API.

The REST API is used instead of the Python SDK: it needs no extra package, and
the SDK hung without an error on the development PC.

What Azure gives for Mandarin (zh-CN): an overall pronunciation score, and for
every syllable its time in the recording and an accuracy score (0-100). It does
*not* report wrong tones: a guǒ said with tone 1 still scored 94. That is why
the tones are checked separately, from the pitch (see tones.py).

The key is read from the environment or from ai-server/.env (never committed).
"""

import base64
import json
import os
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from xml.sax.saxutils import escape

ENV_FILE = Path(__file__).resolve().parent.parent / ".env"
URL = (
    "https://{region}.stt.speech.microsoft.com/speech/recognition/conversation/"
    "cognitiveservices/v1?language=zh-CN&format=detailed"
)
TTS_URL = "https://{region}.tts.speech.microsoft.com/cognitiveservices/v1"
VOICE = "zh-CN-XiaoxiaoNeural"


class AzureError(RuntimeError):
    """Azure could not be reached or refused the request."""


@dataclass(frozen=True)
class AzureAssessor:
    key: str
    region: str
    timeout: float = 30.0

    @classmethod
    def from_env(cls, env_file: Path = ENV_FILE) -> "AzureAssessor | None":
        """Read SPEECH_KEY and SPEECH_REGION; None if no key is set."""
        from dotenv import load_dotenv

        load_dotenv(env_file)  # does not override variables that are already set
        key = os.environ.get("SPEECH_KEY", "").strip()
        region = os.environ.get("SPEECH_REGION", "").strip()
        if not key or not region:
            return None
        return cls(key, region)

    def assess(self, wav: bytes, reference_text: str) -> dict:
        """Send 16 kHz mono WAV audio and the expected text; return Azure's JSON."""
        config = {
            "ReferenceText": reference_text,
            "GradingSystem": "HundredMark",
            "Granularity": "Phoneme",
            "Dimension": "Comprehensive",
            "EnableMiscue": True,  # report missing and extra words
        }
        encoded = base64.b64encode(json.dumps(config, ensure_ascii=False).encode())
        answer = self._post(
            URL.format(region=self.region),
            wav,
            {
                "Content-Type": "audio/wav; codecs=audio/pcm; samplerate=16000",
                "Accept": "application/json",
                "Pronunciation-Assessment": encoded.decode("ascii"),
            },
        )
        return json.loads(answer)

    def speak(self, text: str, phonemes: str | None = None) -> bytes:
        """A native voice saying `text`, as 16 kHz mono WAV (the "listen" button).

        `phonemes` sets the tones, e.g. "lao 3 shi 4" to hear a wrong tone."""
        inner = escape(text)
        if phonemes:
            inner = (
                f'<phoneme alphabet="sapi" ph="{escape(phonemes)}">{inner}</phoneme>'
            )
        ssml = (
            '<speak version="1.0" xmlns="http://www.w3.org/2001/10/synthesis" '
            f'xml:lang="zh-CN"><voice name="{VOICE}">{inner}</voice></speak>'
        )
        return self._post(
            TTS_URL.format(region=self.region),
            ssml.encode("utf-8"),
            {
                "Content-Type": "application/ssml+xml",
                "X-Microsoft-OutputFormat": "riff-16khz-16bit-mono-pcm",
                "User-Agent": "hanziday-ai",
            },
        )

    def _post(self, url: str, data: bytes, headers: dict) -> bytes:
        request = urllib.request.Request(
            url,
            data=data,
            method="POST",
            headers={"Ocp-Apim-Subscription-Key": self.key, **headers},
        )
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                return response.read()
        except urllib.error.HTTPError as error:
            raise AzureError(f"Azure answered HTTP {error.code}.") from error
        except (urllib.error.URLError, TimeoutError) as error:
            raise AzureError("Could not reach Azure Speech.") from error
