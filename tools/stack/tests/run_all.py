"""Runs all tests, two at a time, and says in one line each what came out.   python run_all.py [-v] [names ...]

-v also shows what each test measured. The longest ones start first. STACK_JOBS=4 runs four at a time on an idle Mac."""
import os
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ORDER = ['cli raw', 'cli jpg', 'folder', 'app', 'vanish', 'pano', 'average', 'arw', 'auto', 'hdr', 'highres', 'focus', 'trails', 'light', 'gnd', 'timelapse', 'motion', 'best', 'double']


def main():
    known = {f[5:-3] for f in os.listdir(HERE) if f.startswith('test_') and f.endswith('.py')}
    assert known == {t.split()[0] for t in ORDER}, 'ORDER does not name every test file'
    loud, names = '-v' in sys.argv[1:], [a for a in sys.argv[1:] if a != '-v']
    todo = [t for t in ORDER if not names or t.split()[0] in names]
    if not todo:
        print('Tests: %s' % ', '.join(sorted(known)))
        return 1
    jobs = max(1, int(os.environ.get('STACK_JOBS', 2)))
    env = dict(os.environ, MallocLargeCache='0', NUMBA_NUM_THREADS=os.environ.get('NUMBA_NUM_THREADS', '3'), PYTHONWARNINGS='ignore')
    running, failed, start = [], [], time.time()
    while todo or running:
        while todo and len(running) < jobs:
            name, *more = todo.pop(0).split()
            said = tempfile.TemporaryFile('w+')
            p = subprocess.Popen(['nice', '-n', '10', sys.executable, os.path.join(HERE, 'test_%s.py' % name)] + more, stdout=said,
                                 stderr=subprocess.STDOUT, env=env, stdin=subprocess.DEVNULL)
            running.append((p, ' '.join([name] + more), time.time(), said))
        time.sleep(0.2)
        for r in [v for v in running if v[0].poll() is not None]:
            p, name, begun, said = r
            running.remove(r)
            print('%-10s %-6s %3.0f s' % (name, 'FAILED' if p.returncode else 'ok', time.time() - begun), flush=True)
            if p.returncode:
                failed.append(name)
            if p.returncode or loud:
                said.seek(0)
                print('\n'.join('    ' + t.strip() for t in said.read().strip().splitlines()[-30:]), flush=True)
            said.close()
    print('%s in %.0f s' % ('All tests passed' if not failed else 'FAILED: ' + ', '.join(failed), time.time() - start))
    return 1 if failed else 0


if __name__ == '__main__':
    sys.exit(main())
