"""Window permissions. All mutations and use run under diagnostics.input_lock."""
import time

LABELS = {'matrix':'显示环境矩阵','files':'本机文件传输','shell':'ADB Shell', 'python':'Python', 'record':'录屏'}
LIFETIME = 900


class Grants:
    def __init__(self, app):
        self.app = app
        self.entries = {}

    def scope(self):
        app = self.app
        session = app.session
        active = session and not session.closed
        return (app.diagnostics.owner['revision'], session.serial if active else app.selection or app.selected_serial,
                session.id if active else None)

    def snapshot(self):
        with self.app.diagnostics.input_lock:
            scope = self.scope()
            now = time.monotonic()
            return {key: max(1,int(end-now)) for key,(context,end) in self.entries.items()
                    if context == scope and end>now}

    def update(self,event):
        app = self.app
        with app.diagnostics.input_lock:
            app.diagnostics.require_owner(event)
            key, enabled = event.get('capability'),event.get('enabled')
            if not isinstance(key,str) or key not in LABELS or type(enabled) is not bool:
                raise ValueError('无效授权选项')
            scope = self.scope()
            if not scope[1] or scope[1:]!=(event.get('serial'),event.get('session')) or app.connecting or app.closing:
                raise ValueError('请先选择设备并核对当前会话')
            if enabled:
                if key=='python' and (not app.python_path or app.diagnostics.owner['mode']!='test'):
                    raise PermissionError('请先指定本机脚本并切换到自动测试')
                if key=='matrix' and (not scope[2] or app.diagnostics.owner['mode']!='test'):
                    raise PermissionError('自动测试模式下才允许环境矩阵')
                if key=='files' and (not scope[2] or app.diagnostics.owner['mode']!='test'):
                    raise PermissionError('本机文件传输需要投屏并开启自动测试')
                if key=='record' and not scope[2]:
                    raise ValueError('录屏授权需要当前投屏')
                self.entries[key] = (scope,time.monotonic()+LIFETIME)
            else:
                self.entries.pop(key,None)
                if key=='record' and app.session:
                    app.session.recorder.stop()
                elif key=='python':
                    app.cancel_python_script()
                elif key=='shell':
                    app.test_scripts.cancel()
            diag=app.diagnostics
            row=diag.begin(event,scope[1],'permission',dict(capability=key,enabled=enabled))
            diag.finish(row,'changed','已授权' if enabled else '已撤销',enqueue=False)
            return self.snapshot()

    def require(self,key):
        if key not in self.snapshot():
            raise PermissionError('需要在当前窗口的「操作授权」中单独允许 '+LABELS[key])

    def expire(self):
        with self.app.diagnostics.input_lock:
            current=self.snapshot()
            for key in set(self.entries)-set(current):
                self.entries.pop(key,None)
                if key=='record' and self.app.session:
                    self.app.session.recorder.stop()
                if key=='python':
                    self.app.cancel_python_script()


# Report downloads use an allowlist. Keep numeric measurements and booleans,
# never raw strings, unexpected field names, OCR hits or embedded screenshots.
METRICS=frozenset('sampled main_ms secondary_ms main_frame secondary_frame secondary_minus_main_ms passed matched elapsed_ms attempts index total succeeded failed skipped finished_ms captured frame geometry_version displayed_ms operation_to_bridge_ms operation_to_display_ms pixels changed_pixels tolerance width height min_score border_coverage fill center box count unique clipped x y mean_delta max_delta skew_ms ratio score received_ms finished_ms duration_ms sequence action key limit'.split())
ENUMS={'kind':frozenset('permission ownership key touch link shell adb-shell python record mark'.split()),
       'status':frozenset('pending sent changed failed adb_returned passed skipped timeout completed'.split())}
GROUPS=frozenset('steps checks candidates matches operations boxes margins result focus main secondary'.split())


def public_report(value):
    if isinstance(value,list):
        return [public_report(i) for i in value if isinstance(i,(dict,list,int,float))]
    if isinstance(value,dict):
        result={k:v for k,v in value.items() if k in ENUMS and isinstance(v,str) and v in ENUMS[k]}
        result.update({k:public_report(v) for k,v in value.items()
                if (k in METRICS and isinstance(v,(int,float,list))) or
                   (k in GROUPS and isinstance(v,(dict,list)))})
        return result
    return value if isinstance(value,(int,float)) else None
