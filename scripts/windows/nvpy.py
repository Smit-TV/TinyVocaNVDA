"""NVDA's own program in python.exe, saying where it hangs."""
import sys, faulthandler, os, time, threading
R=os.environ["TVF_WIN"]  # build/win as Windows sees it
out=open(R+r"\hang.txt","w"); faulthandler.enable(out); faulthandler.dump_traceback_later(int(os.environ.get("HANG","15")),repeat=True,file=out)
app=R+r"\nvda\$PLUGINSDIR\app"; os.chdir(app)
sys.frozen="windows_exe"; sys.executable=app+r"\nvda_noUIAccess.exe"; sys.prefix=app; sys.path[:]=[app+r"\library.zip",app]
sys.argv=[sys.executable,"-c",R+r"\nvdacfg","-f",R+r"\nvda.log","--debug-logging"]
sys.stdout=sys.stderr=open(R+r"\nvstd.txt","w",buffering=1,encoding="utf-8")
# Wine has not every function of Windows: what is missing does nothing and answers 0
import ctypes
missing=open(R+r"\missing.txt","w",buffering=1,encoding="utf-8")
class Dummy:
    def __init__(self,name): self.__name__=name
    def __call__(self,*a): return 0
class DummyT(Dummy): pass
real=ctypes.CDLL.__getitem__
def getitem(self,name):
    try: return real(self,name)
    except AttributeError as e: missing.write(f"{self._name} {name}\n"); return Dummy(str(name))
ctypes.CDLL.__getitem__=getitem
realGetattr=ctypes.CDLL.__getattr__
def wrap(maker):
    def make(*a,**k):
        T=maker(*a,**k)
        class P(T):
            _flags_=T._flags_; _restype_=T._restype_; _argtypes_=T._argtypes_
            def __new__(cls,*args):
                try: return T.__new__(cls,*args)
                except AttributeError: missing.write(f"{args[0]}\n"); return Dummy(str(args[0]))
        return P
    return make
import ctypes.wintypes
if os.environ.get("WRAP"): ctypes.WINFUNCTYPE=wrap(ctypes.WINFUNCTYPE)
if os.environ.get("CALLS"): sys.addaudithook(lambda e,a: e in("import","ctypes.dlopen","ctypes.dlsym","open") and missing.write(f"  {time.time():.1f} {e} {str(a)[:120]}\n"))
if os.environ.get("CALLS"):
    def prof(f,e,a):
        if e=="c_call" or e=="call": missing.write(f"    {f.f_code.co_filename[-30:]}:{f.f_lineno} {e} {getattr(a,'__name__','') or f.f_code.co_name}\n")
    sys.setprofile(prof)
import logging
F=logging.getLogRecordFactory()
def fac(*a,**k):
    r=F(*a,**k)
    if r.levelno>10 or os.environ.get("CALLS"): missing.write(f"LOG {r.levelname} {r.msg} {r.args}\n")
    return r
logging.setLogRecordFactory(fac)
import marshal,struct
exe=open(sys.executable,"rb").read(); at=exe.rindex(struct.pack("<I",0x78563412)); print(at, struct.unpack("<4I",exe[at:at+16]), exe[at+16:at+50])
data=exe[at+16:]; data=data[data.index(b"\0")+1:]; codes=marshal.loads(data); print(codes); code=codes[-1]
g={"__name__":"__main__","__file__":app+r"\nvda.pyw","__builtins__":__builtins__}
try:
    for c in codes[1:4]: exec(c,g)
    exec(code,g); print("ended")
except BaseException:
    import traceback; traceback.print_exc()
    e=sys.exc_info()[2]
    while e: print(e.tb_frame.f_code.co_filename,e.tb_lineno, {k:repr(v)[:100] for k,v in e.tb_frame.f_locals.items()} if e.tb_next is None else ""); e=e.tb_next
