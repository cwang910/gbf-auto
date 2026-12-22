# -*- coding: utf-8 -*-
"""GBF auto raid loop (standalone). Double-click desktop bat to run."""
import ctypes, time, sys, os, re, subprocess, random, math
from ctypes import wintypes
import numpy as np
from PIL import ImageGrab, Image

HERE = os.path.dirname(os.path.abspath(__file__))
UIA = os.path.join(HERE, 'uia.ps1')
TMP = os.path.join(HERE, '_text.tmp')
REF = np.asarray(Image.open(os.path.join(HERE, 'ref_turn1.png')).convert('L'), dtype=float).ravel()

try:
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
except Exception:
    pass

user32 = ctypes.windll.user32

def log(*a):
    line = time.strftime('%H:%M:%S') + ' ' + ' '.join(str(x) for x in a)
    print(line, flush=True)
    try:
        with open(os.path.join(HERE, 'gbf_auto.log'), 'a', encoding='utf-8') as f:
            f.write(line + '\n')
    except Exception:
        pass


# ===================== 模擬真人隨機性 =====================
def rnd(a, b):
    return random.uniform(a, b)


def pause(base, var=0.25, lo=0.02):
    """瞓 base 秒，前後 ±var 比例隨機，避免固定節奏。"""
    time.sleep(max(lo, base * random.uniform(1 - var, 1 + var)))


class POINT(ctypes.Structure):
    _fields_ = [('x', wintypes.LONG), ('y', wintypes.LONG)]


def cursor_pos():
    p = POINT()
    user32.GetCursorPos(ctypes.byref(p))
    return p.x, p.y


def page_bounds(hwnd):
    """網頁內容區（避開 Chrome 分頁列／網址列／書籤列同窗口邊緣）。"""
    r = get_rect(hwnd)
    return r.left + 2, r.top + 110, r.right - 3, r.bottom - 3


def human_move(tx, ty, hwnd=None):
    """用 mouse_event 相對移動，沿微微彎曲嘅路徑逐格行去目標（非瞬移）；
    如果有 hwnd，全程夾喺網頁內容區入面，唔會飄出 Chrome 窗外。"""
    if hwnd:
        bx0, by0, bx1, by1 = page_bounds(hwnd)
        tx = min(max(tx, bx0), bx1); ty = min(max(ty, by0), by1)
    sx, sy = cursor_pos()
    if hwnd and not (bx0 <= sx <= bx1 and by0 <= sy <= by1):
        # cursor 本來喺網頁外面 → 直接搬入範圍（唔會 click）
        user32.SetCursorPos(min(max(sx, bx0), bx1), min(max(sy, by0), by1))
        sx, sy = cursor_pos()
        time.sleep(rnd(0.02, 0.05))
    dx, dy = tx - sx, ty - sy
    dist = math.hypot(dx, dy)
    if dist < 4:
        user32.mouse_event(0x0001, 1, 0, 0, 0)
        time.sleep(rnd(0.02, 0.06))
        user32.mouse_event(0x0001, -1, 0, 0, 0)
        return
    off = rnd(-0.10, 0.10) * dist           # 隨機弧度
    cx = sx + dx * rnd(0.35, 0.65) - dy / dist * off
    cy = sy + dy * rnd(0.35, 0.65) + dx / dist * off
    steps = max(4, min(12, int(dist / 70) + random.randint(1, 3)))
    for i in range(1, steps + 1):
        t = i / steps
        x = int(round((1 - t) ** 2 * sx + 2 * (1 - t) * t * cx + t * t * tx))
        y = int(round((1 - t) ** 2 * sy + 2 * (1 - t) * t * cy + t * t * ty))
        if hwnd:
            x = min(max(x, bx0), bx1); y = min(max(y, by0), by1)
        qx, qy = cursor_pos()
        user32.mouse_event(0x0001, x - qx, y - qy, 0, 0)
        time.sleep(rnd(0.004, 0.012))
    qx, qy = cursor_pos()
    if (qx, qy) != (tx, ty):
        user32.mouse_event(0x0001, tx - qx, ty - qy, 0, 0)
    time.sleep(rnd(0.02, 0.06))
    if random.random() < 0.5 and (not hwnd or (bx0 < tx < bx1 and by0 < ty < by1)):
        user32.mouse_event(0x0001, random.choice([-1, 0, 1]), random.choice([-1, 0, 1]), 0, 0)
        time.sleep(rnd(0.01, 0.03))

