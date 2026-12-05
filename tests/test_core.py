import os
import tempfile
import unittest
from pathlib import Path

import main


class CoreTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.previous_db = main.DB_PATH
        main.DB_PATH = Path(self.temp.name) / "test.sqlite3"
        main.init_db()

    def tearDown(self):
        main.DB_PATH = self.previous_db
        self.temp.cleanup()

    def test_persian_digit_conversion(self):
        self.assertEqual(main.digits("۳۰"), 30)
        self.assertEqual(main.digits("١٢٣"), 123)

    def test_queue_table_persists_items(self):
        with main.db() as con:
            con.execute(
                "INSERT INTO queue(chat_id,requester_id,requester_name,file_id,title,duration,created_at) VALUES(?,?,?,?,?,?,?)",
                (-1001, 7, "tester", "file-1", "Track", 90, 1),
            )
            row = con.execute("SELECT title FROM queue WHERE chat_id=?", (-1001,)).fetchone()
        self.assertEqual(row["title"], "Track")

    def test_favorites_are_user_scoped(self):
        with main.db() as con:
            con.execute("INSERT INTO favorites(user_id,file_id,title,duration,created_at) VALUES(?,?,?,?,?)",
                        (7, "f1", "Song", 90, 1))
            self.assertEqual(con.execute("SELECT COUNT(*) n FROM favorites WHERE user_id=7").fetchone()["n"], 1)
            self.assertEqual(con.execute("SELECT COUNT(*) n FROM favorites WHERE user_id=8").fetchone()["n"], 0)

    def test_subscription_expiry_query(self):
        now = 2_000_000_000
        with main.db() as con:
            con.execute("INSERT INTO subscriptions(user_id,starts_at,expires_at,plan_months,status,granted_by,duration_days) VALUES(?,?,?,?,?,?,?)",
                        (42, now-10, now+500, 0, "active", 1, 1))
        old_time = main.time.time
        try:
            main.time.time = lambda: now
            self.assertEqual(main.expiry(42), now+500)
        finally:
            main.time.time = old_time

    def test_only_bot_token_is_required_by_runtime(self):
        self.assertIn("BOT_TOKEN", Path(main.__file__).read_text(encoding="utf-8"))
        self.assertFalse(any(name in Path(main.__file__).read_text(encoding="utf-8")
                             for name in ("API_ID", "API_HASH", "PLAYER_SESSION_STRING")))


if __name__ == "__main__":
    unittest.main()
