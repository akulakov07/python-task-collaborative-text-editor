import argparse

from server.server import EditorServer


def main(args=None):
    parser = argparse.ArgumentParser(
        description="Collaborative text editor server"
    )
    parser.add_argument("--host", default="0.0.0.0")
    parser.add_argument("--port", type=int, default=5000)
    options = parser.parse_args(args)

    with EditorServer((options.host, options.port)) as server:
        host, port = server.server_address
        print(f"Server started on {host}:{port}")

        try:
            server.serve_forever()
        except KeyboardInterrupt:
            print("Server stopped")


if __name__ == "__main__":
    main()
