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
        source = Path(main.__file__).read_text(encoding="utf-8")
        self.assertIn("BOT_TOKEN", source)
        self.assertIn("from voice_player import VoicePlayer", source)
        self.assertIn("async def voice_post_init", source)
        self.assertIn("VOICE_SESSION_STRING", Path(main.voice_player.__class__.__module__.replace(".", "/") + ".py").read_text(encoding="utf-8") if False else Path("voice_player.py").read_text(encoding="utf-8"))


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


    def test_group_settings_and_skip_vote_tables_exist(self):
        with main.db() as con:
            tables = {row["name"] for row in con.execute(
                "SELECT name FROM sqlite_master WHERE type='table'")}
        self.assertTrue({"group_settings", "skip_votes"}.issubset(tables))

    def test_group_request_limit_is_saved_per_group(self):
        with main.db() as con:
            con.execute(
                "INSERT INTO group_settings(chat_id,max_requests,window_seconds,updated_by,updated_at) VALUES(?,?,?,?,?)",
                (-100, 5, 600, 1, 100))
            con.execute(
                "INSERT INTO group_settings(chat_id,max_requests,window_seconds,updated_by,updated_at) VALUES(?,?,?,?,?)",
                (-200, 2, 600, 2, 100))
            limits = [row["max_requests"] for row in con.execute(
                "SELECT max_requests FROM group_settings ORDER BY chat_id")]
        self.assertEqual(limits, [2, 5])

    def test_each_member_can_vote_only_once_per_queue_item(self):
        with main.db() as con:
            con.execute(
                "INSERT INTO skip_votes(chat_id,queue_id,user_id,created_at) VALUES(?,?,?,?)",
                (-100, 77, 11, 100))
            con.execute(
                "INSERT OR IGNORE INTO skip_votes(chat_id,queue_id,user_id,created_at) VALUES(?,?,?,?)",
                (-100, 77, 11, 101))
            con.execute(
                "INSERT INTO skip_votes(chat_id,queue_id,user_id,created_at) VALUES(?,?,?,?)",
                (-100, 77, 22, 102))
            total = con.execute(
                "SELECT COUNT(*) n FROM skip_votes WHERE chat_id=? AND queue_id=?",
                (-100, 77)).fetchone()["n"]
        self.assertEqual(total, 2)

    def test_skip_votes_are_scoped_to_chat_and_queue(self):
        with main.db() as con:
            con.executemany(
                "INSERT INTO skip_votes(chat_id,queue_id,user_id,created_at) VALUES(?,?,?,?)",
                [(-100, 77, 11, 100), (-100, 78, 11, 101), (-200, 77, 11, 102)])
            counts = [row["n"] for row in con.execute(
                "SELECT COUNT(*) n FROM skip_votes GROUP BY chat_id,queue_id ORDER BY chat_id,queue_id")]
        self.assertEqual(counts, [1, 1, 1])


    def test_playlist_rename_and_track_removal(self):
        with main.db() as con:
            con.execute("INSERT INTO playlists(user_id,name,created_at) VALUES(?,?,?)",
                        (77, "OldMix", 1))
            playlist_id = con.execute(
                "SELECT id FROM playlists WHERE user_id=77 AND name='OldMix'").fetchone()["id"]
            con.executemany(
                "INSERT INTO playlist_tracks(playlist_id,file_id,title,created_at) VALUES(?,?,?,?)",
                [(playlist_id, "a1", "First", 1), (playlist_id, "a2", "Second", 2)])
            con.execute("UPDATE playlists SET name=? WHERE id=?", ("NewMix", playlist_id))
            second = con.execute(
                "SELECT id FROM playlist_tracks WHERE playlist_id=? ORDER BY id LIMIT 1 OFFSET 1",
                (playlist_id,)).fetchone()
            con.execute("DELETE FROM playlist_tracks WHERE id=?", (second["id"],))
            names = con.execute("SELECT name FROM playlists WHERE id=?", (playlist_id,)).fetchone()
            tracks = con.execute(
                "SELECT title FROM playlist_tracks WHERE playlist_id=? ORDER BY id",
                (playlist_id,)).fetchall()
        self.assertEqual(names["name"], "NewMix")
        self.assertEqual([row["title"] for row in tracks], ["First"])


    def test_database_connections_close_after_each_context(self):
        with main.db() as con:
            self.assertEqual(con.execute("PRAGMA foreign_keys").fetchone()[0], 1)
            self.assertEqual(con.execute("PRAGMA busy_timeout").fetchone()[0], 30000)
        with self.assertRaises(main.sqlite3.ProgrammingError):
            con.execute("SELECT 1")

    def test_database_integrity_check_passes_after_schema_creation(self):
        with main.db() as con:
            result = con.execute("PRAGMA quick_check").fetchone()[0]
        self.assertEqual(result, "ok")


    def test_queue_rejects_duplicate_active_file_per_group(self):
        with main.db() as con:
            con.execute(
                "INSERT INTO queue(chat_id,requester_id,requester_name,file_id,title,duration,created_at) VALUES(?,?,?,?,?,?,?)",
                (-1001, 7, "tester", "same-file", "Track", 90, 1),
            )
            with self.assertRaises(main.sqlite3.IntegrityError):
                con.execute(
                    "INSERT INTO queue(chat_id,requester_id,requester_name,file_id,title,duration,created_at) VALUES(?,?,?,?,?,?,?)",
                    (-1001, 8, "another", "same-file", "Track copy", 90, 2),
                )

    def test_database_backup_is_valid_and_restorable(self):
        with main.db() as con:
            con.execute("INSERT INTO users(user_id,username,first_name,joined_at) VALUES(?,?,?,?)",
                        (991, "backup_user", "Backup User", 123))
        backup = main.create_database_backup()
        self.assertTrue(backup.exists())
        restored = main.sqlite3.connect(str(backup))
        try:
            self.assertEqual(restored.execute("PRAGMA quick_check").fetchone()[0], "ok")
            self.assertEqual(restored.execute("SELECT username FROM users WHERE user_id=991").fetchone()[0],
                             "backup_user")
        finally:
            restored.close()
            backup.unlink()
            backup.parent.rmdir()


if __name__ == "__main__":
    unittest.main()
