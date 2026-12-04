"""봇이 쓰는 API: 행동, 상수, 디버그 표시.

봇 파일은 `turn(me, view, memory)` 함수 하나를 가진다.
유닛 하나마다 봇 파일이 따로 실행되므로, 모듈 전역 변수는 그 유닛만의 기억이다.
팀이 함께 쓰는 정보는 `memory` (정수 1024칸, 맵 한 칸에 하나씩 담을 수 있다) 로만 나눈다.
"""

# ---- 방향 (상하좌우 4방향) ----
DIRS = {'N': (0, -1), 'E': (1, 0), 'S': (0, 1), 'W': (-1, 0)}

# ---- 유닛 종류 ----
EXPLORER, ARCHER, CAMP = 'explorer', 'archer', 'camp'

# ---- 칸 종류 (view.tile 의 반환값) ----
EMPTY, WALL, GOLD, PIT, CAMP_TILE = '.', '#', 'G', 'P', 'C'
# None 은 "지금 안 보이는 칸" 이다. 숨은 구덩이는 EMPTY 로 보인다.

# ---- 규칙 상수 ----
MAX_ROUNDS = 1000
MEMORY_SIZE = 1024          # 팀 공유 메모리: 32비트 정수 1024 칸. 가장 큰 맵 (28x28 = 784 칸) 도 한 칸에 정수 하나씩 담는다 (1.2.0)
# ---- 연산 한도 (봇 코드가 한 일의 양: 실행한 줄 + 반복이 되돌아간 횟수 + 함수 · 제너레이터가 시작 · 재개된 횟수) ----
OPS_TURN = 20_000           # 유닛마다 한 차례에 쓸 수 있는 연산. 남겨도 쌓이지 않는다 (1.2.0: 10,000 → 20,000)
OPS_FIRST = 200_000         # 유닛의 첫 차례 (봇 파일 불러오기 + 첫 turn 호출) 에 쓸 수 있는 연산
TIME_SAFETY_MS = 1000       # 시간 안전망: 한 차례가 이보다 오래 걸리면 그 차례 행동을 버린다 (내장 함수에 큰 일을 시키는 것 막기)
ALLOWED_IMPORTS = ('wumpus', 'wumpus.api', 'math', 'heapq', 'collections', 'itertools', 'functools', 'random', 'bisect', 'operator', 'copy')
BLOCKED_BUILTINS = ('exec', 'eval', 'compile', 'open', 'input', 'breakpoint', 'exit', 'quit', 'help',
                    'getattr', 'setattr', 'delattr', 'vars', 'globals', 'locals', 'type', 'dir')   # 봇이 쓸 수 없는 내장 함수 (guard.py 가 미리 걸러 낸다)
MAX_UNITS = 10          # 팀당 살아 있는 유닛 수 한도 (야영지 제외)
START_BANK = 20
INCOME_EVERY = 3        # 3라운드마다 금고 +1
COST = {EXPLORER: 10, ARCHER: 15}   # 옛 규칙용 표 (궁수 포함). 지금 규칙의 모험가 값은 20 이다: 봇은 view.cost[EXPLORER] 를 쓴다
HP = {EXPLORER: 6, ARCHER: 15, CAMP: 150}
VISION_R2 = {EXPLORER: 10, ARCHER: 8, CAMP: 10}   # 시야: 거리 제곱 한도
ATTACK_DAMAGE = 3
CAMP_ATTACK = 1         # 야영지가 자기 차례 끝에 옆 8칸의 적 하나를 저절로 치는 피해 (0 이면 없음)
CARRY_MAX = 5
REGROW_EVERY = 12        # 금맥 칸마다 이 라운드마다 금 1개가 다시 자란다 (처음 양까지, 다 캔 칸도)
SAFE_RADIUS = 2         # 두 야영지에서 체비셰프 거리 2 안에는 구덩이가 없다
# 구덩이는 벽 · 금 칸에도 없다. 구덩이 배치도 맵 대칭을 따른다.

# ---- 새 규칙 (시안, fun-rules) ----
ARROW_RANGE = 5         # 화살은 상하좌우 한 방향으로 이 칸 수까지 날아간다 (벽 · 유닛 · 웜퍼스에서 멈춘다)
ARROWS_MAX = 3          # 궁수가 들 수 있는 화살 수. 차례 끝에 야영지 옆 8칸에 있으면 다시 가득 찬다
                        # 바로 옆 (상하좌우) 의 적 야영지를 칠 때는 화살을 쓰지 않는다 (횃불)
