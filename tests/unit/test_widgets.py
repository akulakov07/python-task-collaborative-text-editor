import unittest
from unittest.mock import Mock, patch

import pygame

from client.widgets import TextField


class TextFieldTests(unittest.TestCase):
    def key(self, field, key, mod=0):
        event = pygame.event.Event(pygame.KEYDOWN, key=key, mod=mod)
        field.handle_event(event)

    def test_editing(self):
        field = TextField('ABC')
        self.key(field, pygame.K_LEFT)
        self.key(field, pygame.K_BACKSPACE)
        self.assertEqual(field.text, 'AC')
        self.key(field, pygame.K_DELETE)
        self.assertEqual(field.text, 'A')
        self.key(field, pygame.K_RIGHT)
        field.handle_event(pygame.event.Event(pygame.TEXTINPUT, text='Я'))
        self.assertEqual(field.text, 'AЯ')
        for _ in range(3):
            self.key(field, pygame.K_LEFT)
        self.key(field, pygame.K_BACKSPACE)
        self.assertEqual(field.text, 'AЯ')

    def test_invalid_input(self):
        with self.assertRaises(ValueError):
            TextField('a\n')
        field = TextField('ABC')
        for text in ('X\nY', '\t', '\0', ''):
            field.handle_event(pygame.event.Event(pygame.TEXTINPUT, text=text))
        self.assertEqual(field.text, 'ABC')
        field.handle_event(pygame.event.Event(pygame.MOUSEMOTION))

    @patch('pygame.scrap.get')
    def test_paste(self, get):
        field = TextField()
        for data in (b'ABC\0', b'X\nY\0', None):
            get.return_value = data
            self.key(field, pygame.K_v, pygame.KMOD_CTRL)
        self.key(field, pygame.K_v)
        self.assertEqual(field.text, 'ABC')
        self.assertEqual(get.call_count, 3)

    @patch('pygame.draw.rect')
    def test_draw(self, draw):
        field = TextField('ABCDE')
        surface = Mock()
        clip = pygame.Rect(0, 0, 200, 100)
        surface.get_clip.return_value = clip
        font = Mock()
        font.size.return_value = (100, 20)
        font.get_height.return_value = 20
        font.render.return_value.get_height.return_value = 20
        rect = pygame.Rect(0, 0, 80, 40)
        field.draw(surface, font, rect, True)
        self.assertEqual(draw.call_count, 3)
        field.draw(surface, font, rect, False)
        self.assertEqual(draw.call_count, 5)
        surface.set_clip.assert_called_with(clip)
        self.assertEqual(surface.blit.call_count, 2)
