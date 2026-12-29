import unittest

from voice import MAX_BYTES, RATE, Turn, VoiceError, transcript


class VoiceTurns(unittest.TestCase):
    def test_review_once(self):
        turn = Turn()
        self.assertIsNone(turn.finish("premature"))
        turn.append(bytes(RATE))
        self.assertEqual(len(turn.release()), RATE)
        self.assertFalse(turn.audio)
        turn.append(bytes(RATE))
        self.assertEqual(turn.finish(" find  it again "), "find it again")
        self.assertIsNone(turn.finish("stop"))
        self.assertFalse(turn.audio)

    def test_cancel_before_and_after_release(self):
        for released in (True, False):
            turn = Turn()
            turn.append(bytes(RATE))
            if released:
                turn.release()
            turn.cancel()
            turn.cancel()
            self.assertIsNone(turn.finish("late"))
            self.assertFalse(turn.audio)
            with self.assertRaises(VoiceError):
                turn.release()

    def test_limits(self):
        for chunk, gap in ((b'x', False), (b'xx', True), (bytes(MAX_BYTES), False)):
            turn = Turn()
            turn.append(bytes(RATE))
            with self.assertRaises(VoiceError):
                turn.append(chunk, gap)
            self.assertEqual(turn.phase, "closed")
            self.assertFalse(turn.audio)
        turn = Turn()
        turn.append(bytes(MAX_BYTES))
        self.assertEqual(len(turn.release()), MAX_BYTES)

    def test_short_gesture(self):
        turn = Turn()
        turn.append(bytes(120))
        with self.assertRaises(VoiceError):
            turn.release()
        self.assertFalse(turn.audio)

    def test_reject_unusable_commands(self):
        for value in ("", "  ", None, "A"*97, "okay\nstop", "a\x00", "\u202e"):
            with self.assertRaises(VoiceError):
                transcript(value)