ARCHER_CARRY = 2        # 궁수는 캐지 못하지만, 떨어진 금을 이만큼 주워 나를 수 있다
DAGGER_DAMAGE = 1       # 화살이 없는 궁수가 바로 옆 (상하좌우) 적을 단검으로 찌르는 피해
# 빗나간 화살은 멈춘 칸에 떨어진다 (맞힌 화살은 부러진다). 궁수가 그 칸에서 Mine() 하면 화살통 한도까지 줍는다.
# 궁수가 쓰러지면 남은 화살도 그 칸에 떨어진다 (구덩이에 떨어지면 함께 사라짐).
WUMPUS_HP = 9           # 웜퍼스 체력 (화살 3발)
WUMPUS_HOARD = 20       # 웜퍼스가 쓰러지면 그 칸에 떨어지는 보물 금
WUMPUS_CLEAR = 5        # 웜퍼스 굴은 두 야영지에서 체비셰프 거리 5 밖, 맵 가운데에 가장 가까운 칸 (대칭 짝)
# ---- 시안 2: 하나로 합친 규칙 (unified) ----
# 누구나 금을 캐고 누구나 싸운다. 화살 수 · 화살 줍기 · 단검은 없다.
# 광부 (탐험가) 는 한 턴에 이동 1번 + 행동 1번 (공격 · 밀치기). 봇은 (Move(d), 행동) 을 돌려준다.
# 캐기 = 금맥 칸 공격: Attack(금맥 x, y) 가 사거리 안 (서 있는 칸 포함) 이면 금 1 을 얻는다. Mine() 은 Attack(내 칸) 과 같다.
# 떨어진 금은 그 칸에 들어서는 순간 들 수 있는 만큼 저절로 줍는다.
# 궁수는 한 턴에 이동 또는 행동 1번.
HP_UNIFIED = {EXPLORER: 12, ARCHER: 8, CAMP: 150}
CARRY = {EXPLORER: 5, ARCHER: 2}    # 한 번에 들 수 있는 금
MELEE_RANGE = 1         # 광부 공격: 상하좌우 바로 옆
BOW_RANGE = 3           # 궁수 공격: 맨해튼 거리 3 안. 두 칸 중심을 잇는 선이 벽 칸을 지나면 못 쏜다
                        # 야영지는 누구든 바로 옆 (상하좌우) 에서만 칠 수 있다


# 시안 2 웜퍼스: 두 팀이 다투는 목표 (LoL 의 바론처럼)
WUMPUS_HP_U = 30        # 체력 (공격 10방)
WUMPUS_ROAR = 3         # 매 라운드 끝에 굴에서 맨해튼 이 거리 안의 한 유닛을 공격한다 (팀 가리지 않음)
WUMPUS_ROAR_DMG = 6     # 강한 피해. 대상: 가장 가까운 유닛 → 체력 낮은 유닛 → 번호 작은 유닛
WUMPUS_REGEN = 1        # 그 라운드에 맞지 않으면 체력 +1 (최대까지)
WUMPUS_HOARD_U = 30     # 쓰러지면 굴에 떨어지는 금 (밟는 사람이 가짐)
WUMPUS_RESPAWN = 80     # 쓰러지고 이 라운드 뒤 다시 나타난다 (굴이 비어 있을 때)


# ---- 시안 3: 웜퍼스 월드의 모험가 (agent) ----
# 유닛은 모험가 하나 (EXPLORER). 검을 들고, 한 턴에 이동 또는 공격 하나만 한다. 공격 사거리는 상하좌우 1칸.
# 모험가는 자기 칸만 느낀다 (교과서 웜퍼스 월드). 옆 칸의 벽 · 구덩이 · 금 · 웜퍼스 · 다른 모험가는 보이지 않는다.
# 지각 (View): breeze 바람 (상하좌우에 구덩이) · stench 악취 (상하좌우에 웜퍼스) · glitter 반짝임 (이 칸에 금맥 · 떨어진 금)
#              bump 부딪힘 (지난 이동이 막힘) · footsteps 발소리 (상하좌우의 다른 모험가 수, 팀 구분 없음)
#              hurt 아픔 (지난 차례 뒤 받은 피해) · screams 비명 (쓰러진 웜퍼스 수, 맵 어디서든)
#              warmth 열기 (상하좌우에 야영지, 어느 팀이든) · cries 외침 (쓰러진 모험가 수, 두 팀 모두, 맵 어디서든)
# 우리 야영지 위치만 안다 (view.my_camp). 적 야영지는 맵 대칭 (H · V · R 중 하나) 의 거울 칸이다:
# 후보 셋 (mirror(대칭, *my_camp, w, h)) 가운데 관측 (벽의 거울 칸 · 열기) 으로 좁힌다. 금은 금맥 칸에 서서 Mine() 으로 캔다.
AGENT_HP = 10
AGENT_CARRY = 5
WUMPUS_HP_A = 9         # 검 3번
WUMPUS_STRIKE_A = 6     # 깨어 있는 동안 매 라운드 끝 상하좌우 옆의 한 명에게 (평소엔 잠들어 있다)
WUMPUS_WAKE_A = 5       # 공격받으면 깨어나고, 이 라운드 동안 공격받지 않으면 다시 잠든다
WUMPUS_HOARD_A = 20

