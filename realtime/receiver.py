"""Local signaling and optional local vision adapter. Media stays in the browser."""
import argparse
import base64
from http.client import HTTPConnection
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import re
import secrets
import threading
import webbrowser


class Receiver(ThreadingHTTPServer):
    def __init__(self,port=18742,model='',model_port=1234):
        super().__init__(('127.0.0.1',port),Handler)
        self.origin=f'http://127.0.0.1:{self.server_port}'
        self.url=self.origin+'/#'+secrets.token_hex(32)
        self.model,self.model_port=model,model_port
        self.changed=threading.Condition()
        self.reset()

    def reset(self):
        self.key=secrets.token_hex(24)
        self.offer=self.answer=None
        self.claimed=False

    def code(self):
        return f'{self.server_port}.{self.key}'

    def suggest(self,jpeg):
        image='data:image/jpeg;base64,'+base64.b64encode(jpeg).decode('ascii')
        content=[dict(type='text',text='根据当前 Android 画面，仅建议一条导航操作，限上、下、左、右、确定、菜单、返回。无法判断则输出等待。'),
                 dict(type='image_url',image_url=dict(url=image))]
        payload=dict(model=self.model,messages=[dict(role='user',content=content)],max_tokens=48)
        conn=HTTPConnection('127.0.0.1',self.model_port,timeout=12)
        try:
            conn.request('POST','/v1/chat/completions',json.dumps(payload),{'Content-Type':'application/json'})
            response=conn.getresponse()
            if response.status!=200:
                raise ValueError('model rejected request')
            data=json.loads(response.read(262144))
            return str(data['choices'][0]['message']['content']).strip()[:200]
        finally:
            conn.close()


class Handler(BaseHTTPRequestHandler):
    def log_message(self,*args):
        pass

    def respond(self,status=200,data=None,html=False):
        body=data if html else json.dumps(data).encode()
        self.send_response(status)
        self.send_header('Content-Type','text/html; charset=utf-8' if html else 'application/json')
        self.send_header('Content-Length',str(len(body)))
        self.send_header('X-Frame-Options','DENY')
        self.send_header('Cache-Control','no-store')
        self.send_header('Referrer-Policy','no-referrer')
        if self.path=='/offer' and re.fullmatch(r'http://127\.0\.0\.1:\d{1,5}',self.headers.get('Origin','')):
            self.send_header('Access-Control-Allow-Origin',self.headers['Origin'])
            self.send_header('Access-Control-Allow-Headers','Content-Type, Authorization')
            self.send_header('Access-Control-Allow-Methods','POST')
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path!='/' or 'http://'+self.headers.get('Host','')!=self.server.origin:
            return self.respond(404)
        self.respond(200,Path(__file__).with_name('receiver.html').read_bytes(),True)

    def do_OPTIONS(self):
        self.respond()

    def do_POST(self):
        s=self.server
        origin=self.headers.get('Origin','')
        offer=self.path=='/offer'
        key=s.key if offer else s.url.split('#')[1]
        if ('http://'+self.headers.get('Host','')!=s.origin or
                not re.fullmatch(r'http://127\.0\.0\.1:\d{1,5}',origin) or
                (not offer and origin!=s.origin) or
                not secrets.compare_digest(self.headers.get('Authorization','').encode(),('Bearer '+key).encode())):
            return self.respond(403)
        try:
            n=int(self.headers.get('Content-Length',0))
            if not 0<=n<=1048576:
                return self.respond(413)
            self.connection.settimeout(8)
            raw=self.rfile.read(n)
            if self.path=='/frame' and s.model and s.answer and raw.startswith(b'\xff\xd8\xff'):
                return self.respond(200,dict(suggestion=s.suggest(raw)))
            with s.changed:
                if offer:
                    if key!=s.key or s.claimed:
                        return self.respond(409)
                    data=json.loads(raw)
                    if data.get('type')!='offer' or not isinstance(data.get('sdp'),str):
                        return self.respond(400)
                    s.claimed=True
                    s.offer=data
                    s.changed.notify_all()
                    if not s.changed.wait_for(lambda:s.answer or s.key!=key,10):
                        s.reset()
                        return self.respond(408)
                    if s.key!=key:
                        return self.respond(409)
                    result=s.answer
                elif self.path=='/poll':
                    s.changed.wait_for(lambda:s.offer,1)
                    result=dict(code=s.code(),offer=s.offer,model=s.model)
                elif self.path=='/answer' and s.offer and not s.answer:
                    data=json.loads(raw)
                    if data['code']!=s.code() or data['answer']['type']!='answer':
                        return self.respond(409)
                    s.answer=data['answer']
                    s.changed.notify_all()
                    result=True
                elif self.path=='/reset':
                    s.reset()
                    s.changed.notify_all()
                    result=True
                else:
                    return self.respond(404)
            self.respond(200,result)
        except (ValueError,OSError,KeyError,IndexError,TypeError,AttributeError):
            self.respond(400)


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--port',type=int,default=18742)
    parser.add_argument('--model',default='')
    parser.add_argument('--model-port',type=int,default=1234)
    args=parser.parse_args()
    if not all(1024<=p<=65535 for p in (args.port,args.model_port)):
        parser.error('port must be 1024–65535')
    with Receiver(args.port,args.model,args.model_port) as receiver:
        print('请保持此进程运行。按 Ctrl+C 退出。')
        webbrowser.open(receiver.url)
        try:
            receiver.serve_forever()
        except KeyboardInterrupt:
            pass
