import unittest
from unittest.mock import Mock

from client.connection import Connection
from client.session import Session
from common.document import Document


class SessionTests(unittest.TestCase):
    def setUp(self):
        self.connection = Mock(spec=Connection)
        self.connection.send.return_value = True
        self.connection.receive.return_value = None
        self.response = {
            'type': 'CREATED', 'room_id': 'room', 'client_id': 'client',
            'snapshot': Document.from_text('ABC').to_snapshot(),
        }
        self.session = Session(self.connection, self.response)

    def receive(self, *messages):
        self.connection.receive.side_effect = [*messages, None]
        self.session.update()

    def test_initial_state(self):
        self.assertEqual(self.session.room_id, 'room')
        self.assertTrue(self.session.is_owner)
        self.assertTrue(self.session.is_active)
        self.assertIsNone(self.session.error)
        self.assertEqual(self.session.text, 'ABC')
        self.assertEqual(self.session.confirmed_text, 'ABC')
        self.assertEqual(self.session.cursor, 0)
        self.response['type'] = 'JOINED'
        self.assertFalse(Session(self.connection, self.response).is_owner)
        self.response['type'] = 'ERROR'
        with self.assertRaises(ValueError):
            Session(self.connection, self.response)

    def test_cursor_bounds(self):
        self.session.move_cursor(100)
        self.assertEqual(self.session.cursor, 3)
        self.session.move_cursor(-1)
        self.assertEqual(self.session.cursor, 0)

    def test_optimistic_insert_and_confirmation(self):
        self.session.move_cursor(1)
        self.session.insert('XY')
        self.assertEqual(self.session.text, 'AXYBC')
        self.assertEqual(self.session.confirmed_text, 'ABC')
        self.assertEqual(self.session.cursor, 3)
        calls = self.connection.send.call_args_list
        first, second = [c.args[0] for c in calls]
        self.assertEqual(first['after_id'], 'initial:1')
        self.assertEqual(second['after_id'], first['id'])
        self.receive(dict(first, client_id='client'))
        self.assertEqual(self.session.confirmed_text, 'AXBC')
        self.assertEqual(self.session.text, 'AXYBC')
        self.receive(dict(second, client_id='client'))
        self.assertEqual(self.session.confirmed_text, 'AXYBC')
        self.assertEqual(self.session.cursor, 3)

    def test_remote_insert_with_pending(self):
        self.session.move_cursor(1)
        self.session.insert('X')
        operation = self.connection.send.call_args.args[0]
        self.receive({
            'type': 'INSERT', 'client_id': 'other', 'id': 'other:1',
            'after_id': 'initial:1', 'value': 'Y',
        })
        self.assertEqual(self.session.confirmed_text, 'AYBC')
        self.assertEqual(self.session.text, 'AXYBC')
        self.receive(dict(operation, client_id='client'))
        self.assertEqual(self.session.confirmed_text, 'AXYBC')

    def test_remote_delete_cursor_anchor(self):
        self.session.move_cursor(2)
        self.receive({
            'type': 'DELETE', 'client_id': 'other', 'id': 'initial:2'
        })
        self.assertEqual(self.session.text, 'AC')
        self.assertEqual(self.session.cursor, 1)

    def test_backspace_and_delete(self):
        self.session.backspace()
        self.connection.send.assert_not_called()
        self.session.move_cursor(2)
        self.session.backspace()
        self.assertEqual(self.session.text, 'AC')
        self.assertEqual(self.session.cursor, 1)
        self.session.delete()
        self.assertEqual(self.session.text, 'A')
        self.assertEqual(self.session.confirmed_text, 'ABC')
        self.session.delete()
        self.assertEqual(self.connection.send.call_count, 2)
        operations = [c.args[0] for c in self.connection.send.call_args_list]
        self.receive(*(dict(op, client_id='client') for op in operations))
        self.assertEqual(self.session.confirmed_text, 'A')

    def test_send_rejected(self):
        self.connection.send.return_value = False
        self.session.insert('X')
        self.session.move_cursor(1)
        self.session.backspace()
        self.assertEqual(self.session.text, 'ABC')
        self.assertEqual(self.session.cursor, 1)

    def test_close_discards_pending(self):
        self.session.insert('X')
        self.session.close()
        self.session.close()
        self.session.insert('Y')
        self.assertFalse(self.session.is_active)
        self.assertEqual(self.session.text, 'ABC')
        self.assertEqual(self.session.cursor, 0)
        self.connection.close.assert_called_once_with()
        self.connection.send.assert_called_once()

    def test_server_closed(self):
        self.session.insert('X')
        self.receive({'type': 'CLOSED'})
        self.assertFalse(self.session.is_active)
        self.assertEqual(self.session.text, 'ABC')

    def test_server_error(self):
        self.receive({'type': 'ERROR', 'message': 'Invalid operation'})
        self.assertFalse(self.session.is_active)
        self.assertEqual(self.session.error, 'Invalid operation')

    def test_unexpected_confirmation(self):
        self.receive({
            'type': 'DELETE', 'client_id': 'client', 'id': 'initial:1'
        })
        self.assertFalse(self.session.is_active)
        self.assertEqual(self.session.confirmed_text, 'ABC')
        self.assertEqual(
            self.session.error, 'Unexpected operation confirmation'
        )

    def test_unknown_message(self):
        self.receive({'type': 'UNKNOWN'})
        self.assertFalse(self.session.is_active)
        self.assertEqual(self.session.error, 'Unknown message type')