class RECT(ctypes.Structure):
    _fields_ = [('left', wintypes.LONG), ('top', wintypes.LONG), ('right', wintypes.LONG), ('bottom', wintypes.LONG)]

def find_hwnd():
    hs = []
    @ctypes.WINFUNCTYPE(ctypes.c_bool, wintypes.HWND, wintypes.LPARAM)
    def cb(h, l):
        n = user32.GetWindowTextLengthW(h)
        buf = ctypes.create_unicode_buffer(n + 1)
        user32.GetWindowTextW(h, buf, n + 1)
        if 'グランブルー' in buf.value and 'Chrome' in buf.value:
            hs.append(h)
        return True
    user32.EnumWindows(cb, 0)
    return hs[0] if hs else None

def get_rect(hwnd):
    r = RECT()
    res = ctypes.windll.dwmapi.DwmGetWindowAttribute(hwnd, 9, ctypes.byref(r), ctypes.sizeof(r))
    if res == 0 and r.right > r.left:
        return r
    r2 = RECT()
    user32.GetWindowRect(hwnd, ctypes.byref(r2))
    return r2

def grab(hwnd):
    r = get_rect(hwnd)
    return ImageGrab.grab(bbox=(r.left, r.top, r.right, r.bottom))

def click(hwnd, x, y, jit=4):
    if not ensure_fg(hwnd):
        log('！foreground 唔係 GBF -> 唔撳，等一等')
        return False
    r = get_rect(hwnd)
    bx0, by0, bx1, by1 = page_bounds(hwnd)
    tx = min(max(r.left + x + random.randint(-jit, jit), bx0), bx1)   # 落點隨機偏移，但唔出網頁
    ty = min(max(r.top + y + random.randint(-jit, jit), by0), by1)
    human_move(tx, ty, hwnd)
    time.sleep(rnd(0.05, 0.20))                  # 到埗後停一停
    if user32.GetForegroundWindow() != hwnd:      # 中途被搶 focus → 唔好撳落去
        log('！foreground 中途變咗 -> 唔撳')
        return False
    user32.mouse_event(0x0002, 0, 0, 0, 0)
    time.sleep(rnd(0.03, 0.08))                  # 按壓時間
    user32.mouse_event(0x0004, 0, 0, 0, 0)
    time.sleep(rnd(0.02, 0.06))
    return True

def press_f5(hwnd):
    if not ensure_fg(hwnd):
        log('！foreground 唔係 GBF -> 唔送 F5')
        return False
    time.sleep(rnd(0.02, 0.15))
    if random.random() < 0.15:                   # 15% 改用 Ctrl+R 重整
        user32.keybd_event(0x11, 0, 0, 0)
        user32.keybd_event(0x52, 0, 0, 0)
        time.sleep(rnd(0.03, 0.08))
        user32.keybd_event(0x52, 0, 2, 0)
        user32.keybd_event(0x11, 0, 2, 0)
    else:
        user32.keybd_event(0x74, 0, 0, 0)
        time.sleep(rnd(0.03, 0.08))
        user32.keybd_event(0x74, 0, 2, 0)
    time.sleep(rnd(0.01, 0.04))
    return True

def ctrl_home():
    user32.keybd_event(0x11, 0, 0, 0)
    user32.keybd_event(0x24, 0, 0, 0)
    user32.keybd_event(0x24, 0, 2, 0)
    user32.keybd_event(0x11, 0, 2, 0)

def ensure_fg(hwnd):
    if user32.GetForegroundWindow() == hwnd:
        return True
    user32.ShowWindow(hwnd, 6)
    time.sleep(0.35)
    user32.ShowWindow(hwnd, 9)
    time.sleep(0.55)
    if user32.GetForegroundWindow() != hwnd:
        user32.SetForegroundWindow(hwnd)
        time.sleep(0.4)
    return user32.GetForegroundWindow() == hwnd

def read_text(hwnd=None):
    args = ['powershell.exe', '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', UIA, 'text', TMP]
    if hwnd: args.append(str(hwnd))
    subprocess.run(args,
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=30)
    with open(TMP, 'r', encoding='utf-8', errors='ignore') as f:
        return f.read()

def parse_cards(txt):
    out = []
    for p in txt.split('シエテＨＬ')[1:]:
        m = re.search(r'(\d)/6[\s\S]*?(\d{2}:\d{2}:\d{2})[\s\S]*?([^\n\r]+?)からの救援依頼', p)
        if m:
            name = m.group(3).replace('\ufffc', '').strip()
            out.append({'count': int(m.group(1)), 'time': m.group(2), 'name': name})
    return out

