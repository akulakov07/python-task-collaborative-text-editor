from collections import deque

from common.document import Document, ROOT_ID


class Session:
    def __init__(self, connection, response):
        if response["type"] not in ("CREATED", "JOINED"):
            raise ValueError("Invalid session response")

        self._connection = connection
        self._room_id = response["room_id"]
        self._client_id = response["client_id"]
        self._is_owner = response["type"] == "CREATED"

        self._confirmed = Document.from_snapshot(response["snapshot"])
        self._working = self._confirmed.copy()
        self._pending = deque()

        self._counter = 0
        self._cursor_id = ROOT_ID
        self._active = True
        self._error = None

    @property
    def room_id(self):
        return self._room_id

    @property
    def is_owner(self):
        return self._is_owner

    @property
    def is_active(self):
        return self._active

    @property
    def error(self):
        return self._error

    @property
    def text(self):
        return self._working.to_text()

    @property
    def confirmed_text(self):
        return self._confirmed.to_text()

    @property
    def cursor(self):
        if self._cursor_id == ROOT_ID:
            return 0

        position = 0

        for character in self._working.get_characters():
            if character.visible:
                position += 1

            if character.id == self._cursor_id:
                return position

        raise ValueError("Cursor anchor not found")

    def move_cursor(self, position):
        characters = self._visible_characters()
        position = max(0, min(position, len(characters)))

        if position == 0:
            self._cursor_id = ROOT_ID
        else:
            self._cursor_id = characters[position - 1].id

    def insert(self, text):
        for value in text:
            self._counter += 1
            character_id = f"{self._client_id}:{self._counter}"

            operation = {
                "type": "INSERT",
                "after_id": self._cursor_id,
                "id": character_id,
                "value": value,
            }

            if not self._submit(operation):
                return

            self._cursor_id = character_id

    def backspace(self):
        position = self.cursor

        if position == 0:
            return

        character = self._visible_characters()[position - 1]

        if self._submit({"type": "DELETE", "id": character.id}):
            self.move_cursor(position - 1)

    def delete(self):
        position = self.cursor
        characters = self._visible_characters()

        if position < len(characters):
            self._submit({"type": "DELETE", "id": characters[position].id})

    def update(self):
        while self._active:
            message = self._connection.receive()

            if message is None:
                return

            try:
                self._process_message(message)
            except (KeyError, ValueError) as error:
                self._error = str(error)
                self.close()

    def close(self):
        if not self._active:
            return

        self._active = False
        self._connection.close()
        self._pending.clear()
        self._working = self._confirmed.copy()
        self._cursor_id = ROOT_ID

    def _visible_characters(self):
        return [
            character for character in self._working.get_characters()
            if character.visible
        ]

    def _submit(self, operation):
        if not self._active or not self._connection.send(operation):
            return False

        self._pending.append(operation)
        self._apply(self._working, operation)
        return True

    def _process_message(self, message):
        message_type = message["type"]

        if message_type in ("CLOSED", "DISCONNECTED"):
            self.close()
        elif message_type == "ERROR":
            self._error = message["message"]
            self.close()
        elif message_type in ("INSERT", "DELETE"):
            self._confirm(message)
        else:
            raise ValueError("Unknown message type")

    def _confirm(self, message):
        is_own = message["client_id"] == self._client_id

        if is_own:
            operation = {
                key: value for key, value in message.items()
                if key != "client_id"
            }

            if not self._pending or self._pending[0] != operation:
                raise ValueError("Unexpected operation confirmation")

        self._apply(self._confirmed, message)

        if is_own:
            self._pending.popleft()

        self._working = self._confirmed.copy()

        for operation in self._pending:
            self._apply(self._working, operation)

    @staticmethod
    def _apply(document, operation):
        if operation["type"] == "INSERT":
            document.insert(
                operation["after_id"],
                operation["id"],
                operation["value"],
            )
        else:
            document.hide(operation["id"])
