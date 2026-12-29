"""One bounded push-to-talk turn. Only reviewed final text enters the guide."""
from typing import Protocol

RATE = 16000
LIMIT = 12
MAX_BYTES = RATE * 2 * LIMIT


class Transcriber(Protocol):
    def transcribe(self, pcm: bytes) -> str:
        """Decode mono signed 16-bit little-endian PCM at RATE."""


class VoiceError(ValueError):
    pass


def transcript(text):
    if not isinstance(text, str) or not text.isprintable():
        raise VoiceError("Invalid transcript · try again")
    text = " ".join(text.split())
    if not text:
        raise VoiceError("No speech detected")
    if len(text) > 96:
        raise VoiceError("Use a shorter command")
    return text


class Turn:
    def __init__(self):
        self.audio = bytearray()
        self.phase = "recording"

    def cancel(self):
        self.audio.clear()
        self.phase = "closed"

    def append(self, chunk, gap=False):
        if self.phase != "recording":
            return
        if gap or len(chunk) % 2 or len(self.audio) + len(chunk) > MAX_BYTES:
            self.cancel()
            raise VoiceError("Audio interrupted · try again")
        self.audio.extend(chunk)

    def release(self):
        if self.phase != "recording":
            raise VoiceError("Recording ended")
        if len(self.audio) < RATE // 2:
            self.cancel()
            raise VoiceError("Hold to speak a little longer")
        self.phase = "decoding"
        data = bytes(self.audio)
        self.audio.clear()
        return data

    def finish(self, text):
        if self.phase != "decoding":
            return None
        self.cancel()
        return transcript(text)
