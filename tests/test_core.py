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

    def test_persian_and_arabic_digits(self):
        self.assertEqual(main.parse_int("۳۰"), 30)
        self.assertEqual(main.parse_int("١٢٣"), 123)
        self.assertEqual(main.parse_int("invalid"), None)

    def test_month_duration_is_deterministic(self):
        day = 24 * 60 * 60
        self.assertEqual(main.add_months(1000, 2), 1000 + 60 * day)

    def test_queue_add_remove_pop_and_clear(self):
        chat_id = -100123
        first, pos = main.queue_add(chat_id, 10, "user", "file-1", "Track 1", 180)
        second, pos2 = main.queue_add(chat_id, 11, "user2", "file-2", "Track 2", 200)
        self.assertEqual((pos, pos2), (1, 2))
        self.assertEqual([row["id"] for row in main.queue_rows(chat_id)], [first, second])
        self.assertTrue(main.queue_remove(chat_id, 2))
        popped = main.queue_pop(chat_id)
        self.assertEqual(popped["id"], first)
        self.assertEqual(main.queue_clear(chat_id), 0)
        self.assertEqual(main.queue_rows(chat_id), [])

    def test_favorites_are_private_and_deduplicated(self):
        self.assertTrue(main.favorite_add(7, "file-a", "Song A", 90))
        self.assertFalse(main.favorite_add(7, "file-a", "Song A", 90))
        self.assertTrue(main.favorite_add(8, "file-a", "Song A", 90))
        self.assertEqual(len(main.favorite_rows(7)), 1)
        self.assertEqual(len(main.favorite_rows(8)), 1)
        self.assertEqual(main.favorite_get(7, 1)["title"], "Song A")
        self.assertIsNone(main.favorite_get(7, 2))

    def test_playlists_are_user_scoped_and_reject_duplicate_tracks(self):
        first = main.playlist_create(21, "Road Trip")
        second = main.playlist_create(22, "Road Trip")
        self.assertIsNotNone(first)
        self.assertIsNotNone(second)
        self.assertNotEqual(first["id"], second["id"])
        self.assertTrue(main.playlist_add_track(first["id"], "audio-1", "Track", 120))
        self.assertFalse(main.playlist_add_track(first["id"], "audio-1", "Track", 120))
        self.assertEqual(len(main.playlist_tracks(first["id"])), 1)
        self.assertEqual(len(main.playlist_tracks(second["id"])), 0)
        self.assertEqual(main.playlist_get(21, "Road Trip")["id"], first["id"])

    def test_settings_are_persistent(self):
        main.set_setting("plan_prices_text", "پلن آزمایشی")
        self.assertEqual(main.get_setting("plan_prices_text"), "پلن آزمایشی")
        self.assertEqual(main.get_setting("missing", "default"), "default")

    def test_subscription_expiry_only_counts_active_future_rows(self):
        now = 2_000_000_000
        with main.db() as con:
            con.execute(
                "INSERT INTO subscriptions(user_id,starts_at,expires_at,plan_months,status,granted_by) "
                "VALUES(?,?,?,?,?,?)",
                (42, now - 100, now + 500, 0, "active", 1),
            )
        old_time = main.time.time
        try:
            main.time.time = lambda: now
            self.assertEqual(main.vip_expiry(42), now + 500)
            self.assertTrue(main.has_vip(42))
        finally:
            main.time.time = old_time


if __name__ == "__main__":
    unittest.main()
