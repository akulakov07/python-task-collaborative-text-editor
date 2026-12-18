from pathlib import Path
from string import hexdigits

import pygame
import pygame.scrap

from client import config
from client.connection import Connection
from client.editor import TextEditor
from client.session import Session
from client.widgets import TextField


class Page:
    _title = ""

    def __init__(self, app, status=""):
        self._app = app
        self._font = app.font
        self._status = status
        self._focused = None

    def update(self):
        pass

    def close(self):
        return True

    def dispose(self):
        pass

    def handle_event(self, event):
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            self._focused = None
            width = pygame.display.get_surface().get_width()
            fields, buttons = self._layout(width)

            for _, rect, action in buttons:
                if rect.collidepoint(event.pos):
                    action()
                    return

            for _, field, rect in fields:
                if rect.collidepoint(event.pos):
                    self._focused = field
                    return
        elif self._focused is not None:
            try:
                self._focused.handle_event(event)
            except (pygame.error, UnicodeError):
                self._status = "Cannot read clipboard"

    def draw(self, surface):
        self._draw_content(surface)
        fields, buttons = self._layout(surface.get_width())

        for label, field, rect in fields:
            self._draw_text(
                surface, label, rect.x, rect.y - config.LABEL_HEIGHT
            )
            field.draw(surface, self._font, rect, field is self._focused)

        for label, rect, _ in buttons:
            pygame.draw.rect(surface, config.BUTTON_COLOR, rect)
            image = self._font.render(label, True, config.BUTTON_TEXT_COLOR)
            surface.blit(image, image.get_rect(center=rect.center))

        y = surface.get_height() - config.PADDING - config.LABEL_HEIGHT
        self._draw_text(surface, self._status, config.PADDING, y)

    def _layout(self, width):
        raise NotImplementedError

    def _draw_content(self, surface):
        x = config.PADDING
        self._draw_text(surface, self._title, x, x)

    def _draw_text(self, surface, text, x, y, color=config.TEXT_COLOR):
        image = self._font.render(text, True, color)
        surface.blit(image, (x, y))

    @staticmethod
    def _button_rect(x, y):
        return pygame.Rect(x, y, config.BUTTON_WIDTH, config.FIELD_HEIGHT)

    @staticmethod
    def _form_rows():
        first = config.PADDING + 2 * config.LABEL_HEIGHT
        second = first + config.FIELD_HEIGHT + config.PADDING
        second += config.LABEL_HEIGHT
        third = second + config.FIELD_HEIGHT + config.PADDING
        return first, second, third


class MenuPage(Page):
    _title = config.WINDOW_TITLE

    def __init__(self, app, status=""):
        super().__init__(app, status)
        self._path_field = TextField()
        self._room_field = TextField()

    def _layout(self, width):
        x = config.PADDING
        button_x = width - x - config.BUTTON_WIDTH
        field_width = button_x - 2 * x
        first, second, third = self._form_rows()

        fields = [
            ("TXT file path", self._path_field,
             pygame.Rect(x, first, field_width, config.FIELD_HEIGHT)),
            ("Room ID", self._room_field,
             pygame.Rect(x, second, field_width, config.FIELD_HEIGHT)),
        ]
        buttons = [
            ("Create meeting", self._button_rect(button_x, first),
             self._create_meeting),
            ("Join meeting", self._button_rect(button_x, second),
             self._join_meeting),
            ("Settings", self._button_rect(x, third), self._open_settings),
        ]
        return fields, buttons

    def reset(self, status=""):
        self._focused = None
        self._status = status

    def _open_settings(self):
        self._app.set_page(SettingsPage(self._app))

    def _create_meeting(self):
        path = Path(self._path_field.text.strip().strip('"'))

        if path.suffix.lower() != ".txt":
            self._status = "Select a TXT file"
            return

        try:
            text = path.read_text(encoding="utf-8")
        except (OSError, ValueError) as error:
            self._status = f"Cannot open file: {error}"
            return

        self._start_meeting({"type": "CREATE", "text": text}, path)

    def _join_meeting(self):
        room_id = self._room_field.text.strip().lower()

        if len(room_id) != 32 or any(c not in hexdigits for c in room_id):
            self._status = "Invalid room ID"
            return

        self._start_meeting({"type": "JOIN", "room_id": room_id})

    def _start_meeting(self, message, path=None):
        connection = None

        try:
            connection = Connection(*self._app.server_address)

            if not connection.send(message):
                raise ConnectionError("Connection closed")
        except (OSError, ValueError) as error:
            if connection is not None:
                connection.close()

            self._status = f"Connection failed: {error}"
            return

        self._app.set_page(WaitingPage(self._app, connection, path))


