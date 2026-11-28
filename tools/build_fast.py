"""선택 가속 모듈 wumpus/_wwfast 를 빌드한다 (엔진 1.2.1).

- 없어도 엔진은 파이썬으로 같은 결과를 낸다. 있으면 연산 계량이 C 로 돌아 한 판이 약 3배 빠르다 (토너먼트용).
- Windows 의 파이썬 3.14 (64비트) 용 빌드 (_wwfast.cp314-win_amd64.pyd) 는 저장소에 들어 있다. 다른 버전 · 운영체제에서만 이 스크립트를 쓴다.
- 쓰는 법: python tools/build_fast.py
  1) setuptools + 컴파일러 (Windows: Visual Studio C++ 빌드 도구, macOS · Linux: cc) 로 빌드를 시도하고,
  2) 안 되면 PATH 의 gcc 로 직접 빌드한다 (Windows: MSYS2 ucrt64 의 gcc).
- 빌드 뒤 python -m wumpus --version 이 '(가속 모듈 켜짐)' 을 보이면 된다.
"""
import os
import subprocess
import sys
import sysconfig

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join('wumpus', '_wwfast.c')


def try_setuptools():
    try:
        from setuptools import setup, Extension
    except ImportError:
        return False
    os.chdir(ROOT)
    try:
        setup(name='wwfast', ext_modules=[Extension('wumpus._wwfast', [SRC], extra_compile_args=['/O2'] if os.name == 'nt' else ['-O2'])],
              script_args=['build_ext', '--inplace'])
        return True
    except BaseException as e:                      # 컴파일러가 없으면 SystemExit 등
        print('setuptools 빌드 실패:', e)
        return False


def try_gcc():
    out = os.path.join(ROOT, 'wumpus', '_wwfast' + sysconfig.get_config_var('EXT_SUFFIX'))
    inc = sysconfig.get_paths()['include']
    cmd = ['gcc', '-O2', '-shared', '-I' + inc, '-o', out, os.path.join(ROOT, SRC)]
    if os.name == 'nt':
        cmd.append(os.path.join(sys.base_prefix, 'python%d%d.dll' % sys.version_info[:2]))
    else:
        cmd.insert(1, '-fPIC')
    try:
        return subprocess.run(cmd).returncode == 0
    except FileNotFoundError:
        print('gcc 를 찾지 못했다')
        return False


if __name__ == '__main__':
    ok = try_setuptools() or try_gcc()
    print('빌드 성공' if ok else '빌드 실패: 엔진은 파이썬으로 같은 결과를 낸다 (조금 느릴 뿐)')
