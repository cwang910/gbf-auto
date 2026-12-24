"""Check the English raid confirmation on a stable supporter route."""

from raid_session import Stalled, ep_notice, is_finder, is_party
from raid_vision import PartyNotReady, Unsafe

from .page import ASSIST, loading, supporter


def confirm_entry(page, check_party, emit, now, team_message):
    """Require stable visual evidence even if DOM button labels are missing."""
    deadline = now() + 18
    route = None
    previous = None
    partial_list = False
    while now() < deadline:
        page.sleep(0.3)
        state = page.state()
        text = state["text"]
        if not supporter(state):
            if route is not None:
                raise Unsafe("确认期间已离开参战页，未点击")
            if not state["ok"] and not state["done"]:
                if state["url"] == ASSIST:
                    # Chrome sometimes paints the side menu before changing the hash.
                    partial_list = not (loading(state) or is_finder(text))
                    continue
                if loading(state) or ep_notice(text):
                    continue
            raise Unsafe("选房后未进入参战页或出现未知弹窗，未点击")
        current = (state["url"], state["epoch"], state["width"], state["height"])
        if route is None:
            route = current
            emit("已进入参战页 · 等待编成及 Cancel、OK 显示")
        if current != route or state["done"]:
            raise Unsafe("参战房间或窗口已变化，未点击")
        image = page.frame()
        try:
            ok, failed = check_party(image)
        except PartyNotReady:
            previous = None
            continue
        if failed:
            raise Unsafe("队伍不一致 · " + "、".join(failed))
        if now() >= deadline:
            break
        if previous is not None:
            if previous != (ok, image.size):
                raise Unsafe("参战按钮位置已变化，未点击")
            if not is_party(text):
                emit("网页按钮文字不全 · 已通过参战网址及两次画面核对")
            emit(team_message)
            page.click(ok, image, confirm=check_party, expected=route)
            return
        previous = (ok, image.size)
    if route is not None:
        raise Unsafe("已到参战页，18 秒内未能确认完整编成框和 Cancel、OK，未点击")
    if partial_list:
        raise Unsafe("救援列表已变化，未能确认参战页，未点击")
    raise Stalled("等待进入参战页超时")
