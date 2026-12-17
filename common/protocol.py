import json


def send_message(connection, message):
    _validate_message(message)

    data = json.dumps(message, ensure_ascii=False) + "\n"
    connection.sendall(data.encode("utf-8"))


def receive_message(stream):
    line = stream.readline()

    if not line:
        return None

    if not line.endswith(b"\n"):
        raise ValueError("Incomplete message")

    message = json.loads(line.decode("utf-8"))
    _validate_message(message)

    return message


def _validate_message(message):
    if not isinstance(message, dict):
        raise ValueError("Message must be a dictionary")

    message_type = message.get("type")

    if not isinstance(message_type, str) or not message_type:
        raise ValueError("Invalid message type")
