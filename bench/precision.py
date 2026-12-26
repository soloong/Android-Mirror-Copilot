"""Compare two Mirror source trees using only a simulated control socket."""
import base64
import json
import subprocess
import sys
from pathlib import Path
from unittest.mock import Mock


def capture(root):
    sys.path.insert(0,root)
    import server
    import mirror_mcp
    app=server.App('unused','unused')
    session=app.session=server.Session(app,'fixture')
    session.control=Mock()
    app.diagnostics.ownership(dict(client_id='measurement',owner_revision=0,mode='test'))
    frame=dict(width=1600,height=960,image_width=960,image_height=576,frame=5,
               data=base64.b64encode(bytes.fromhex('ffd8ff00')).decode(),
               geometry_version=1,captured=1000,displayed_ms=1012,
               received_ms=1003,pts_us=50000,stream_frame=6)
    session.screenshots.read=Mock(return_value=frame)
    def call(name,**args):
        r=mirror_mcp.call_tool(app,'mirror_'+name,args)
        assert not r.get('isError'),r
        return json.loads(r['content'][-1]['text'])
    shot=call('screenshot')['screenshot_id']
    for x,y in [(0,0),(959,575),(480,288),(600,300)]:
        call('tap',screenshot_id=shot,x=x,y=y)
    call('swipe',screenshot_id=shot,x=1,y=575,end_x=959,end_y=0,duration_ms=100)
    op=call('press_keys',keys=[19,20,21,22,23,4,66,82],interval_ms=0)['operations'][-1]
    at=app.diagnostics.completed_input(session,op)
    frame.update(frame=7,captured=at+17,received_ms=at+18,displayed_ms=at+21)
    result=call('screenshot',after_operation=op,after_screenshot=shot)
    assert result['operation_to_bridge_ms']==17 and result['displayed_ms']==at+21
    app.diagnostics.shutdown.set()
    print(json.dumps([c.args[0].hex() for c in session.control.sendall.call_args_list]))


if __name__=='__main__':
    if len(sys.argv)==2:
        capture(str(Path(sys.argv[1]).resolve()))
    else:
        old,new=[json.loads(subprocess.check_output([sys.executable,'-B',__file__,arg]))
                 for arg in sys.argv[1:]]
        assert old and old==new
        print(len(old),'identical socket writes, bridge +17 ms, display +21 ms')
