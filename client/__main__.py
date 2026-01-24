import argparse
import asyncio
from client.cowork_client import CoworkClient


def main():
    parser = argparse.ArgumentParser(description="Cowork Client")
    parser.add_argument("--server", default="http://localhost:8000", help="Server URL")
    parser.add_argument("--session", required=True, help="Session ID")
    parser.add_argument("--interval", type=float, default=1.0, help="Poll interval (seconds)")
    parser.add_argument("--local-auth", action="store_true", help="Use local terminal auth instead of remote web auth")
    args = parser.parse_args()

    client = CoworkClient(args.server, args.session, args.interval, use_remote_auth=not args.local_auth)

    try:
        asyncio.run(client.run())
    except KeyboardInterrupt:
        print("\nStopping...")
        client.stop()


if __name__ == "__main__":
    main()
