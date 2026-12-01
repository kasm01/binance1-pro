"""Bounded append-only research journal; no trading or Telegram."""
import json,os,shutil
from pathlib import Path
class PilotJournal:
    def __init__(self,path,max_bytes=128*1024**2,min_free=2*1024**3):
        self.path=Path(path);self.path.parent.mkdir(parents=True,exist_ok=True)
        self.max_bytes=max_bytes;self.min_free=min_free
        self.f=self.path.open('x',encoding='utf-8');self.size=0
    def append(self,event,payload):
        if shutil.disk_usage(self.path.parent).free<self.min_free:raise OSError('pilot disk floor')
        line=json.dumps(dict(event=event,payload=payload),allow_nan=False,separators=(',',':'))+'\n'
        size=len(line.encode())
        if self.size+size>self.max_bytes:raise OSError('pilot journal cap')
        self.f.write(line);self.f.flush();self.size+=size
        if event in ('CANDIDATE','END'):os.fsync(self.f.fileno())
    def close(self):self.f.close()
