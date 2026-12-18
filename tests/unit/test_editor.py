import unittest
from unittest.mock import Mock, patch

import pygame

from client import config
from client.editor import TextEditor
from client.session import Session


class TextEditorTests(unittest.TestCase):
    def setUp(self):
        self.session = Mock(spec=Session)
        self.session.is_active = True
        self.session.cursor = 2
        self.session.text = 'ABC'
        self.font = Mock()
        self.font.get_linesize.return_value = 20
        self.font.size.side_effect = lambda text: (len(text) * 10, 20)
        with patch('pygame.font.SysFont', return_value=self.font):
            self.editor = TextEditor(self.session)

    def test_keyboard(self):
        for key in (pygame.K_LEFT, pygame.K_RIGHT, pygame.K_BACKSPACE,
                    pygame.K_DELETE, pygame.K_RETURN, pygame.K_KP_ENTER,):
            event = pygame.event.Event(pygame.KEYDOWN, key=key)
            self.editor.handle_event(event)
        event = pygame.event.Event(pygame.TEXTINPUT, text='Я')
        self.editor.handle_event(event)
        self.editor.handle_event(pygame.event.Event(pygame.MOUSEMOTION))
        moves = [c.args[0] for c in self.session.move_cursor.call_args_list]
        self.assertEqual(moves, [1, 3])
        self.session.backspace.assert_called_once_with()
        self.session.delete.assert_called_once_with()
        inserted = [c.args[0] for c in self.session.insert.call_args_list]
        self.assertEqual(inserted, ['\n', '\n', 'Я'])
        self.session.is_active = False
        event = pygame.event.Event(pygame.TEXTINPUT, text='X')
        self.editor.handle_event(event)
        self.assertEqual(self.session.insert.call_count, 3)

    @patch('pygame.draw.rect')
    def test_draw_and_scroll(self, draw):
        surface = Mock()
        clip = pygame.Rect(0, 0, 200, 200)
        surface.get_clip.return_value = clip
        rect = pygame.Rect(0, 0, 50, 40)
        self.session.text = 'A\nB\n123456789\nZ'
        self.session.cursor = 13
        self.editor._blink_start = 0
        with patch('pygame.time.get_ticks', return_value=0):
            self.editor.draw(surface, rect)
        self.assertEqual(self.editor._first_row, 1)
        self.assertGreater(self.editor._scroll_x, 0)
        self.assertEqual(surface.blit.call_count, 2)
        draw.assert_called_once()
        surface.set_clip.assert_called_with(clip)

        self.session.cursor = 0
        with patch('pygame.time.get_ticks',
                   return_value=config.CURSOR_BLINK_INTERVAL):
            self.editor.draw(surface, rect)
        self.assertEqual(self.editor._first_row, 0)
        self.assertEqual(self.editor._scroll_x, 0)
        draw.assert_called_once()

    def test_resize_and_empty_rect(self):
        surface = Mock()
        surface.get_clip.return_value = pygame.Rect(0, 0, 500, 500)
        self.editor.draw(surface, pygame.Rect(0, 0, 0, 40))
        self.editor.draw(surface, pygame.Rect(0, 0, 40, 0))
        surface.blit.assert_not_called()
        self.editor._first_row = 5
        with patch('pygame.draw.rect'):
            self.editor.draw(surface, pygame.Rect(0, 0, 400, 400))
        self.assertEqual(self.editor._first_row, 0)

    def test_press_up_arrow(self):
        self.session.text = "ABCD\nABD"
        self.session.cursor = 7

        self.editor.handle_event(
            pygame.event.Event(pygame.KEYDOWN, key=pygame.K_UP))

        self.assertTrue(self.session.is_active)
        self.session.move_cursor.assert_called_once_with(2)

    def test_press_up_arrow_on_first_line(self):
        self.session.text = "ABCD\nABD"
        self.session.cursor = 3

        self.editor.handle_event(
            pygame.event.Event(pygame.KEYDOWN, key=pygame.K_UP))

        self.assertTrue(self.session.is_active)
        self.session.move_cursor.assert_called_once_with(3)

    def test_press_down_arrow(self):
        self.session.text = "ABCD\nABD"
        self.session.cursor = 2

        self.editor.handle_event(
            pygame.event.Event(pygame.KEYDOWN, key=pygame.K_DOWN))

        self.assertTrue(self.session.is_active)
        self.session.move_cursor.assert_called_once_with(7)

    def test_press_down_arrow_on_last_line(self):
        self.session.text = "ABCD\nABD"
        self.session.cursor = 7

        self.editor.handle_event(
            pygame.event.Event(pygame.KEYDOWN, key=pygame.K_DOWN))

        self.assertTrue(self.session.is_active)
        self.session.move_cursor.assert_called_once_with(7)

    def test_press_up_and_down_go_through_empty_line(self):
        self.session.text = "ABCD\n\nABD"
        self.session.cursor = 2
        self.session.move_cursor.side_effect = (
            lambda new_pos: setattr(self.session, "cursor", new_pos))

        self.editor.handle_event(
            pygame.event.Event(pygame.KEYDOWN, key=pygame.K_DOWN))
        self.editor.handle_event(
            pygame.event.Event(pygame.KEYDOWN, key=pygame.K_DOWN))
        self.editor.handle_event(
            pygame.event.Event(pygame.KEYDOWN, key=pygame.K_UP))
        self.editor.handle_event(
            pygame.event.Event(pygame.KEYDOWN, key=pygame.K_UP))

        moves = [c.args[0] for c in self.session.move_cursor.call_args_list]
        self.assertEqual([5, 8, 5, 2], moves)
