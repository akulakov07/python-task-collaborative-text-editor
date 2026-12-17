import unittest
from queue import Queue

from common.document import Document
from server.room import Room


class RoomTests(unittest.TestCase):
    def setUp(self):
        self.owner_queue = Queue()
        self.member_queue = Queue()

        self.room = Room(
            "room1", "owner", "ABC", self.owner_queue
        )
        self.created = self.owner_queue.get_nowait()

    def join_member(self):
        self.room.join("member", self.member_queue)
        return self.member_queue.get_nowait()

    def test_create_room(self):
        self.assertEqual(self.room.id, "room1")
        self.assertEqual(self.room.owner_id, "owner")
        self.assertFalse(self.room.is_closed)

        self.assertEqual(self.created, {
            "type": "CREATED",
            "room_id": "room1",
            "client_id": "owner",
            "snapshot": Document.from_text("ABC").to_snapshot(),
        })

    def test_join_room(self):
        joined = self.join_member()

        self.assertEqual(joined, {
            "type": "JOINED",
            "room_id": "room1",
            "client_id": "member",
            "snapshot": Document.from_text("ABC").to_snapshot(),
        })
        self.assertTrue(self.owner_queue.empty())

    def test_join_twice(self):
        self.join_member()

        with self.assertRaises(ValueError):
            self.room.join("member", Queue())

    def test_join_closed_room(self):
        self.room.close("owner")

        with self.assertRaises(ValueError):
            self.join_member()

    def test_insert(self):
        self.join_member()

        self.room.insert("member", "initial:1", "member:1", "X")

        expected = {
            "type": "INSERT",
            "client_id": "member",
            "after_id": "initial:1",
            "id": "member:1",
            "value": "X",
        }

        self.assertEqual(self.owner_queue.get_nowait(), expected)
        self.assertEqual(self.member_queue.get_nowait(), expected)

    def test_insert_invalid_id(self):
        for character_id in ("member:1", "initial:1", None):
            with self.subTest(character_id=character_id):
                with self.assertRaises(ValueError):
                    self.room.insert(
                        "owner", "initial:1", character_id, "X"
                    )

        self.assertTrue(self.owner_queue.empty())

    def test_insert_unknown_participant(self):
        with self.assertRaises(ValueError):
            self.room.insert(
                "unknown", "initial:1", "unknown:1", "X"
            )

    def test_delete(self):
        self.join_member()
        self.room.delete("member", "initial:2")

        expected = {
            "type": "DELETE",
            "client_id": "member",
            "id": "initial:2",
        }

        self.assertEqual(self.owner_queue.get_nowait(), expected)
        self.assertEqual(self.member_queue.get_nowait(), expected)

    def test_delete_unknown_participant(self):
        with self.assertRaises(ValueError):
            self.room.delete("unknown", "initial:1")

    def test_join_receives_current_snapshot(self):
        self.room.insert("owner", "initial:1", "owner:1", "X")
        self.room.delete("owner", "initial:2")

        joined = self.join_member()
        document = Document.from_snapshot(joined["snapshot"])

        self.assertEqual(document.to_text(), "AXC")
        self.assertFalse(document.get_characters()[2].visible)

    def test_member_leaves(self):
        self.join_member()
        self.room.leave("member")

        self.room.delete("owner", "initial:1")

        self.assertFalse(self.room.is_closed)
        self.assertTrue(self.member_queue.empty())
        self.assertEqual(
            self.owner_queue.get_nowait()["type"], "DELETE"
        )

        with self.assertRaises(ValueError):
            self.room.delete("member", "initial:2")

    def test_unknown_participant_leaves(self):
        self.room.leave("unknown")

        self.assertFalse(self.room.is_closed)
        self.assertTrue(self.owner_queue.empty())

    def test_owner_leaves(self):
        self.join_member()
        self.room.leave("owner")

        self.assertTrue(self.room.is_closed)
        self.assertEqual(
            self.owner_queue.get_nowait(), {"type": "CLOSED"}
        )
        self.assertEqual(
            self.member_queue.get_nowait(), {"type": "CLOSED"}
        )

    def test_member_cannot_close_room(self):
        self.join_member()

        with self.assertRaises(ValueError):
            self.room.close("member")

        self.assertFalse(self.room.is_closed)
        self.assertTrue(self.owner_queue.empty())
        self.assertTrue(self.member_queue.empty())

    def test_owner_closes_room(self):
        self.join_member()
        self.room.close("owner")

        self.assertTrue(self.room.is_closed)
        self.assertEqual(
            self.owner_queue.get_nowait(), {"type": "CLOSED"}
        )
        self.assertEqual(
            self.member_queue.get_nowait(), {"type": "CLOSED"}
        )

    def test_closed_room_rejects_changes(self):
        self.room.close("owner")

        with self.assertRaises(ValueError):
            self.room.insert("owner", "initial:1", "owner:1", "X")

        with self.assertRaises(ValueError):
            self.room.delete("owner", "initial:1")

    def test_insert_duplicate_id(self):
        self.room.insert("owner", "initial:1", "owner:1", "X")
        self.owner_queue.get_nowait()

        with self.assertRaises(ValueError):
            self.room.insert("owner", "initial:2", "owner:1", "Y")

        self.assertTrue(self.owner_queue.empty())

        joined = self.join_member()
        document = Document.from_snapshot(joined["snapshot"])

        self.assertEqual(document.to_text(), "AXBC")

    def test_insert_hidden_duplicate_id(self):
        self.room.insert("owner", "initial:1", "owner:1", "X")
        self.room.delete("owner", "owner:1")

        self.owner_queue.get_nowait()
        self.owner_queue.get_nowait()

        with self.assertRaises(ValueError):
            self.room.insert("owner", "initial:2", "owner:1", "Y")

        self.assertTrue(self.owner_queue.empty())

        joined = self.join_member()
        document = Document.from_snapshot(joined["snapshot"])

        self.assertEqual(document.to_text(), "ABC")
        self.assertEqual(
            document.get_characters()[1].id, "owner:1"
        )
        self.assertFalse(document.get_characters()[1].visible)
