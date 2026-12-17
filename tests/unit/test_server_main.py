import unittest
from io import StringIO
from unittest.mock import patch

from server.main import main


class ServerMainTests(unittest.TestCase):
    @patch("builtins.print")
    @patch("server.main.EditorServer")
    def test_default_arguments(self, server_class, output):
        server = server_class.return_value.__enter__.return_value
        server.server_address = ("0.0.0.0", 5000)

        main([])

        server_class.assert_called_once_with(("0.0.0.0", 5000))
        server.serve_forever.assert_called_once_with()
        server_class.return_value.__exit__.assert_called_once()
        output.assert_called_once_with("Server started on 0.0.0.0:5000")

    @patch("builtins.print")
    @patch("server.main.EditorServer")
    def test_keyboard_interrupt(self, server_class, output):
        server = server_class.return_value.__enter__.return_value
        server.server_address = ("127.0.0.1", 8000)
        server.serve_forever.side_effect = KeyboardInterrupt

        main(["--host", "127.0.0.1", "--port", "8000"])

        server_class.assert_called_once_with(("127.0.0.1", 8000))
        server.serve_forever.assert_called_once_with()
        server_class.return_value.__exit__.assert_called_once()
        output.assert_any_call("Server stopped")

    @patch("server.main.EditorServer")
    def test_invalid_port(self, server_class):
        with patch("sys.stderr", StringIO()):
            with self.assertRaises(SystemExit) as error:
                main(["--port", "abc"])

        self.assertEqual(error.exception.code, 2)
        server_class.assert_not_called()
