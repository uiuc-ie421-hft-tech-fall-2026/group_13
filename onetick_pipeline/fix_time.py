"""Refresh only the validation code in the existing FIN556 zip application."""
import zipfile
from pathlib import Path

def patch(code):
    old = "require(r['TIMESTAMP'] in (str(cap//10**6),str(cap)), 'OneTick timestamp differs from capture')"
    new = """stamp=r['TIMESTAMP']
        sec,ns=divmod(cap,10**9)
        utc=datetime.datetime.fromtimestamp(sec,datetime.timezone.utc).strftime('%Y%m%d%H%M%S')
        expected=f'{utc}.{ns:09d}'
        valid=(stamp in (str(cap//10**6),str(cap),expected,expected[:18]))
        require(valid, f"{kind} message {r['MESSAGE_ID']}: TIMESTAMP={stamp!r}, CAP_NS={cap}, expected UTC {expected}")"""
    key="'-timezone','UTC'],"
    assert code.count(old)==1 and code.count(key)==1
    return code.replace(old,new).replace(key,"'-timezone','UTC']+(['-readable_time'] if chain.startswith('PASSTHROUGH;') else []),")

if __name__=='__main__':
    with zipfile.ZipFile('fin556.pyz') as src:
        code=patch(src.read('__main__.py').decode())
        compile(code,'__main__.py','exec')
        with zipfile.ZipFile('fin556-time.pyz','x',zipfile.ZIP_DEFLATED) as dst:
            for name in src.namelist():
                dst.writestr(name,code if name=='__main__.py' else src.read(name))
