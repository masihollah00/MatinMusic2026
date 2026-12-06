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


    def test_new_playlist_and_order_tables_exist(self):
        with main.db() as con:
            tables = {row["name"] for row in con.execute(
                "SELECT name FROM sqlite_master WHERE type='table'")}
        self.assertTrue({"playlists", "playlist_tracks", "request_history", "vip_orders"}.issubset(tables))

    def test_playlist_tracks_are_removed_with_playlist(self):
        with main.db() as con:
            con.execute("INSERT INTO playlists(user_id,name,created_at) VALUES(?,?,?)", (91, "Mix", 1))
            playlist_id = con.execute("SELECT id FROM playlists WHERE user_id=91").fetchone()["id"]
            con.execute("INSERT INTO playlist_tracks(playlist_id,file_id,title,created_at) VALUES(?,?,?,?)",
                        (playlist_id, "audio-file", "Song", 1))
            con.execute("DELETE FROM playlists WHERE id=?", (playlist_id,))
            remaining = con.execute("SELECT COUNT(*) n FROM playlist_tracks WHERE playlist_id=?",
                                    (playlist_id,)).fetchone()["n"]
        self.assertEqual(remaining, 0)

    def test_group_request_history_isolated_by_chat(self):
        with main.db() as con:
            con.executemany(
                "INSERT INTO request_history(chat_id,user_id,title,created_at) VALUES(?,?,?,?)",
                [(-100, 1, "Song A", 100), (-100, 1, "Song B", 101),
                 (-100, 2, "Song C", 102), (-200, 3, "Song D", 103)])
            rows = con.execute(
                "SELECT user_id,COUNT(*) total FROM request_history WHERE chat_id=? "
                "GROUP BY user_id ORDER BY total DESC", (-100,)).fetchall()
        self.assertEqual([(row["user_id"], row["total"]) for row in rows], [(1, 2), (2, 1)])

    def test_vip_order_status_is_persisted(self):
        with main.db() as con:
            cur = con.execute(
                "INSERT INTO vip_orders(user_id,plan_months,amount_toman,status,created_at) VALUES(?,?,?,?,?)",
                (123, 3, 210000, "pending", 1))
            row = con.execute("SELECT status,amount_toman FROM vip_orders WHERE id=?",
                              (cur.lastrowid,)).fetchone()
        self.assertEqual((row["status"], row["amount_toman"]), ("pending", 210000))


    def test_owner_plan_prices_are_persisted_and_formatted(self):
        self.assertEqual(main.plan_prices(), {1: 70000, 2: 140000, 3: 210000, 6: 420000, 12: 840000})
        main.set_setting("plan_price_1", "99000")
        prices = main.plan_prices()
        self.assertEqual(prices[1], 99000)
        self.assertIn("\n", main.format_plan_prices(prices))


if __name__ == "__main__":
    unittest.main()
