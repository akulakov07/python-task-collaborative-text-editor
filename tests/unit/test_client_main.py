import unittest
from unittest.mock import patch

from client.main import main


class ClientMainTests(unittest.TestCase):
    @patch('pygame.quit')
    @patch('pygame.init')
    @patch('client.main.Application')
    def test_main(self, app, init, quit_pygame):
        main()
        init.assert_called_once_with()
        app.return_value.run.assert_called_once_with()
        quit_pygame.assert_called_once_with()

    @patch('pygame.quit')
    @patch('pygame.init')
    @patch('client.main.Application')
    def test_cleanup_on_error(self, app, init, quit_pygame):
        app.return_value.run.side_effect = RuntimeError('Test')
        with self.assertRaises(RuntimeError):
            main()
        quit_pygame.assert_called_once_with()
