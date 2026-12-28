import re
s=open('/Users/jovanxin/a7iii-lab/app/page/test_monitor.mjs').read()
head,rest=s.split("// ---------- light and code values ----------")
code=open('dbg_body.mjs').read()
open('/Users/jovanxin/a7iii-lab/app/page/dbg.mjs','w').write(head+code+"\nend(0);\n")
