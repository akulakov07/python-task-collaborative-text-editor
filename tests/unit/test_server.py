import socket
import unittest
from queue import Queue
from socketserver import ThreadingTCPServer
from unittest.mock import MagicMock, Mock, call, patch
from uuid import UUID

from server.room import Room
from server.server import ClientHandler, EditorServer


class EditorServerTests(unittest.TestCase):
    def setUp(self):
        with patch.object(ThreadingTCPServer, "__init__", return_value=None):
            self.server = EditorServer(("127.0.0.1", 0))

    def test_create_client_id(self):
        first = self.server.create_client_id()
        second = self.server.create_client_id()

        self.assertEqual(len(first), 32)
        self.assertEqual(UUID(first).version, 4)
        self.assertNotEqual(first, second)

    def test_client_id_collision(self):
        first = UUID(int=1)
        second = UUID(int=2)

        with patch("server.server.uuid4", side_effect=[first, first, second]):
            self.assertEqual(self.server.create_client_id(), first.hex)
            self.assertEqual(self.server.create_client_id(), second.hex)

    def test_create_and_get_room(self):
        outgoing = Queue()
        room = self.server.create_room("owner", "ABC", outgoing)

        self.assertEqual(len(room.id), 32)
        self.assertEqual(UUID(room.id).version, 4)
        self.assertIs(self.server.get_room(room.id), room)
        self.assertEqual(outgoing.get_nowait()["type"], "CREATED")

    def test_create_invalid_room(self):
        with self.assertRaises(ValueError):
            self.server.create_room("owner", None, Queue())

    def test_get_invalid_room(self):
        for room_id in (None, "unknown"):
            with self.subTest(room_id=room_id):
                with self.assertRaises(ValueError):
                    self.server.get_room(room_id)

    def test_remove_open_room(self):
        room = self.server.create_room("owner", "ABC", Queue())
        self.server.remove_closed_room(room)

        self.assertIs(self.server.get_room(room.id), room)

    def test_room_id_collision(self):
        first = UUID(int=1)
        second = UUID(int=2)

        with patch("server.server.uuid4", side_effect=[first, first, second]):
            old = self.server.create_room("owner", "ABC", Queue())
            new = self.server.create_room("member", "DEF", Queue())

        self.assertEqual(old.id, first.hex)
        self.assertEqual(new.id, second.hex)
        self.assertIs(self.server.get_room(old.id), old)
        self.assertIs(self.server.get_room(new.id), new)

    def test_room_id_is_not_reused(self):
        first = UUID(int=1)
        second = UUID(int=2)

        with patch("server.server.uuid4", side_effect=[first, first, second]):
            old = self.server.create_room("owner", "ABC", Queue())
            old.close("owner")
            self.server.remove_closed_room(old)
            new = self.server.create_room("owner", "DEF", Queue())

        self.assertEqual(new.id, second.hex)
        self.assertIs(self.server.get_room(new.id), new)

        with self.assertRaises(ValueError):
            self.server.get_room(old.id)

    def test_remove_closed_room_twice(self):
        room = self.server.create_room("owner", "ABC", Queue())
        room.close("owner")

        self.server.remove_closed_room(room)
        self.server.remove_closed_room(room)

        with self.assertRaises(ValueError):
            self.server.get_room(room.id)


