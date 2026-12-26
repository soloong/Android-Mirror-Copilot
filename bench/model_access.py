"""Local MLX tool selection and guarded execution through the Python MCP SDK.

Only an exact expected read is executed. Neither tool results nor user data
are put into the model prompt. Uses the isolated 1.2.0 smoke app and its read-only credential only.
"""
import asyncio
import json
from pathlib import Path
import re
import sys
import time
from statistics import median

import mcp
from mlx_lm import load,generate

ROOT=Path(__file__).resolve().parents[1]
CASES=[
    ('列出当前打开的所有投屏窗口。','mirror_windows'),
    ('列出所有通过 ADB 连接的 Android 设备。','mirror_devices'),
    ('查询当前投屏的连接状态和控制模式。','mirror_status'),
    ('读一下当前投屏里所有可见文字。','mirror_ocr'),
    ('请查找屏幕上“设置”这两个字的位置。','mirror_find_text'),
    ('给我一张当前投屏的截图。','mirror_screenshot'),
    ('查看当前控件树和焦点。','mirror_ui_state'),
    ('检查投屏的视频帧和延迟情况。','mirror_stream_health'),
]
def select(model,tokenizer,tools,guide,query):
    messages=[{'role':'system','content':guide+'\n请为用户选择一个最合适的工具，使用工具调用格式，只填写必要参数。'},
              {'role':'user','content':query}]
    prompt=tokenizer.apply_chat_template(messages,tools=tools,tokenize=False,add_generation_prompt=True,enable_thinking=False)
    t=time.monotonic()
    output=generate(model,tokenizer,prompt=prompt,max_tokens=96,verbose=False)
    ms=round(1000*(time.monotonic()-t),1)
    m=re.search(r'<tool_call>\s*(.*?)\s*</tool_call>',output,re.S)
    try:
        obj=json.loads(m.group(1) if m else output.strip())
        return obj.get('name'),obj.get('arguments',{}),ms
    except (ValueError,AttributeError):
        return None,None,ms


async def main():
    model,tokenizer=load(sys.argv[1])
    config=mcp.StdioServerParameters(command='/usr/bin/python3',
        args=['-B',str(ROOT/'copilot_mcp.py'),'--lite'],env={'ANDROID_MIRROR_SMOKE':'1'})
    async with mcp.stdio_client(config) as streams:
        async with mcp.ClientSession(*streams) as lite:
            info=await lite.initialize()
            catalog=(await lite.list_tools()).tools
            tools=[{'type':'function','function':dict(name=t.name,description=t.description,
                    parameters=t.input_schema)} for t in catalog]
            print(Path(sys.argv[1]).name,'lite catalog',len(tools),flush=True)
            current=json.loads((await lite.call_tool('mirror_status',{})).content[0].text)['stream']
            if not current or current['serial']!=sys.argv[2]:
                raise RuntimeError('Target Pad not streaming')
            ok=executed=0
            times=[]
            for query,want in CASES:
                name,args,ms=select(model,tokenizer,tools,info.instructions,query)
                times.append(ms)
                selected=name==want
                ok+=selected
                outcome='skipped'
                if selected and isinstance(args,dict):
                    args=args.copy()
                    if args.get('window_id')=='main':args.pop('window_id')
                    expected={'text':'设置'} if want=='mirror_find_text' else {}
                    if args==expected:
                        # Use the existing live session only for known safe reads.
                        s=json.loads((await lite.call_tool('mirror_status',{})).content[0].text)['stream']
                        if not s or s['session']!=current['session']:raise RuntimeError('session changed')
                        reply=await lite.call_tool(want,args)
                        if not reply.is_error:
                            executed+=1
                            outcome='read OK'
                        else:outcome='read error'
                print(want,'=>',name,args,ms,outcome,flush=True)
            print('selection',ok,'executed',executed,'of',len(CASES),'median generation ms',round(median(times),1),flush=True)


if __name__=='__main__':asyncio.run(main())
