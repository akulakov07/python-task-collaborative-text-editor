import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

import pygame

from client.connection import Connection
from client.pages import MenuPage, SettingsPage, WaitingPage, MeetingPage
from client.session import Session
from client.widgets import TextField
from common.document import Document


class PageTests(unittest.TestCase):
    def setUp(self):
        self.app = Mock()
        self.app.server_address = ('127.0.0.1', 5000)
        self.app.font.size.return_value = (10, 20)
        self.app.font.get_height.return_value = 20
        self.app.font.render.return_value.get_height.return_value = 20
        self.connection = Mock(spec=Connection)
        self.connection.send.return_value = True
        self.connection.receive.return_value = None
        self.surface = Mock()
        self.surface.get_width.return_value = 1000
        self.surface.get_height.return_value = 700
        self.surface.get_clip.return_value = pygame.Rect(0, 0, 1000, 700)
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / 'document.txt'

    def click(self, page, position):
        with patch('pygame.display.get_surface', return_value=self.surface):
            event = pygame.event.Event(
                pygame.MOUSEBUTTONDOWN, button=1, pos=position
            )
            page.handle_event(event)

    @patch('pygame.draw.rect')
    def test_menu_draw_and_input(self, draw):
        page = MenuPage(self.app)
        fields, buttons = page._layout(1000)
        self.click(page, fields[0][2].center)
        page.handle_event(pygame.event.Event(pygame.TEXTINPUT, text='a.txt'))
        self.assertEqual(page._path_field.text, 'a.txt')
        page.draw(self.surface)
        self.assertGreater(draw.call_count, 0)
        with patch.object(
            page._path_field, 'handle_event', side_effect=UnicodeError()
        ):
            page.handle_event(pygame.event.Event(pygame.TEXTINPUT, text='X'))
        self.assertEqual(page._status, 'Cannot read clipboard')
        self.click(page, (999, 699))
        self.assertIsNone(page._focused)
        self.click(page, buttons[2][1].center)
        self.assertIsInstance(
            self.app.set_page.call_args.args[0], SettingsPage
        )
        page.reset('Message')
        self.assertEqual(page._path_field.text, 'a.txt')
        self.assertEqual(page._status, 'Message')
        page.update()
        page.dispose()
        self.assertTrue(page.close())

    @patch('client.pages.Connection')
    def test_create_meeting(self, connect):
        connect.return_value = self.connection
        self.path.write_text('ABC', encoding='utf-8')
        page = MenuPage(self.app)
        page._path_field = TextField(str(self.path))
        page._create_meeting()
        connect.assert_called_once_with('127.0.0.1', 5000)
        self.connection.send.assert_called_once_with({
            'type': 'CREATE', 'text': 'ABC'
        })
        waiting = self.app.set_page.call_args.args[0]
        self.assertIsInstance(waiting, WaitingPage)
        self.assertEqual(waiting._path, self.path)

    def test_invalid_file(self):
        page = MenuPage(self.app)
        page._create_meeting()
        self.assertEqual(page._status, 'Select a TXT file')
        page._path_field = TextField(str(self.path))
        page._create_meeting()
        self.assertIn('Cannot open file', page._status)
        self.app.set_page.assert_not_called()

    @patch('client.pages.Connection')
    def test_join_meeting(self, connect):
        connect.return_value = self.connection
        page = MenuPage(self.app)
        for room_id in ('abc', 'G' * 32):
            page._room_field = TextField(room_id)
            page._join_meeting()
            self.assertEqual(page._status, 'Invalid room ID')
        connect.assert_not_called()
        page._room_field = TextField('A' * 32)
        page._join_meeting()
        self.connection.send.assert_called_once_with({
            'type': 'JOIN', 'room_id': 'a' * 32
        })
        waiting = self.app.set_page.call_args.args[0]
        self.assertIsInstance(waiting, WaitingPage)
        self.assertIsNone(waiting._path)

    @patch('client.pages.Connection')
    def test_connection_errors(self, connect):
        page = MenuPage(self.app)
        connect.side_effect = OSError('Offline')
        page._start_meeting({'type': 'JOIN'})
        self.assertIn('Offline', page._status)
        connect.side_effect = None
        connect.return_value = self.connection
        self.connection.send.return_value = False
        page._start_meeting({'type': 'JOIN'})
        self.connection.close.assert_called_once_with()
        self.assertIn('Connection closed', page._status)
        self.app.set_page.assert_not_called()

    @patch('pygame.draw.rect')
    def test_settings(self, draw):
        page = SettingsPage(self.app)
        page.draw(self.surface)
        page._host_field = TextField('localhost')
        page._port_field = TextField('8000')
        page._save()
        self.app.save_server_address.assert_called_once_with('localhost', 8000)
        self.app.show_menu.assert_called_once_with()

    def test_settings_errors(self):
        page = SettingsPage(self.app)
        page._port_field = TextField('abc')
        page._save()
        self.assertIn('Invalid', page._status)
        page._port_field = TextField('5000')
        self.app.save_server_address.side_effect = ValueError()
        page._save()
        self.assertIn('Invalid', page._status)
        self.app.save_server_address.side_effect = OSError('Denied')
        page._save()
        self.assertIn('Denied', page._status)
        self.app.show_menu.assert_not_called()
        page._back()
        self.app.show_menu.assert_called_once_with()

    @patch('client.pages.TextEditor')
    @patch('builtins.print')
    def test_waiting_success(self, output, editor):
        for message_type, path in (('CREATED', self.path), ('JOINED', None)):
            with self.subTest(message_type=message_type):
                page = WaitingPage(self.app, self.connection, path)
                self.connection.receive.return_value = None
                page.update()
                self.connection.receive.return_value = {
                    'type': message_type, 'room_id': 'room',
                    'client_id': 'client', 'snapshot': [],
                }
                page.update()
                meeting = self.app.set_page.call_args.args[0]
                self.assertIsInstance(meeting, MeetingPage)
                self.assertEqual(meeting._session.is_owner, path is not None)
        self.connection.close.assert_not_called()

    def test_waiting_errors(self):
        cases = (
            ({'type': 'ERROR', 'message': 'Not found'}, 'Not found'),
            ({'type': 'DISCONNECTED'}, 'Disconnected'),
            ({'type': 'CREATED'}, 'Unexpected server response'),
            ({'type': 'JOINED'}, 'room_id'),
        )
        for message, expected in cases:
            with self.subTest(message=message):
                page = WaitingPage(self.app, self.connection, None)
                self.connection.receive.return_value = message
                page.update()
                self.assertIn(expected, self.app.show_menu.call_args.args[0])
        self.assertEqual(self.connection.close.call_count, len(cases))
        self.app.set_page.assert_not_called()

    @patch('pygame.draw.rect')
    def test_waiting_cancel(self, draw):
        page = WaitingPage(self.app, self.connection, None)
        page.draw(self.surface)
        self.click(page, page._layout(1000)[1][0][1].center)
        self.app.show_menu.assert_called_once_with('Connection cancelled')
        self.assertTrue(page.close())
        self.assertEqual(self.connection.close.call_count, 2)

    def make_meeting(self, owner=True):
        session = Session(self.connection, {
            'type': 'CREATED' if owner else 'JOINED', 'room_id': 'room',
            'client_id': 'client',
            'snapshot': Document.from_text('ABC').to_snapshot(),
        })
        with patch('client.pages.TextEditor'), patch('builtins.print'):
            page = MeetingPage(self.app, session, self.path if owner else None)
        return page, session

    @patch('pygame.draw.rect')
    @patch('pygame.scrap.put')
    def test_meeting_draw_and_events(self, put, draw):
        page, session = self.make_meeting()
        page.draw(self.surface)
        page._editor.draw.assert_called_once()
        event = pygame.event.Event(pygame.KEYDOWN, key=pygame.K_LEFT)
        page.handle_event(event)
        page._editor.handle_event.assert_called_once_with(event)
        self.click(page, page._layout(1000)[1][1][1].center)
        put.assert_called_once_with(pygame.SCRAP_TEXT, b'room\0')
        put.side_effect = pygame.error('Clipboard')
        page._copy_room_id()
        self.assertIn('Clipboard unavailable', page._status)
        session.close()
        self.assertEqual(page._layout(1000)[1][0][0], 'Retry save')
        page.draw(self.surface)

    def test_owner_saves_only_confirmed_text(self):
        page, session = self.make_meeting()
        session.insert('X')
        self.assertEqual(session.text, 'XABC')
        page._finish()
        self.assertEqual(self.path.read_text(encoding='utf-8'), 'ABC')
        self.assertFalse(session.is_active)
        self.app.show_menu.assert_called_once()

    def test_member_does_not_save(self):
        page, session = self.make_meeting(owner=False)
        self.assertEqual(page._layout(1000)[1][0][0], 'Leave meeting')
        page._finish()
        self.assertFalse(session.is_active)
        self.assertFalse(self.path.exists())
        self.app.show_menu.assert_called_once()
        page.dispose()

    def test_disconnection_saves(self):
        page, session = self.make_meeting()
        self.connection.receive.side_effect = [{'type': 'DISCONNECTED'}, None]
        page.update()
        self.assertFalse(session.is_active)
        self.assertEqual(self.path.read_text(encoding='utf-8'), 'ABC')
        self.app.show_menu.assert_called_once()
        page.update()
        self.app.show_menu.assert_called_once()

    def test_failed_save_can_be_retried(self):
        page, session = self.make_meeting()
        with patch.object(Path, 'write_text', side_effect=OSError('Denied')):
            page._finish()
        self.assertFalse(session.is_active)
        self.assertIn('Denied', page._status)
        self.app.show_menu.assert_not_called()
        page._finish()
        self.assertEqual(self.path.read_text(encoding='utf-8'), 'ABC')
        self.app.show_menu.assert_called_once()
