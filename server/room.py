from threading import Lock

from common.document import Document


class Room:
    def __init__(self, room_id, owner_id, text, owner_queue):
        self.id = room_id
        self.owner_id = owner_id

        self._document = Document.from_text(text)
        self._participants = {owner_id: owner_queue}
        self._lock = Lock()
        self._closed = False

        self._send_snapshot(owner_id, "CREATED")

    @property
    def is_closed(self):
        with self._lock:
            return self._closed

    def join(self, client_id, outgoing):
        with self._lock:
            if self._closed:
                raise ValueError("Room is closed")

            if client_id in self._participants:
                raise ValueError("Client is already in the room")

            self._participants[client_id] = outgoing
            self._send_snapshot(client_id, "JOINED")

    def insert(self, client_id, after_id, character_id, value):
        with self._lock:
            self._require_participant(client_id)

            if (
                not isinstance(character_id, str)
                or not character_id.startswith(f"{client_id}:")
            ):
                raise ValueError("Invalid character ID")

            self._document.insert(after_id, character_id, value)

            self._broadcast({
                "type": "INSERT",
                "client_id": client_id,
                "after_id": after_id,
                "id": character_id,
                "value": value,
            })

    def delete(self, client_id, character_id):
        with self._lock:
            self._require_participant(client_id)
            self._document.hide(character_id)

            self._broadcast({
                "type": "DELETE",
                "client_id": client_id,
                "id": character_id,
            })

    def leave(self, client_id):
        with self._lock:
            if client_id not in self._participants:
                return

            if client_id == self.owner_id:
                self._close()
            else:
                del self._participants[client_id]

    def close(self, client_id):
        with self._lock:
            self._require_participant(client_id)

            if client_id != self.owner_id:
                raise ValueError("Only the owner can close the room")

            self._close()

    def _require_participant(self, client_id):
        if self._closed:
            raise ValueError("Room is closed")

        if client_id not in self._participants:
            raise ValueError("Client is not in the room")

    def _send_snapshot(self, client_id, message_type):
        self._participants[client_id].put_nowait({
            "type": message_type,
            "room_id": self.id,
            "client_id": client_id,
            "snapshot": self._document.to_snapshot(),
        })

    def _broadcast(self, message):
        for outgoing in self._participants.values():
            outgoing.put_nowait(message)

    def _close(self):
        self._closed = True
        self._broadcast({"type": "CLOSED"})
        self._participants.clear()
