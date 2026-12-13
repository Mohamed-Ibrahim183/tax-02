"""Backward-compatible import path for the ASR module.

v1.0 shipped a stub here; the real implementation (local faster-whisper or the OpenAI-compatible
Whisper API) now lives in app/asr.py and is re-exported so existing imports keep working.
"""
from .asr import (ASRError, ASRNotConfigured, SETUP_HINT, SUPPORTED_EXTENSIONS, is_enabled, provider, status,  # noqa: F401
                  transcribe, transcribe_detailed)
