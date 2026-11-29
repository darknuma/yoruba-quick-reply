import tempfile
import unittest

import telegram_bridge as tb


def update(chat_id, text, message_id=1, kind="private", name="Adé"):
    return {"update_id": message_id, "message": {
        "message_id": message_id, "text": text,
        "chat": {"id": chat_id, "type": kind}, "from": {"first_name": name}}}


class AcceptTest(unittest.TestCase):
    def test_locks_to_first_private_chat(self):
        s = tb.State()
        self.assertFalse(s.accept(update(9, "hi", kind="group")))
        self.assertIsNone(s.chat_id)
        self.assertFalse(s.accept(update(5, "/start")))
        self.assertEqual(s.chat_id, 5)
        self.assertIsNone(s.latest)
        self.assertTrue(s.accept(update(5, " Ìgbà wo? ", 2)))
        self.assertFalse(s.accept(update(6, "stranger", 3)))
        self.assertEqual(s.latest, {"id": 2, "text": "Ìgbà wo?", "from": "Adé"})

    def test_fixed_chat_and_non_text(self):
        s = tb.State(7)
        self.assertFalse(s.accept(update(5, "hi")))
        self.assertFalse(s.accept({"update_id": 1, "message": {"message_id": 1, "chat": {"id": 7}}}))
        self.assertTrue(s.accept(update(7, "e kaabo", 4)))


class SendTest(unittest.TestCase):
    def setUp(self):
        self.calls = []
        self.original = tb.call
        tb.call = lambda token, method, payload, timeout=30: self.calls.append(payload) or {"message_id": 99}

    def tearDown(self):
        tb.call = self.original

    def test_sends_once_per_message_to_locked_chat(self):
        s = tb.State(7)
        self.assertEqual(tb.send("t", s, "Màá fi report náà ránṣẹ́ lọ́la.", 4)["message_id"], 99)
        self.assertTrue(tb.send("t", s, "Màá fi report náà ránṣẹ́ lọ́la.", 4)["duplicate"])
        self.assertEqual(len(self.calls), 1)
        self.assertEqual(self.calls[0]["chat_id"], 7)
        self.assertEqual(self.calls[0]["reply_parameters"]["message_id"], 4)

    def test_edited_draft_cannot_reuse_success(self):
        s = tb.State(7)
        tb.send("t", s, "first", 4)
        with self.assertRaisesRegex(ValueError, "different draft"):
            tb.send("t", s, "edited", 4)
        self.assertEqual(len(self.calls), 1)

    def test_unknown_delivery_blocks_retry_after_restart(self):
        def lose_response(*args):
            raise TimeoutError()
        with tempfile.TemporaryDirectory() as folder:
            ledger = folder + "/replies.db"
            first = tb.State(7, ledger)
            tb.call = lose_response
            with self.assertRaises(tb.TelegramError):
                tb.send("t", first, "draft", 4)
            first.db.close()
            second = tb.State(7, ledger)
            with self.assertRaisesRegex(ValueError, "unconfirmed"):
                tb.send("t", second, "draft", 4)
            second.db.close()

    def test_needs_a_chat(self):
        with self.assertRaises(ValueError):
            tb.send("t", tb.State(), "hi", None)


if __name__ == "__main__":
    unittest.main()
