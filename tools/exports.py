"""exports.py LIB [REGEX] : exported functions of a library, address:name:size"""
import sys, re
from elftools.elf.elffile import ELFFile
e = ELFFile(open(sys.argv[1], 'rb')); r = re.compile(sys.argv[2] if len(sys.argv) > 2 else '.')
L = sorted((s['st_value'], s.name, s['st_size']) for s in e.get_section_by_name('.dynsym').iter_symbols() if s['st_shndx'] != 'SHN_UNDEF' and r.search(s.name))
print(' '.join(f"{a:x}:{n}:{z}" for a, n, z in L))
