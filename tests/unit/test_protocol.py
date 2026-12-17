import json
import unittest
from io import BytesIO
from unittest.mock import Mock

from common.protocol import receive_message, send_message


class ProtocolTests(unittest.TestCase):
    def test_send_message(self):
        connection = Mock()
        message = {"type": "INSERT", "value": "А"}

        send_message(connection, message)

        expected = '{"type": "INSERT", "value": "А"}\n'
        connection.sendall.assert_called_once_with(expected.encode("utf-8"))

    def test_send_message_with_newline(self):
        connection = Mock()

        send_message(connection, {"type": "INSERT", "value": "\n"})

        data = connection.sendall.call_args.args[0]
        self.assertEqual(data.count(b"\n"), 1)
        self.assertTrue(data.endswith(b"\n"))
        self.assertEqual(json.loads(data)["value"], "\n")

    def test_send_invalid_message(self):
        connection = Mock()

        for message in (None, [], {}, {"type": ""}, {"type": 123}):
            with self.subTest(message=message):
                with self.assertRaises(ValueError):
                    send_message(connection, message)

        connection.sendall.assert_not_called()

    def test_send_connection_error(self):
        connection = Mock()
        connection.sendall.side_effect = OSError("Connection lost")

        with self.assertRaises(OSError):
            send_message(connection, {"type": "JOIN"})

    def test_receive_message(self):
        data = '{"type": "INSERT", "value": "А"}\n'.encode("utf-8")
        stream = BytesIO(data)

        message = receive_message(stream)

        self.assertEqual(message, {"type": "INSERT", "value": "А"})

    def test_receive_multiple_messages(self):
        stream = BytesIO(b'{"type": "JOIN"}\n{"type": "LEAVE"}\n')

        self.assertEqual(receive_message(stream), {"type": "JOIN"})
        self.assertEqual(receive_message(stream), {"type": "LEAVE"})
        self.assertIsNone(receive_message(stream))

    def test_receive_message_with_newline(self):
        stream = BytesIO(b'{"type": "INSERT", "value": "\\n"}\n')

        self.assertEqual(
            receive_message(stream),
            {"type": "INSERT", "value": "\n"},
        )

    def test_receive_empty_stream(self):
        self.assertIsNone(receive_message(BytesIO()))

    def test_receive_incomplete_message(self):
        for data in (b'{"type": "JOIN"}', b'{"type": "JO'):
            with self.subTest(data=data):
                with self.assertRaisesRegex(ValueError, "Incomplete message"):
                    receive_message(BytesIO(data))

    def test_receive_invalid_json(self):
        stream = BytesIO(b'{"type": }\n')

        with self.assertRaises(json.JSONDecodeError):
            receive_message(stream)

    def test_receive_invalid_utf8(self):
        stream = BytesIO(b'{"type": "\xff"}\n')

        with self.assertRaises(UnicodeDecodeError):
            receive_message(stream)

    def test_receive_invalid_message(self):
        for data in (b'null\n', b'[]\n', b'{}\n', b'{"type": ""}\n',
                     b'{"type": 123}\n'):
            with self.subTest(data=data):
                with self.assertRaises(ValueError):
                    receive_message(BytesIO(data))

    def test_receive_connection_error(self):
        stream = Mock()
        stream.readline.side_effect = OSError("Connection lost")

        with self.assertRaises(OSError):
            receive_message(stream)