class ClientHandlerTests(unittest.TestCase):
    def setUp(self):
        self.server = Mock(spec=EditorServer)
        self.server.create_client_id.return_value = "client"
        self.request = MagicMock(spec=socket.socket)
        self.room = Mock(spec=Room)

        with patch.object(ClientHandler, "handle"):
            self.handler = ClientHandler(
                self.request, ("127.0.0.1", 12345), self.server
            )

    def test_initialization(self):
        self.server.create_client_id.assert_called_once_with()
        self.assertEqual(self.handler._client_id, "client")
        self.assertIsNone(self.handler._room)
        self.assertTrue(self.handler._outgoing.empty())
        self.assertIs(self.handler.server, self.server)
        self.assertIs(self.handler.request, self.request)

    def test_create(self):
        self.server.create_room.return_value = self.room

        result = self.handler._process_message({
            "type": "CREATE", "text": "ABC"
        })

        self.assertTrue(result)
        self.assertIs(self.handler._room, self.room)
        self.server.create_room.assert_called_once_with(
            "client", "ABC", self.handler._outgoing
        )

    def test_join(self):
        self.server.get_room.return_value = self.room

        result = self.handler._process_message({
            "type": "JOIN", "room_id": "room1"
        })

        self.assertTrue(result)
        self.assertIs(self.handler._room, self.room)
        self.server.get_room.assert_called_once_with("room1")
        self.room.join.assert_called_once_with(
            "client", self.handler._outgoing
        )

    def test_join_rejected(self):
        self.server.get_room.return_value = self.room
        self.room.join.side_effect = ValueError("Room is closed")

        with self.assertRaises(ValueError):
            self.handler._process_message({
                "type": "JOIN", "room_id": "room1"
            })

        self.assertIsNone(self.handler._room)

    def test_create_or_join_twice(self):
        self.handler._room = self.room

        for message in (
            {"type": "CREATE", "text": "ABC"},
            {"type": "JOIN", "room_id": "room2"},
        ):
            with self.subTest(message=message):
                with self.assertRaises(ValueError):
                    self.handler._process_message(message)

        self.server.create_room.assert_not_called()
        self.server.get_room.assert_not_called()
        self.assertIs(self.handler._room, self.room)

    def test_insert(self):
        self.handler._room = self.room

        result = self.handler._process_message({
            "type": "INSERT",
            "client_id": "other",
            "after_id": "ROOT",
            "id": "client:1",
            "value": "A",
        })

        self.assertTrue(result)
        self.room.insert.assert_called_once_with(
            "client", "ROOT", "client:1", "A"
        )

    def test_delete(self):
        self.handler._room = self.room

        result = self.handler._process_message({
            "type": "DELETE", "id": "initial:1"
        })

        self.assertTrue(result)
        self.room.delete.assert_called_once_with("client", "initial:1")

    def test_leave(self):
        self.handler._room = self.room

        self.assertFalse(self.handler._process_message({"type": "LEAVE"}))

    def test_close(self):
        self.handler._room = self.room

        self.assertFalse(self.handler._process_message({"type": "CLOSE"}))
        self.room.close.assert_called_once_with("client")

    def test_request_without_room(self):
        for message in (
            {"type": "INSERT", "after_id": "ROOT",
             "id": "client:1", "value": "A"},
            {"type": "DELETE", "id": "initial:1"},
            {"type": "LEAVE"},
            {"type": "CLOSE"},
        ):
            with self.subTest(message=message):
                with self.assertRaisesRegex(ValueError, "not in a room"):
                    self.handler._process_message(message)

    def test_unknown_request(self):
        with self.assertRaisesRegex(ValueError, "Unknown message type"):
            self.handler._process_message({"type": "UNKNOWN"})

    @patch("server.server.Thread")
    @patch("server.server.receive_message")
    def test_handle_disconnect(self, receive, thread):
        self.handler._room = self.room
        receive.side_effect = [
            {"type": "DELETE", "id": "initial:1"}, None
        ]

        self.handler.handle()

        self.room.delete.assert_called_once_with("client", "initial:1")
        self.room.leave.assert_called_once_with("client")
        self.server.remove_closed_room.assert_called_once_with(self.room)
        self.assertIsNone(self.handler._outgoing.get_nowait())
        self.request.shutdown.assert_called_once_with(socket.SHUT_RDWR)
        thread.assert_called_once_with(
            target=self.handler._send_messages, daemon=True
        )
        thread.return_value.start.assert_called_once_with()
        thread.return_value.join.assert_called_once_with()

    @patch("server.server.Thread")
    @patch("server.server.receive_message")
    def test_handle_invalid_requests(self, receive, thread):
        receive.side_effect = [
            {"type": "CREATE"}, {"type": "UNKNOWN"}, None
        ]

        self.handler.handle()

        first = self.handler._outgoing.get_nowait()
        second = self.handler._outgoing.get_nowait()
        self.assertEqual(first, {"type": "ERROR", "message": "'text'"})
        self.assertEqual(second, {
            "type": "ERROR", "message": "Unknown message type"
        })
        self.assertIsNone(self.handler._outgoing.get_nowait())
        self.assertEqual(receive.call_count, 3)
        thread.return_value.join.assert_called_once_with()

    @patch("server.server.Thread")
    @patch("server.server.receive_message")
    def test_handle_leave(self, receive, thread):
        self.handler._room = self.room
        receive.return_value = {"type": "LEAVE"}

        self.handler.handle()

        receive.assert_called_once()
        self.room.leave.assert_called_once_with("client")
        self.server.remove_closed_room.assert_called_once_with(self.room)
        self.assertIsNone(self.handler._outgoing.get_nowait())
        thread.return_value.join.assert_called_once_with()

    @patch("server.server.Thread")
    @patch("server.server.receive_message")
    def test_handle_read_error(self, receive, thread):
        self.handler._room = self.room

        for error in (OSError("Disconnected"), ValueError("Incomplete")):
            with self.subTest(error=error):
                receive.side_effect = error
                self.handler.handle()
                self.assertIsNone(self.handler._outgoing.get_nowait())

        self.assertEqual(self.room.leave.call_count, 2)
        self.assertEqual(self.server.remove_closed_room.call_count, 2)
        self.assertEqual(self.request.shutdown.call_count, 2)
        self.assertEqual(thread.return_value.join.call_count, 2)

    @patch("server.server.send_message")
    def test_send_messages(self, send):
        first = {"type": "INSERT"}
        second = {"type": "DELETE"}
        self.handler._outgoing.put(first)
        self.handler._outgoing.put(second)
        self.handler._outgoing.put(None)

        self.handler._send_messages()

        self.assertEqual(send.call_args_list, [
            call(self.request, first), call(self.request, second)
        ])
        self.assertTrue(self.handler._outgoing.empty())
        self.request.shutdown.assert_called_once_with(socket.SHUT_RDWR)

    @patch("server.server.send_message")
    def test_send_closed(self, send):
        self.handler._outgoing.put({"type": "CLOSED"})
        self.handler._outgoing.put(None)

        self.handler._send_messages()

        send.assert_called_once_with(self.request, {"type": "CLOSED"})
        self.assertIsNone(self.handler._outgoing.get_nowait())
        self.request.shutdown.assert_called_once_with(socket.SHUT_RDWR)

    @patch("server.server.send_message")
    def test_send_error(self, send):
        for error in (OSError("Disconnected"), ValueError("Invalid")):
            with self.subTest(error=error):
                send.side_effect = error
                self.handler._outgoing.put({"type": "INSERT"})
                self.handler._send_messages()

        self.assertEqual(send.call_count, 2)
        self.assertEqual(self.request.shutdown.call_count, 2)

    def test_shutdown_error(self):
        self.request.shutdown.side_effect = OSError("Disconnected")

        self.handler._shutdown_connection()

        self.request.shutdown.assert_called_once_with(socket.SHUT_RDWR)