def hp_slots(img):
    arr = np.asarray(img.convert('RGB')).astype(np.int32)
    xa = arr[:, 232:352, :]
    r, g, b = xa[:, :, 0], xa[:, :, 1], xa[:, :, 2]
    R = (r > 110) & ((r - g) > 30)
    D = (r + g + b) < 260
    rc = R.sum(1); dc = D.sum(1)
    ok = (rc + dc > 60) & (rc > 1) & (rc < 129) & (dc > 5)
    ys = np.where(ok)[0]
    ys = ys[(ys >= 500) & (ys < 1000)]
    bands = []; cur = []
    for y in ys:
        if cur and y - cur[-1] > 3:
            bands.append(cur); cur = []
        cur.append(int(y))
    if cur: bands.append(cur)
    bands = [bb for bb in bands if len(bb) >= 3]
    bl = []
    for bb in bands:
        # 只信真正 HP bar 嗰幾行：去除 120+120 嘅底色行（永遠 50%）同邊框雜訊
        pcts = sorted([round(rc[y] / (rc[y] + dc[y]) * 100, 1) for y in bb
                       if rc[y] >= 5 and rc[y] + dc[y] <= 135])
        if not pcts:
            pcts = sorted([round(rc[y] / (rc[y] + dc[y]) * 100, 1) for y in bb])
        bl.append(((bb[0] + bb[-1]) // 2, pcts[len(pcts) // 2]))
    slots = [None] * 4
    for i, s in enumerate([555, 669, 785, 901]):
        c = [x for x in bl if abs(x[0] - s) <= 25]
        if c: slots[i] = min(c, key=lambda t: abs(t[0] - s))
    return slots

def turn_sim(img):
    c = np.asarray(img.crop((150, 118, 235, 150)).convert('L'), dtype=float).ravel()
    a = (c - c.mean()) / (c.std() + 1e-6)
    b = (REF - REF.mean()) / (REF.std() + 1e-6)
    return float((a * b).mean())

def ok_cand(v):
    hp = v['hp']
    if hp is None: return False
    n = v['count']
    if n <= 2: return hp >= 50
    if n <= 4: return hp >= 70
    return hp >= 90

def do_bookmark(hwnd=None):
    args = ['powershell.exe', '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', UIA, 'bookmark']
    if hwnd: args.append(str(hwnd))
    subprocess.run(args,
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=30)

def click_name(hwnd, name):
    """用 UIA 搵同名 Button 直接 Invoke（唔靠座標，版面變咗都啱）。"""
    try:
        r = subprocess.run(['powershell.exe', '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', UIA,
                            'clickname', name, str(hwnd)],
                           capture_output=True, text=True, timeout=30)
        return 'CLICKED' in (r.stdout or '')
    except Exception as e:
        log('click_name ERR', repr(e))
        return False

def build_view(txt, img):
    cards = parse_cards(txt)
    hp = hp_slots(img)
    return [{'i': i, 'count': c['count'], 'time': c['time'], 'name': c['name'],
             'hp': hp[i][1] if i < len(hp) and hp[i] else None,
             'ym': hp[i][0] if i < len(hp) and hp[i] else None}
            for i, c in enumerate(cards[:4])]

def main():
    dry = '--dry' in sys.argv
    hwnd = find_hwnd()
    if not hwnd:
        print('Chrome GBF window not found'); return
    log('window', hwnd)
    if dry:
        txt = read_text(hwnd); img = grab(hwnd)
        log('textlen', len(txt)); log('view', build_view(txt, img))
        return
    while True:
        try:
            if not ensure_fg(hwnd):
                log('！GBF 唔係 foreground -> 唔送任何輸入，等一等')
                time.sleep(rnd(0.5, 2.0)); continue
            ctrl_home(); time.sleep(rnd(0.1, 0.5))
            txt = read_text(hwnd)
            if 'シエテＨＬ' not in txt:
                log('not list screen; wait', txt[:40].replace('\n', ' ')); time.sleep(rnd(0.5, 2.0)); continue
            click(hwnd, 458, 385)
            time.sleep(rnd(1.0, 2.0))
            img = grab(hwnd)
            txt = read_text(hwnd)
            view = build_view(txt, img)
            log('view', view)
            cand = next((v for v in view if ok_cand(v)), None)
            if not cand:
                continue
            if random.random() < 0.3:                 # 偶爾望多眼先決定
                time.sleep(rnd(0.3, 1.0))
            log('CANDIDATE', cand)
            click(hwnd, 300, cand['ym'])
            time.sleep(rnd(1.0, 2.0))
            txt = read_text(hwnd)
            if 'サポーター' not in txt:
                if ('参戦人数' in txt) or ('上限' in txt):
                    log('limit dialog (after candidate) -> OK')
                    click(hwnd, 277, 620); time.sleep(rnd(0.5, 1.5)); continue
                time.sleep(rnd(0.5, 1.5)); txt = read_text(hwnd)
                if 'サポーター' not in txt:
                    log('party screen not reached -> retry'); continue
            click(hwnd, 372, 800)
            time.sleep(rnd(1.0, 2.0))
            txt = read_text(hwnd)
            if ('最大3つ' in txt) or ('最大３つ' in txt):
                log('max3 dialog -> OK, rest 180s, bookmark 本')
                click(hwnd, 272, 615); time.sleep(rnd(175, 200))
                do_bookmark(hwnd); time.sleep(rnd(0.8, 2.0)); continue
            if '参戦人数' in txt or '上限' in txt:
                log('limit dialog -> dismiss'); click(hwnd, 272, 615); time.sleep(rnd(0.3, 1.2)); continue
            reached = False
            for j in range(40):
                time.sleep(rnd(0.4, 1.0))
                img = grab(hwnd)
                if turn_sim(img) >= 0.95:
                    reached = True; break
            if not reached:
                log('battle screen not reached in 40s -> continue'); continue
            log('TURN1 screen reached after', j + 1, 's')
            press_f5(hwnd)
            done = False
            for k in range(200):
                # 等 reload 完成：sim >= 0.85（1.0=TURN1, 0.915=TURN2），最多約 6 秒
                sim = -1.0
                for _ in range(20):
                    time.sleep(rnd(0.2, 0.4))
                    img = grab(hwnd)
                    sim = turn_sim(img)
                    if sim >= 0.85:
                        break
                log('cycle', k, 'sim', round(sim, 3))
                if sim < 0.85:
                    # 唔係 TURN 畫面：可能係勝利結算彈窗，或者重載緊
                    try: img.save(os.path.join(HERE, 'debug_lowsim.png'))
                    except Exception: pass
                    txt = read_text(hwnd)
                    if 'シエテＨＬ' in txt and '救援依頼' in txt:
                        log('back on list screen -> restart loop')
                        done = True; break
                    if 'バトルに勝利' in txt:
                        log('victory dialog -> OK'); click(hwnd, 272, 545); time.sleep(rnd(2.0, 3.0)); continue
                    if '獲得経験値' in txt:
                        log('exp dialog -> OK'); click(hwnd, 270, 675); time.sleep(rnd(2.0, 3.0)); continue
                    if 'ミッション達成' in txt:
                        log('mission dialog -> 閉じる'); click(hwnd, 267, 712); time.sleep(rnd(2.0, 3.0)); continue
                    if ('救援依頼一覧へ' in txt) or ('QUEST RESULT' in txt):
                        log('quest result -> 救援依頼一覧へ (UIA click)')
                        click_name(hwnd, '救援依頼一覧へ')
                        time.sleep(rnd(2.0, 3.0)); continue
                    if 'トレジャーアビリティ' in txt:
                        log('treasure dialog -> 閉じる'); click(hwnd, 142, 650); time.sleep(rnd(2.0, 3.0)); continue
                    log('unknown screen text', txt[:90].replace('\n', ' '))
                    time.sleep(rnd(0.5, 1.5))
                    continue
                if sim < 0.95:
                    log('TURN changed -> bookmark 本')
                    do_bookmark(hwnd); time.sleep(rnd(0.8, 2.0))
                    done = True; break
                time.sleep(rnd(0.7, 1.8))                # reload 後等 UI 穩定先撳 FULL
                if random.random() < 0.04:                # 偶然猶豫
                    d = rnd(0.3, 1.5); log('hesitate %.1fs' % d); time.sleep(d)
                click(hwnd, 97, 491); time.sleep(rnd(0.5, 1.5))
                press_f5(hwnd)
            if not done:
                log('turn change not detected in 200 cycles -- continue')
        except KeyboardInterrupt:
            print('STOP'); break
        except Exception as e:
            log('ERR', repr(e)); time.sleep(rnd(0.5, 2.0))

if __name__ == '__main__':
    main()
