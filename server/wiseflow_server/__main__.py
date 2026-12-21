"""python -m wiseflow_server [--host 127.0.0.1] [--port 8078]."""
import argparse
import os


def main():
    import uvicorn
    parser = argparse.ArgumentParser(description='Run the local material extraction server')
    parser.add_argument('--host', default='127.0.0.1')
    parser.add_argument('--port', type=int, default=int(os.environ.get('WISEFLOW_SERVER_PORT', '8078')))
    parser.add_argument('--dashboard-url', action='store_true', help='Print the persistent dashboard access URL and exit')
    args = parser.parse_args()
    if args.dashboard_url:
        from .constant import Settings
        from .dashboard import token_for
        token, _ = token_for(Settings.from_env())
        host = '127.0.0.1' if args.host == '0.0.0.0' else args.host
        if ':' in host and not host.startswith('['):
            host = '[' + host + ']'
        print(f'http://{host}:{args.port}/dashboard?token={token}')
        return
    uvicorn.run('wiseflow_server.app:app', host=args.host, port=args.port, workers=1)


if __name__ == '__main__':
    main()