class SettingsPage(Page):
    _title = "Server settings"

    def __init__(self, app):
        super().__init__(app)
        host, port = app.server_address
        self._host_field = TextField(host)
        self._port_field = TextField(str(port))

    def _layout(self, width):
        x = config.PADDING
        field_width = width - 2 * x
        first, second, third = self._form_rows()

        fields = [
            ("Server address", self._host_field,
             pygame.Rect(x, first, field_width, config.FIELD_HEIGHT)),
            ("Server port", self._port_field,
             pygame.Rect(x, second, field_width, config.FIELD_HEIGHT)),
        ]
        buttons = [
            ("Save", self._button_rect(x, third), self._save),
            ("Back", self._button_rect(2 * x + config.BUTTON_WIDTH, third),
             self._back),
        ]
        return fields, buttons

    def _save(self):
        try:
            host = self._host_field.text
            port = int(self._port_field.text)
            self._app.save_server_address(host, port)
        except ValueError:
            self._status = "Invalid server address or port"
            return
        except OSError as error:
            self._status = f"Cannot save settings: {error}"
            return

        self._back()

    def _back(self):
        self._app.show_menu()


class WaitingPage(Page):
    _title = "Waiting for server"

    def __init__(self, app, connection, path):
        super().__init__(app)
        self._connection = connection
        self._path = path

    def _layout(self, width):
        rect = self._button_rect(config.PADDING, self._form_rows()[0])
        return [], [("Cancel", rect, self._cancel)]

    def update(self):
        message = self._connection.receive()

        if message is None:
            return

        message_type = message.get("type")
        expected = "CREATED" if self._path is not None else "JOINED"

        if message_type == "ERROR":
            self._cancel(message.get("message", "Server error"))
        elif message_type == "DISCONNECTED":
            self._cancel("Disconnected")
        elif message_type == expected:
            try:
                session = Session(self._connection, message)
            except (KeyError, ValueError, TypeError) as error:
                self._cancel(str(error))
                return

            self._app.set_page(MeetingPage(self._app, session, self._path))
        else:
            self._cancel("Unexpected server response")

    def close(self):
        self.dispose()
        return True

    def dispose(self):
        self._connection.close()

    def _cancel(self, status="Connection cancelled"):
        self.dispose()
        self._app.show_menu(status)


class MeetingPage(Page):
    def __init__(self, app, session, path):
        super().__init__(app)
        self._session = session
        self._path = path
        self._editor = TextEditor(session)
        print(f"Room ID: {session.room_id}")

    def _layout(self, width):
        x = width - config.PADDING - config.BUTTON_WIDTH
        y = config.PADDING

        if not self._session.is_active:
            label = "Retry save"
        elif self._session.is_owner:
            label = "End meeting"
        else:
            label = "Leave meeting"

        copy_x = x - config.PADDING - config.BUTTON_WIDTH
        buttons = [
            (label, self._button_rect(x, y), self._finish),
            ("Copy ID", self._button_rect(copy_x, y), self._copy_room_id),
        ]
        return [], buttons

    def handle_event(self, event):
        if event.type == pygame.MOUSEBUTTONDOWN:
            super().handle_event(event)
        else:
            self._editor.handle_event(event)

    def _draw_content(self, surface):
        if self._session.is_active:
            status = "Connected"
            color = config.CONNECTED_COLOR
        else:
            status = "Disconnected"
            color = config.DISCONNECTED_COLOR

        x = config.PADDING
        self._draw_text(surface, status, x, x, color)

        y = x + config.FIELD_HEIGHT + config.PADDING
        self._draw_text(surface, f"Room: {self._session.room_id}", x, y)

        y += config.LABEL_HEIGHT
        width = surface.get_width() - 2 * x
        height = surface.get_height() - y - x - config.LABEL_HEIGHT
        self._editor.draw(surface, pygame.Rect(x, y, width, height))

    def update(self):
        if self._session.is_active:
            self._session.update()

            if not self._session.is_active:
                self._finish()

    def _copy_room_id(self):
        try:
            data = self._session.room_id.encode("utf-8") + b"\0"
            pygame.scrap.put(pygame.SCRAP_TEXT, data)
            self._status = "Room ID copied"
        except pygame.error:
            self._status = "Clipboard unavailable. See console"

    def close(self):
        self._session.close()
        status = self._session.error or "Meeting finished"

        if self._session.is_owner:
            try:
                self._path.write_text(
                    self._session.confirmed_text, encoding="utf-8"
                )
            except (OSError, ValueError) as error:
                self._status = f"Cannot save file: {error}"
                return False

            status = f"File saved. {status}"

        self._status = status
        return True

    def dispose(self):
        self._session.close()

    def _finish(self):
        if self.close():
            self._app.show_menu(self._status)
