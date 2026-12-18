import unittest
from unittest.mock import Mock, patch

import pygame

from client import config
from client.app import Application


class ApplicationTests(unittest.TestCase):
    def setUp(self):
        targets = (
            'pygame.display.set_mode', 'pygame.display.set_caption',
            'pygame.key.start_text_input', 'pygame.key.set_repeat',
            'pygame.scrap.init', 'pygame.time.Clock', 'pygame.font.SysFont',
            'pygame.event.get', 'pygame.display.get_surface',
            'pygame.display.flip', 'client.app.load_settings',
            'client.app.save_settings',
        )
        self.mocks = {}
        for target in targets:
            patcher = patch(target)
            self.mocks[target] = patcher.start()
            self.addCleanup(patcher.stop)
        load = self.mocks['client.app.load_settings']
        load.return_value = ('localhost', 5000)
        self.app = Application()

    def test_initialization_and_settings(self):
        self.assertEqual(self.app.server_address, ('localhost', 5000))
        font = self.mocks['pygame.font.SysFont'].return_value
        self.assertIs(self.app.font, font)
        save = self.mocks['client.app.save_settings']
        save.return_value = ('localhost', 8000)
        self.app.save_server_address('localhost', 8000)
        save.assert_called_once_with('localhost', 8000)
        self.assertEqual(self.app.server_address, ('localhost', 8000))
        page = Mock()
        self.app.set_page(page)
        self.app.show_menu('Returned')
        self.assertIs(self.app._page, self.app._menu)
        self.assertEqual(self.app._menu._status, 'Returned')

    def test_clipboard_unavailable(self):
        init = self.mocks['pygame.scrap.init']
        init.side_effect = pygame.error('Unavailable')
        app = Application()
        self.assertEqual(app.server_address, ('localhost', 5000))

    def test_event_dispatch(self):
        page = Mock()
        self.app.set_page(page)
        event = pygame.event.Event(pygame.KEYDOWN, key=pygame.K_LEFT)
        self.app._handle_event(event)
        page.handle_event.assert_called_once_with(event)
        page.close.return_value = False
        self.app._handle_event(pygame.event.Event(pygame.QUIT))
        self.assertTrue(self.app._running)
        page.close.return_value = True
        self.app._handle_event(pygame.event.Event(pygame.QUIT))
        self.assertFalse(self.app._running)

    def test_resize(self):
        mode = self.mocks['pygame.display.set_mode']
        mode.reset_mock()
        event = pygame.event.Event(pygame.VIDEORESIZE, w=10, h=10)
        self.app._handle_event(event)
        mode.assert_called_once_with(
            (config.MIN_WINDOW_WIDTH, config.MIN_WINDOW_HEIGHT),
            pygame.RESIZABLE
        )
        event = pygame.event.Event(pygame.VIDEORESIZE, w=1200, h=800)
        self.app._handle_event(event)
        mode.assert_called_once()

    def test_run(self):
        page = Mock()
        page.close.return_value = True
        self.app.set_page(page)
        self.mocks['pygame.event.get'].side_effect = [
            [], [pygame.event.Event(pygame.QUIT)]
        ]
        self.app.run()
        self.assertEqual(page.update.call_count, 2)
        page.draw.assert_called_once_with(
            self.mocks['pygame.display.get_surface'].return_value
        )
        self.mocks['pygame.display.flip'].assert_called_once_with()
        page.dispose.assert_called_once_with()
        self.assertFalse(self.app._running)

    def test_run_releases_resources_on_error(self):
        page = Mock()
        page.update.side_effect = RuntimeError('Test')
        self.app.set_page(page)
        with self.assertRaises(RuntimeError):
            self.app.run()
        page.dispose.assert_called_once_with()
