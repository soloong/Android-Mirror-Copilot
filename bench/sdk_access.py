"""Independent Python MCP SDK clients. Use a temporary HOME and no devices."""
import asyncio
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from urllib.parse import parse_qs, urlsplit
from urllib.request import Request, urlopen

import mcp
import httpx2
from mcp.client.streamable_http import streamable_http_client

ROOT=Path(__file__).resolve().parents[1]


async def probe(transport,count,profile):
    async with transport as streams:
        async with mcp.ClientSession(*streams[:2]) as session:
            info=await session.initialize()
            tools=(await session.list_tools()).tools
            assert len(tools)==count
            if profile!='ocr':
                status=await session.call_tool('mirror_status',{})
                assert json.loads(status.content[0].text)['stream'] is None
            print(profile,info.server_info.version,len(tools),'OK',flush=True)


async def main():
    with tempfile.TemporaryDirectory() as tmp:
        env=dict(os.environ,HOME=tmp,USERPROFILE=tmp)
        python='/usr/bin/python3'
        proc=subprocess.Popen([python,'-B','server.py','--desktop-ocr','--adb','unused'],
                              cwd=ROOT,env=env,text=True,stdout=subprocess.PIPE)
        try:
            url=urlsplit(proc.stdout.readline().strip().split('=',1)[1])
            origin='http://'+url.netloc
            def admin(path,**args):
                req=Request(origin+'/agent/'+path,json.dumps(args).encode(),
                            {'X-Mirror-Token':parse_qs(url.fragment)['token'][0]})
                with urlopen(req,timeout=12) as r:return json.load(r)
            for name,count in [('lite',8),('full',50),('ocr',3)]:
                entry='ocr_mcp.py' if name=='ocr' else 'copilot_mcp.py'
                args=['-B',str(ROOT/entry)]+(['--lite'] if name=='lite' else [])
                config=mcp.StdioServerParameters(command=python,args=args,env={'HOME':tmp})
                await probe(mcp.stdio_client(config),count,name)
                assert admin('check',profile=name)['tools']==count
            admin('http',action='enable')
            token=admin('http',action='copy')['token']
            async with httpx2.AsyncClient(headers={'Authorization':'Bearer '+token},trust_env=False) as http:
                await probe(streamable_http_client(origin+'/agent/mcp',http_client=http,terminate_on_close=False),8,'http')
            admin('http',action='disable')
        finally:
            proc.terminate()
            proc.wait(timeout=10)


if __name__=='__main__':asyncio.run(main())