# ---- 시안 4 (v4): 금은 귀하고, 싸움 · 사냥 · 화살이 금이 된다 (RULES['v4'] 를 켤 때만) ----
V4_REGROW_EVERY = 30    # 금맥이 다시 자라는 간격 (12 → 30 라운드)
V4_REGROW_FRAC = 0.5    # 다시 자랄 때 한도: 처음 양의 절반 (올림)
V4_CARRY = 10 ** 6     # 모험가 짐 상한: 없음 (금을 많이 들수록 쓰러질 때 잃는 금 · 빼앗기는 금도 많다)
V4_KILL_GOLD = 3        # 처치 금: 쓰러뜨린 모험가가 저절로 얻는다 (상대가 든 금도 모두 함께)
V4_WUMPUS_HP = 6        # 웜퍼스 체력 (9 → 6, 검 2번)
V4_WUMPUS_HOARD = 30    # 웜퍼스 보물 (20 → 30). 화살로 잡으면 쏜 모험가가 즉시 든다, 칼로 잡으면 굴 칸에 떨어져 주워야 한다
V4_ARROWS = 1           # 모험가 화살 수 (야영지 옆에서 다시 채운다)
V4_ARROW_DMG = 6        # 화살이 모험가에게 주는 피해 (웜퍼스는 한 방에 쓰러진다). 벽 · 맵 끝까지 일직선, 줄의 첫 몸에 맞는다 (같은 팀도)
V4_COST = 20            # 모험가 한 명 값 (10 → 20). 웜퍼스 보물 30 이 모험가 세 명이 되지 않게
V4_START_BANK = 20      # 시작 금고 20, 시작 모험가 없음: 야영지가 첫 모험가 한 명을 직접 뽑는다 (원작처럼 혼자 탐험, 잃으면 크게 손해)


def sight_cells(x0, y0, x1, y1):
    """두 칸 중심을 잇는 선이 지나는 칸들 (두 끝 칸 빼고). 이 중 벽이 있으면 시선이 막힌다."""
    n = 4 * max(abs(x1 - x0), abs(y1 - y0))
    out = []
    for i in range(1, n):
        t = i / n
        c = (int(x0 + (x1 - x0) * t + 0.5), int(y0 + (y1 - y0) * t + 0.5))
        if c != (x0, y0) and c != (x1, y1) and c not in out:
            out.append(c)
    return out


RULES = {               # 규칙 스위치 (모두 켜면 시안 규칙, 모두 끄면 옛 규칙)
    'agent': True,      # 시안 3 (위). 켜면 unified 도 켜고 push 는 끈다
    'unified': True,    # 시안 2 (위). 켜면 line_shot · arrows 는 꺼진 것으로 본다
    'hidden_pits': True,  # 웜퍼스 월드처럼: 구덩이는 누가 떨어져도 봇에게 보이지 않는다. 바람으로만 안다
    'line_shot': True,  # 궁수 공격 = 직선 화살 (끄면 옆 8칸 공격)
    'arrows': True,     # 화살 수 제한과 야영지에서 채우기
    'push': True,       # 탐험가 밀치기
    'loot': True,       # 쓰러지면 짐을 떨어뜨리고, 누구나 주움 (구덩이에 떨어지면 금도 사라짐)
    'wumpus': True,     # 중립 몬스터 웜퍼스와 악취
    'v4': True,         # 시안 4 (위 V4_*). 켜면 agent 규칙 위에 금 재생 · 짐 · 처치 금 · 웜퍼스 · 화살을 바꾼다
}


class _Frozen(type):
    """봇이 고칠 수 없는 클래스. 봇과 엔진이 같이 쓰는 클래스의 속성을 바꾸면 상대 봇 · 엔진이 달라지기 때문이다."""

    def __setattr__(cls, name, value):
        raise TypeError('이 클래스는 고칠 수 없다')

    def __delattr__(cls, name):
        raise TypeError('이 클래스는 고칠 수 없다')


# ---- 행동 ----
class Move(metaclass=_Frozen):
    """한 칸 이동. d 는 'N','E','S','W'."""
    __slots__ = ('d',)

    def __init__(self, d):
        self.d = d

    def __repr__(self):
        return f'Move({self.d!r})'


