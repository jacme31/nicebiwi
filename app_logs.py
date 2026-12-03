"""Keep a bounded copy of Python's console output for the interface."""

from __future__ import annotations

import io
import sys
import threading
from typing import TextIO


class ConsoleLog:
    def __init__(self, max_chars: int = 200_000) -> None:
        self._max_chars = max_chars
        self._text = ""
        self._lock = threading.Lock()

    def append(self, text: str) -> None:
        with self._lock:
            self._text = (self._text + text)[-self._max_chars:]

    def snapshot(self) -> str:
        with self._lock:
            return self._text


class TeeStream(io.TextIOBase):
    def __init__(self, stream: TextIO, log: ConsoleLog) -> None:
        self._stream = stream
        self._log = log

    def write(self, text: str) -> int:
        try:
            written = self._stream.write(text)
        except UnicodeEncodeError:
            # On Windows with charmap encoding, replace unencodable characters
            encoding = self._stream.encoding or 'utf-8'
            encoded = text.encode(encoding, errors='replace')
            self._stream.write(encoded.decode(encoding, errors='replace'))
            written = len(text)
        self._log.append(text[:written])
        return written

    def flush(self) -> None:
        self._stream.flush()

    def isatty(self) -> bool:
        return self._stream.isatty()

    def fileno(self) -> int:
        return self._stream.fileno()

    @property
    def encoding(self) -> str | None:
        return self._stream.encoding

    @property
    def errors(self) -> str | None:
        return self._stream.errors


console_log = ConsoleLog()
_installed = False


def install_console_capture() -> None:
    global _installed
    if not _installed:
        sys.stdout = TeeStream(sys.stdout, console_log)
        sys.stderr = TeeStream(sys.stderr, console_log)
        _installed = True
