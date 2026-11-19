import io
import logging
import unittest

from app_logs import ConsoleLog, TeeStream


class ConsoleCaptureTests(unittest.TestCase):
    def test_stream_keeps_console_output_and_logging(self) -> None:
        console = io.StringIO()
        log = ConsoleLog()
        stream = TeeStream(console, log)

        print("message", file=stream)
        handler = logging.StreamHandler(stream)
        handler.emit(logging.LogRecord("test", logging.WARNING, "", 0, "warning", (), None))

        self.assertEqual(console.getvalue(), "message\nwarning\n")
        self.assertEqual(log.snapshot(), console.getvalue())

    def test_history_is_bounded_even_for_large_writes(self) -> None:
        console = io.StringIO()
        log = ConsoleLog(max_chars=5)
        stream = TeeStream(console, log)

        stream.write("1234")
        stream.write("567890")

        self.assertEqual(console.getvalue(), "1234567890")
        self.assertEqual(log.snapshot(), "67890")


if __name__ == "__main__":
    unittest.main()
