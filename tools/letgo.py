"""letgo.py PORT : free a virtual camera that a crashed debugger script left standing (removes nothing else). Then load a snapshot."""
import sys; sys.path.insert(0,"/Users/jovanxin/a7iii-lab/tools"); p=int(sys.argv[1]); sys.argv=["x"]
from gdbr import *
g=Gdb(p); g.detach(); print("let go")
