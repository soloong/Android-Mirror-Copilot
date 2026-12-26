"""Stable Codex stdio entry point for the most recently started Mirror Copilot for Android."""
import json
import sys
from pathlib import Path
from urllib.error import URLError
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener
from mirror_mcp import VERSION, PROTOCOL_VERSIONS, TOOLS


MCP_DIRECTORY = Path.home() / '.android-web-mirror'


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def main():
    opener = build_opener(ProxyHandler({}), NoRedirect())
    for line in sys.stdin:
        try:
            message = json.loads(line)
            method = message.get('method')
            if 'id' not in message:
                continue  # The HTTP endpoint is stateless.
            if method == 'initialize':
                version = message.get('params', {}).get('protocolVersion', '2025-11-25')
                if version not in PROTOCOL_VERSIONS:
                    version = PROTOCOL_VERSIONS[0]
                response = {'jsonrpc': '2.0', 'id': message['id'], 'result': {
                    'protocolVersion': version, 'capabilities': {'tools': {}},
                    'serverInfo': {'name': 'android_copilot', 'version': VERSION},
                }}
            elif method in ('tools/list', 'ping'):
                result = {'tools': TOOLS} if method == 'tools/list' else {}
                response = {'jsonrpc': '2.0', 'id': message['id'], 'result': result}
            else:
                response = forward(opener, message)
            print(json.dumps(response, ensure_ascii=False), flush=True)
        except (ValueError, AttributeError):
            print('{"jsonrpc":"2.0","id":null,"error":{"code":-32600,"message":"Invalid request"}}', flush=True)


def forward(opener, message, path=None):
    try:
        # Resolve on every call so the existing Codex connection survives service restarts.
        connection = json.loads((path or MCP_DIRECTORY / 'connection.json').read_text(encoding='utf-8'))
        port, token = connection['port'], connection['token']
        if type(port) is not int or not 1 <= port <= 65535 or not isinstance(token, str):
            raise ValueError('invalid local connection')
        address = f'http://127.0.0.1:{port}/mcp'
        headers = {'Authorization': 'Bearer ' + token, 'Content-Type': 'application/json',
                   'Accept': 'application/json, text/event-stream'}
        with opener.open(Request(address, json.dumps(message).encode('utf-8'), headers), timeout=180 if path else 40) as response:
            return json.load(response)
    except (URLError, OSError, ValueError, KeyError):
        return {'jsonrpc': '2.0', 'id': message['id'], 'error': {
            'code': -32000, 'message': 'Mirror Copilot for Android 未连接，请打开应用并检查投屏服务。',
        }}


if __name__ == '__main__':
    main()
