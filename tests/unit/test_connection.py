import socket
import unittest
from unittest.mock import MagicMock, call, patch

from client.connection import Connection


class ConnectionTests(unittest.TestCase):
    def setUp(self):
        self.socket = MagicMock(spec=socket.socket)
        with patch(
            'client.connection.socket.create_connection',
            return_value=self.socket
        ) as connect:
            with patch('client.connection.Thread') as thread:
                self.connection = Connection('127.0.0.1', 5000)

        connect.assert_called_once_with(('127.0.0.1', 5000), timeout=3)
        self.socket.settimeout.assert_called_once_with(None)
        self.assertEqual(thread.return_value.start.call_count, 2)

    def test_send_and_close(self):
        message = {'type': 'JOIN'}
        self.assertTrue(self.connection.is_connected)
        self.assertTrue(self.connection.send(message))
        self.assertEqual(self.connection._outgoing.get_nowait(), message)
        self.connection.close()
        self.connection.close()
        self.assertFalse(self.connection.is_connected)
        self.assertFalse(self.connection.send(message))
        self.assertIsNone(self.connection._outgoing.get_nowait())
        self.socket.shutdown.assert_called_once_with(socket.SHUT_RDWR)

    def test_shutdown_error(self):
        self.socket.shutdown.side_effect = OSError()
        self.connection.close()
        self.assertFalse(self.connection.is_connected)

    @patch('client.connection.send_message')
    def test_sender_order(self, send):
        first = {'type': 'INSERT'}
        second = {'type': 'DELETE'}
        self.connection.send(first)
        self.connection.send(second)
        self.connection._outgoing.put(None)
        self.connection._send_messages()
        self.assertEqual(send.call_args_list, [
            call(self.socket, first), call(self.socket, second)
        ])
        self.assertFalse(self.connection.is_connected)

    @patch('client.connection.send_message')
    def test_sender_closed(self, send):
        self.connection.send({'type': 'INSERT'})
        self.connection.close()
        self.connection._send_messages()
        send.assert_not_called()

    @patch('client.connection.send_message', side_effect=OSError())
    def test_sender_error(self, send):
        self.connection.send({'type': 'INSERT'})
        self.connection._send_messages()
        self.assertFalse(self.connection.is_connected)

    @patch('client.connection.receive_message')
    def test_receiver_order(self, receive):
        first = {'type': 'INSERT'}
        second = {'type': 'CLOSED'}
        receive.side_effect = [first, second]
        self.assertIsNone(self.connection.receive())
        self.connection._receive_messages()
        self.assertEqual(self.connection.receive(), first)
        self.assertEqual(self.connection.receive(), second)
        self.assertEqual(self.connection.receive(), {'type': 'DISCONNECTED'})
        self.assertIsNone(self.connection.receive())
        self.assertFalse(self.connection.is_connected)
        self.socket.close.assert_called_once_with()

    @patch('client.connection.receive_message', return_value=None)
    def test_receiver_eof(self, receive):
        self.connection._receive_messages()
        self.assertEqual(self.connection.receive(), {'type': 'DISCONNECTED'})
        self.socket.close.assert_called_once_with()

    @patch('client.connection.receive_message', side_effect=ValueError())
    def test_receiver_invalid_message(self, receive):
        self.connection._receive_messages()
        self.assertFalse(self.connection.is_connected)
        self.assertEqual(self.connection.receive(), {'type': 'DISCONNECTED'})

    @patch('client.connection.receive_message')
    def test_receiver_already_closed(self, receive):
        self.connection.close()
        self.connection._receive_messages()
        receive.assert_not_called()
        self.socket.close.assert_called_once_with()