class Mine(metaclass=_Frozen):
    """서 있는 칸에 떨어진 것을 줍는다. 없으면 금맥에서 금 1을 캔다 (탐험가만).
    궁수는 떨어진 화살을 먼저 (화살통 한도까지), 그다음 떨어진 금을 ARCHER_CARRY 까지 줍는다."""
    __slots__ = ()

    def __repr__(self):
        return 'Mine()'


class Attack(metaclass=_Frozen):
    """(x, y) 를 친다 (궁수만). 직선 화살 규칙에서는 (x, y) 가 같은 줄 · 같은 열에 있으면 그쪽으로 Shoot 한 것과 같다.
    옛 규칙에서는 주변 8칸 (체비셰프 1) 의 적 유닛이나 적 야영지를 친다."""
    __slots__ = ('x', 'y')

    def __init__(self, x, y):
        self.x, self.y = x, y

    def __repr__(self):
        return f'Attack({self.x}, {self.y})'


class Shoot(metaclass=_Frozen):
    """d 방향 ('N','E','S','W') 으로 화살을 쏜다 (궁수만, 화살이 있어야 함).
    화살은 ARROW_RANGE 칸까지 날아가 처음 만난 유닛 · 야영지 · 웜퍼스에 맞는다. 우리 편이면 막혀서 피해가 없다. 벽에서 멈춘다.
    화살이 없으면: 바로 옆 적 유닛은 단검으로 찌르고 (DAGGER_DAMAGE), 바로 옆 적 야영지는 횃불로 태운다."""
    __slots__ = ('d',)

    def __init__(self, d):
        self.d = d

    def __repr__(self):
        return f'Shoot({self.d!r})'


class Push(metaclass=_Frozen):
    """d 방향 옆 칸의 적 유닛을 한 칸 더 민다 (탐험가만). 피해는 없지만, 밀린 칸이 구덩이나 웜퍼스 굴이면 떨어져 죽는다.
    밀릴 칸이 벽 · 유닛 · 맵 밖이면 아무 일도 없다."""
    __slots__ = ('d',)

    def __init__(self, d):
        self.d = d

    def __repr__(self):
        return f'Push({self.d!r})'


class Spawn(metaclass=_Frozen):
    """야영지가 옆 칸 (d 방향) 에 유닛을 만든다 (야영지만)."""
    __slots__ = ('kind', 'd')

    def __init__(self, kind, d):
        self.kind, self.d = kind, d

    def __repr__(self):
        return f'Spawn({self.kind!r}, {self.d!r})'


# ---- 디버그 표시 ("봇의 머릿속 보기") ----
class Debug(metaclass=_Frozen):
    """리플레이 뷰어에 겹쳐 그릴 표시. 경기 결과에는 영향이 없다."""
    __slots__ = ('marks', 'lines', 'texts')
    MAX_MARKS = 400

    def __init__(self):
        self.reset()

    def reset(self):
        self.marks = []
        self.lines = []
        self.texts = []

    def mark(self, x, y, color='green'):
        """칸 하나에 색을 칠한다. color: green red yellow blue purple white 또는 '#rrggbb'."""
        if len(self.marks) < self.MAX_MARKS:
            self.marks.append([int(x), int(y), str(color)])

    def path(self, cells, color='white'):
        """칸 목록을 선으로 잇는다 (예: A* 경로)."""
        if len(self.lines) < 8:
            self.lines.append([str(color), [[int(x), int(y)] for x, y in list(cells)[:200]]])

    def say(self, text):
        """한 줄 글을 남긴다."""
        if len(self.texts) < 8:
            self.texts.append(str(text)[:200])

    def dump(self):
        out = {}
        if self.marks:
            out['m'] = self.marks
        if self.lines:
            out['l'] = self.lines
        if self.texts:
            out['t'] = self.texts
        return out


debug = Debug()


# ---- 도우미 ----
from . import ops as _ops  # noqa: E402


def ops_left():
    """이번 차례에 더 쓸 수 있는 연산. 연산 한도를 끈 경기면 0."""
    m = _ops.meter()
    return m.limit - m.count if m.active else 0


def mirror(sym, x, y, w, h):
    """대칭 sym ('H' 좌우, 'V' 상하, 'R' 180도 회전) 으로 옮긴 칸."""
    if sym == 'H':
        return (w - 1 - x, y)
    if sym == 'V':
        return (x, h - 1 - y)
    return (w - 1 - x, h - 1 - y)


def cheb(ax, ay, bx, by):
    """체비셰프 거리 (8방향 칸 거리)."""
    return max(abs(ax - bx), abs(ay - by))


def direction_to(ax, ay, bx, by):
    """이웃한 두 칸 사이의 방향 글자."""
    for d, (dx, dy) in DIRS.items():
        if ax + dx == bx and ay + dy == by:
            return d
    return None
