import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from client import config
from client.settings import load_settings, save_settings


class SettingsTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / 'settings.json'
        patcher = patch('client.config.SETTINGS_PATH', self.path)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_save_and_load(self):
        result = save_settings(' localhost ', 8000)
        self.assertEqual(result, ('localhost', 8000))
        self.assertEqual(json.loads(self.path.read_text(encoding='utf-8')), {
            'host': 'localhost', 'port': 8000
        })
        self.assertEqual(load_settings(), ('localhost', 8000))

    def test_missing_or_invalid_file(self):
        defaults = (config.DEFAULT_HOST, config.DEFAULT_PORT)
        self.assertEqual(load_settings(), defaults)
        for text in ('{', '[]', '{}', '{"host": "", "port": 1}'):
            with self.subTest(text=text):
                self.path.write_text(text, encoding='utf-8')
                self.assertEqual(load_settings(), defaults)

    def test_invalid_address(self):
        for host, port in ((None, 1), (' ', 1), ('a\n', 1), ('a', True),
                           ('a', 0), ('a', 65536), ('a', '5000')):
            with self.subTest(host=host, port=port):
                with self.assertRaises(ValueError):
                    save_settings(host, port)
        self.assertFalse(self.path.exists())
