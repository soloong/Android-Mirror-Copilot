"""Optional portable launcher settings. Paths never come from HTTP requests."""
import json
from pathlib import Path
import subprocess
import sys

CONFIG=Path.home()/'.android-web-mirror'/'portable-paths.json'


def read():
    try:
        data=json.loads(CONFIG.read_text(encoding='utf-8'))
        return {k:data[k] for k in ('python','adb','scrcpy') if isinstance(data.get(k),str) and data[k]}
    except (OSError,ValueError,AttributeError):
        return {}


def edit(defaults):
    from localization import translator
    tr = translator()
    import tkinter as tk
    from tkinter import filedialog
    root=tk.Tk()
    root.title(tr('Mirror Copilot for Android · 环境设置'))
    root.configure(bg='#1a2232',padx=24,pady=18)
    root.columnconfigure(2,weight=1)
    def label(text,row,column=0,span=4,color='#e3ebff'):
        tk.Label(root,text=text,bg='#1a2232',fg=color,justify='left',wraplength=560).grid(
            row=row,column=column,columnspan=span,sticky='w',pady=6)
    label(tr('自定义路径均为可选项。投屏需要 ADB，默认自动查找。'),0)
    saved=read()
    entries={}
    modes={}
    note=tk.StringVar(value=tr('使用默认配置无需手填。下一步可跳过 CLI、MCP 和语音授权。'))
    def row(n,key,name,hint,summary):
        label(name,n,span=1)
        mode=modes[key]=tk.BooleanVar(value=bool(saved.get(key)))
        var=entries[key]=tk.StringVar(value=saved.get(key,''))
        switch=tk.Frame(root,bg='#1a2232')
        switch.grid(row=n,column=1,padx=8)
        field=tk.Entry(root,textvariable=var,width=33,bg='#121a28',fg='white',insertbackground='white')
        info=tk.Label(root,text=summary,bg='#1a2232',fg='#e3ebff')
        def choose():
            path=filedialog.askopenfilename(parent=root)
            if path:var.set(path)
        browse=tk.Button(root,text=tr('浏览…'),command=choose)
        def toggle(*_):
            if mode.get():
                info.grid_remove()
                field.grid(row=n,column=2,sticky='ew',padx=6)
                browse.grid(row=n,column=3)
            else:
                field.grid_remove()
                browse.grid_remove()
                info.grid(row=n,column=2,columnspan=2,sticky='w')
            note.set(tr('自定义路径可选，保存前可检测环境。'))
        for value,text in [(False,tr('默认')),(True,tr('自己指定'))]:
            tk.Radiobutton(switch,text=text,variable=mode,value=value,selectcolor='#43557c',
                           bg='#1a2232',fg='white',activebackground='#33476c',activeforeground='white').pack(side='left')
        mode.trace_add('write',toggle)
        toggle()
        label(hint,n+1,1,3,'#abcaff')
    row(1,'adb','ADB',tr('推荐 Platform-Tools 36.0.0 · ADB 1.0.41'),
        tr('已自动找到 ADB') if defaults['adb'] else tr('未找到 ADB，请指定路径'))
    row(3,'python','Python',tr('推荐 Python 3.12.15'),tr('使用启动器的 Python'))
    row(5,'scrcpy','scrcpy',tr('推荐 scrcpy 3.3.1'),tr('使用内置 scrcpy-server'))
    tk.Label(root,textvariable=note,bg='#1a2232',fg='#ffdbab',wraplength=540).grid(row=7,columnspan=4,pady=10)
    def reset():
        for mode in modes.values():
            mode.set(False)
    def verify(save):
        paths={k:v.get().strip() for k,v in entries.items() if modes[k].get()}
        for key,path in paths.items():
            if not path:
                note.set(tr('请指定 ')+key+tr(' 的路径，或切回「默认」。'))
                return
        if not paths.get('adb',defaults['adb']):
            note.set(tr('未找到 ADB，请选择「自己指定」并浏览选择 adb。'))
            return
        args=[paths.get('python',defaults['python']),'-E','-s','-B',str(Path(__file__).with_name('server.py')),
              '--check-environment','--adb',paths.get('adb',defaults['adb'])]
        if 'scrcpy' in paths:args.extend(['--scrcpy',paths['scrcpy']])
        try:
            result=subprocess.run(args,capture_output=True,text=True,timeout=12)
            if result.returncode or not result.stdout.startswith('OK '):
                note.set(result.stderr[-220:] or tr('检测失败，请检查所选文件'))
                return
            note.set(result.stdout.strip())
            if save:
                CONFIG.parent.mkdir(exist_ok=True,mode=0o700)
                CONFIG.write_text(json.dumps(paths),encoding='utf-8')
                root.destroy()
        except (OSError,subprocess.SubprocessError) as error:
            note.set(str(error))
    tk.Button(root,text=tr('全部用默认'),command=reset).grid(row=8,column=2)
    tk.Button(root,text=tr('取消'),command=root.destroy).grid(row=8,column=0)
    tk.Button(root,text=tr('检测环境'),command=lambda:verify(False)).grid(row=8,column=1)
    tk.Button(root,text=tr('保存并继续'),command=lambda:verify(True)).grid(row=8,column=3)
    root.mainloop()
