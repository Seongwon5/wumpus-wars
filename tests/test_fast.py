"""1.2.1 가속 모듈: 켜도 끄도 (WUMPUS_PURE=1) 리플레이가 바이트까지 같아야 한다."""
import hashlib
import json
import os
import subprocess
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CODE = r'''
import sys, os, json, hashlib
sys.path.insert(0, sys.argv[1]); os.chdir(sys.argv[1])
from wumpus import maps
from wumpus.engine import run_match
r = run_match(maps.load_map('temple_gate'), ['bots/mini/main.py', 'bots/starter/main.py'], seed=3)
r['meta'].pop('time_ms', None)
print(hashlib.sha256(json.dumps(r, sort_keys=True, ensure_ascii=False).encode()).hexdigest())
'''


def run(pure):
    env = dict(os.environ)
    env.pop('WUMPUS_PURE', None)
    if pure:
        env['WUMPUS_PURE'] = '1'
    out = subprocess.run([sys.executable, '-X', 'utf8', '-c', CODE, ROOT], capture_output=True, text=True, encoding='utf-8', env=env)
    return out.stdout.strip().splitlines()[-1]


class FastTest(unittest.TestCase):
    def test_fast_equals_pure(self):
        sys.path.insert(0, ROOT)
        from wumpus.ops import _wwfast
        if _wwfast is None:
            self.skipTest('가속 모듈이 없다 (python tools/build_fast.py)')
        self.assertEqual(run(False), run(True))


if __name__ == '__main__':
    unittest.main()
