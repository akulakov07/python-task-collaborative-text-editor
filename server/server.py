import socket
from queue import Queue
from socketserver import BaseRequestHandler, ThreadingTCPServer
from threading import Lock, Thread
from uuid import uuid4

from common.protocol import receive_message, send_message
from server.room import Room


class EditorServer(ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True

    def __init__(self, address):
        self._rooms = {}
        self._room_ids = set()
        self._client_ids = set()
        self._lock = Lock()
        super().__init__(address, ClientHandler)

    @staticmethod
    def _generate_id(used_ids):
        identifier = uuid4().hex

        while identifier in used_ids:
            identifier = uuid4().hex

        used_ids.add(identifier)
        return identifier

    def create_client_id(self):
        with self._lock:
            return self._generate_id(self._client_ids)

    def create_room(self, client_id, text, outgoing):
        if not isinstance(text, str):
            raise ValueError("Invalid document text")

        with self._lock:
            room_id = self._generate_id(self._room_ids)
            room = Room(room_id, client_id, text, outgoing)
            self._rooms[room_id] = room
            return room

    def get_room(self, room_id):
        if not isinstance(room_id, str):
            raise ValueError("Invalid room ID")

        with self._lock:
            room = self._rooms.get(room_id)

        if room is None:
            raise ValueError("Room not found")

        return room

    def remove_closed_room(self, room):
        if not room.is_closed:
            return

        with self._lock:
            self._rooms.pop(room.id, None)


class ClientHandler(BaseRequestHandler):
    server: EditorServer

    def __init__(self, request, client_address, server: EditorServer):
        self._client_id = server.create_client_id()
        self._room: Room | None = None
        self._outgoing = Queue()
        super().__init__(request, client_address, server)

    def handle(self):
        sender = Thread(target=self._send_messages, daemon=True)
        sender.start()

        try:
            with self.request.makefile("rb") as stream:
                while True:
                    message = receive_message(stream)

                    if message is None:
                        break

                    try:
                        if not self._process_message(message):
                            break
                    except (KeyError, ValueError) as error:
                        self._outgoing.put({
                            "type": "ERROR",
                            "message": str(error),
                        })
        except (OSError, ValueError):
            pass
        finally:
            if self._room is not None:
                self._room.leave(self._client_id)
                self.server.remove_closed_room(self._room)

            self._shutdown_connection()
            self._outgoing.put(None)
            sender.join()

    def _process_message(self, message):
        handlers = {
            "CREATE": self._handle_create,
            "JOIN": self._handle_join,
            "INSERT": self._handle_insert,
            "DELETE": self._handle_delete,
            "LEAVE": self._handle_leave,
            "CLOSE": self._handle_close,
        }

        message_type = message["type"]
        handler = handlers.get(message_type)

        if handler is None:
            raise ValueError("Unknown message type")

        if message_type in ("CREATE", "JOIN") and self._room is not None:
            raise ValueError("Client is already in a room")

        return handler(message)

    def _handle_create(self, message):
        self._room = self.server.create_room(
            self._client_id, message["text"], self._outgoing
        )
        return True

    def _handle_join(self, message):
        room = self.server.get_room(message["room_id"])
        room.join(self._client_id, self._outgoing)
        self._room = room
        return True

    def _handle_insert(self, message):
        room = self._require_room()
        room.insert(
            self._client_id,
            message["after_id"],
            message["id"],
            message["value"],
        )
        return True

    def _handle_delete(self, message):
        room = self._require_room()
        room.delete(self._client_id, message["id"])
        return True

    def _handle_leave(self, _message):
        self._require_room()
        return False

    def _handle_close(self, _message):
        room = self._require_room()
        room.close(self._client_id)
        return False

    def _require_room(self):
        if self._room is None:
            raise ValueError("Client is not in a room")

        return self._room

    def _send_messages(self):
        try:
            while True:
                message = self._outgoing.get()

                if message is None:
                    break

                send_message(self.request, message)

                if message["type"] == "CLOSED":
                    break
        except (OSError, ValueError):
            pass
        finally:
            self._shutdown_connection()

    def _shutdown_connection(self):
        try:
            self.request.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass
