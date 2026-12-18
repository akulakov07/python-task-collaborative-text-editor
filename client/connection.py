import socket
from queue import Empty, Queue
from threading import Event, Lock, Thread

from common.protocol import receive_message, send_message


class Connection:
    def __init__(self, host, port):
        self._incoming = Queue()
        self._outgoing = Queue()
        self._closed = Event()
        self._lock = Lock()

        self._socket = socket.create_connection((host, port), timeout=3)
        self._socket.settimeout(None)

        Thread(target=self._send_messages, daemon=True).start()
        Thread(target=self._receive_messages, daemon=True).start()

    @property
    def is_connected(self):
        return not self._closed.is_set()

    def send(self, message):
        with self._lock:
            if self._closed.is_set():
                return False

            self._outgoing.put(message)
            return True

    def receive(self):
        try:
            return self._incoming.get_nowait()
        except Empty:
            return None

    def close(self):
        with self._lock:
            if self._closed.is_set():
                return

            self._closed.set()
            self._outgoing.put(None)

            try:
                self._socket.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass

    def _send_messages(self):
        try:
            while True:
                message = self._outgoing.get()

                if message is None or self._closed.is_set():
                    break

                send_message(self._socket, message)
        except (OSError, ValueError):
            pass
        finally:
            self.close()

    def _receive_messages(self):
        try:
            with self._socket.makefile("rb") as stream:
                while not self._closed.is_set():
                    message = receive_message(stream)

                    if message is None:
                        break

                    self._incoming.put(message)

                    if message["type"] == "CLOSED":
                        break
        except (OSError, ValueError):
            pass
        finally:
            self.close()
            self._socket.close()
            self._incoming.put({"type": "DISCONNECTED"})
