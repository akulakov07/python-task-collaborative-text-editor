import json

from client import config


def _validate_address(host, port):
    if not isinstance(host, str) or not host.strip():
        raise ValueError("Invalid server address")

    if not host.isprintable():
        raise ValueError("Invalid server address")

    if type(port) is not int or not 1 <= port <= 65535:
        raise ValueError("Invalid server port")

    return host.strip(), port


def load_settings():
    try:
        text = config.SETTINGS_PATH.read_text(encoding="utf-8")
        data = json.loads(text)

        return _validate_address(data["host"], data["port"])
    except (OSError, ValueError, KeyError, TypeError):
        return config.DEFAULT_HOST, config.DEFAULT_PORT


def save_settings(host, port):
    host, port = _validate_address(host, port)

    data = {
        "host": host,
        "port": port,
    }

    text = json.dumps(data, indent=4)
    config.SETTINGS_PATH.write_text(text, encoding="utf-8")

    return host, port
