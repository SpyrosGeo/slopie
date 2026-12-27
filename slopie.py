#!/usr/bin/env python3
"""Slopie, a small herdr assistant. Usage: slopie.py event|toggle|jump|bar|pane"""
import json
import os
import shutil
import socket
import sys
import time

PLUGIN_ID = "slopie"
PANE_COLS = 28

FACES = {"idle": "[-_-] zz", "working": "[O_o]", "done": "[^o^]", "blocked": "[O_O]!"}
SOUNDS = {"done": "done", "blocked": "request"}

COLORS = {
    "d": (62, 72, 98), "m": (142, 160, 188), "h": (205, 218, 235), "w": (245, 248, 255),
    "e": (28, 30, 48), "c": (90, 215, 225), "o": (245, 150, 70),
    "y": (255, 215, 90), "g": (120, 225, 120), "r": (250, 85, 95),
}
BODY = """
...........dd...
...........dd...
..........d.....
.........d......
..dddddddddddd..
..dhhmmmmmmmmd..
..dhwwwwmmmmmd..
.odmwwwwmmwwmdo.
.odmwwwwmmwwmdo.
..dmwwwwmmmmmd..
..dmmmmmmmmmmd..
..dmmeeeeeemmd..
..dddddddddddd..
......dccd......
......dmmd......
""".split()
KEYBOARD = """
dhdhdhdhdhdhdhdd
ddhdhdhdhdhdhdhd
dddddddddddddddd
""".split()


def pixels(color, *cells):
    return [(r, c, color) for r, c in cells]


# Pixels drawn over BODY: (row, column, color). One eye is bigger than the other.
BULB = [(0, 11), (0, 12), (1, 11), (1, 12)]
LIDS = pixels("m", *[(r, c) for r in range(6, 10) for c in range(4, 8)],
              (7, 10), (7, 11), (8, 10), (8, 11))
EYES_SHUT = LIDS + pixels("e", (8, 4), (8, 5), (8, 6), (8, 7), (8, 10), (8, 11))
EYES_HAPPY = LIDS + pixels("e", (8, 4), (7, 5), (7, 6), (8, 7), (8, 9), (7, 10), (7, 11), (8, 12))
EYES_TINY = pixels("e", (7, 5), (8, 10))
# Pupils follow the typing, left then right.
EYES_DOWN = [pixels("e", (8, 4 + i), (8, 5 + i), (9, 4 + i), (9, 5 + i), (8, 10 + i // 2))
             for i in (0, 2)]
GRIN = pixels("w", *[(11, c) for c in range(5, 11)]) + pixels("e", *[(10, c) for c in (4, 11)])
ZIGZAG = pixels("m", (11, 6), (11, 8), (11, 10)) + pixels("e", (10, 6), (10, 8), (10, 10))
ARMS_UP = pixels("o", (13, 3), (13, 2), (12, 1), (13, 12), (13, 13), (12, 14))

# Drawn over the whole picture, where the keyboard stays put while the robot bobs.
HANDS_REST = pixels("o", (14, 3), (14, 4), (14, 11), (14, 12))
# Each step: left hand column, right hand column, column of the hand pressing a key.
TYPING = [(3, 11, 3), (4, 11, 11), (2, 12, 2), (2, 10, 10), (4, 12, 4), (3, 13, 13)]


def call(method, **params):
    with socket.socket(socket.AF_UNIX) as s:
        s.settimeout(5)
        s.connect(os.environ["HERDR_SOCKET_PATH"])
        s.sendall(json.dumps({"id": "slopie", "method": method, "params": params}).encode() + b"\n")
        reply = json.loads(s.makefile().readline())
    if "error" in reply:
        raise RuntimeError(f"{method}: {reply['error']}")
    return reply["result"]


def load_agents():
    names = {w["workspace_id"]: w["label"] for w in call("workspace.list")["workspaces"]}
    agents = call("agent.list")["agents"]
    for a in agents:
        a["where"] = clean(names.get(a["workspace_id"]) or a["workspace_id"])
    return agents


def clean(text):
    """Titles come from programs in other panes, so drop control characters."""
    return "".join(c for c in text or "" if c.isprintable())


def needing_you(agents):
    """Finished or blocked sessions, newest first."""
    waiting = [a for a in agents if a["agent_status"] in SOUNDS]
    return sorted(waiting, key=lambda a: a.get("state_change_seq", 0), reverse=True)


def mood(agents):
    statuses = {a["agent_status"] for a in agents}
    return next((s for s in ("blocked", "done", "working") if s in statuses), "idle")


def summary(agents):
    counts = [(sum(a["agent_status"] == s for a in agents), label)
              for s, label in (("blocked", "need you"), ("done", "done"), ("working", "working"))]
    return " ".join(f"{n} {label}" for n, label in counts if n)


def notify(title, body="", sound="none"):
    for _ in range(10):  # herdr accepts one notification per second
        reason = call("notification.show", title=title, body=body, sound=sound)["reason"]
        if reason not in ("rate_limited", "busy"):
            return
        time.sleep(1.1)


def on_event():
    event = json.loads(os.environ["HERDR_PLUGIN_EVENT_JSON"])["data"]
    status = event["agent_status"]
    if status not in SOUNDS:
        return
    time.sleep(1)  # skip states that only flicker by, as herdr's own popups do
    agent = next((a for a in load_agents() if a["pane_id"] == event["pane_id"]), None)
    if not agent or agent["agent_status"] != status:
        return
    text = "is done!" if status == "done" else "needs you!"
    notify(f"{FACES[status]} {agent['where']} {text}",
           clean(agent.get("terminal_title_stripped")), SOUNDS[status])


def jump():
    # Skipping the focused session lets repeated presses move on from a blocked one.
    waiting = [a for a in needing_you(load_agents()) if not a["focused"]]
    if waiting:
        call("agent.focus", target=waiting[0]["pane_id"])
    else:
        notify(f"{FACES['idle']} nobody needs you")


def toggle():
    panes = call("pane.list")["panes"]
    here = [p for p in panes
            if p["tab_id"] == os.environ.get("HERDR_TAB_ID") and p.get("label") == "Slopie"]
    if here:
        call("plugin.pane.close", pane_id=here[0]["pane_id"])
        return
    pane_id = call("plugin.pane.open", plugin_id=PLUGIN_ID, entrypoint="slopie", placement="split",
                   direction="right", focus=False)["plugin_pane"]["pane"]["pane_id"]
    # Herdr opens splits at half width, so move the divider until Slopie is PANE_COLS wide.
    layout = call("pane.layout", pane_id=pane_id)["layout"]
    width = next(p["rect"]["width"] for p in layout["panes"] if p["pane_id"] == pane_id)
    if width > PANE_COLS:
        call("pane.resize", pane_id=pane_id, direction="right",
             amount=(width - PANE_COLS) / (2 * width))


def typing(tick):
    left, right, down = TYPING[tick % len(TYPING)]
    hands = pixels("o", *[(14, c + i) for c in (left, right) for i in (0, 1)])
    return hands + pixels("o", (15, down), (15, down + 1)) + pixels("c", (16, down), (16, down + 1))


def paint(grid, cells):
    for r, c, color in cells:
        grid[r][c] = color


def sprite(state, tick):
    """Return the sprite as text rows, two pixels per character cell."""
    flash = tick // 2 % 2
    face = {
        "idle": EYES_SHUT,
        "working": EYES_DOWN[tick // 6 % 2] + (pixels("y", *BULB) if flash else []),
        "done": EYES_HAPPY + GRIN + ARMS_UP + pixels("g", *BULB),
        "blocked": EYES_TINY + ZIGZAG + ARMS_UP + (pixels("r", *BULB) if flash else []),
    }[state]
    robot = [list(row) for row in BODY]
    paint(robot, face)
    period = {"idle": 8, "done": 1, "blocked": 2}.get(state)
    raised = period and tick // period % 2
    blank = ["."] * len(BODY[0])
    grid = robot if raised else [blank] + robot[:-1]
    grid += [list(row) for row in KEYBOARD]
    paint(grid, {"idle": HANDS_REST, "working": typing(tick)}.get(state, []))

    rows = []
    for top, bottom in zip(grid[::2], grid[1::2]):
        row = ""
        for t, b in zip(top, bottom):
            if t == b == ".":
                row += "\x1b[0m "
            elif t == ".":
                row += "\x1b[0;38;2;%d;%d;%dm▄" % COLORS[b]
            elif b == ".":
                row += "\x1b[0;38;2;%d;%d;%dm▀" % COLORS[t]
            else:
                row += "\x1b[38;2;%d;%d;%d;48;2;%d;%d;%dm▀" % (*COLORS[t], *COLORS[b])
        rows.append(row + "\x1b[0m")
    return rows


def frame(agents, tick, cols, rows):
    state = mood(agents)
    lines = []
    if cols >= len(BODY[0]) and rows >= 11:
        pad = " " * ((cols - len(BODY[0])) // 2)
        lines = [pad + row for row in sprite(state, tick)]
    lines.append((summary(agents) or "all quiet")[:cols].center(cols))
    for a in needing_you(agents):
        mark = "!" if a["agent_status"] == "blocked" else "✓"
        lines.append(f" {mark} {a['where']}"[:cols])
    return "\x1b[H" + "\r\n".join(line + "\x1b[K" for line in lines[:rows]) + "\x1b[J"


def pane():
    agents, tick, last = [], 0, None
    sys.stdout.write("\x1b[?1049h\x1b[?25l\x1b[?7l")
    try:
        while True:
            if tick % 4 == 0:
                try:
                    agents = load_agents()
                except (OSError, ValueError, RuntimeError):
                    pass  # keep the last known state and try again next second
            size = shutil.get_terminal_size()
            now = frame(agents, tick, *size)
            if (now, size) != last:
                sys.stdout.write(now)
                sys.stdout.flush()
                last = now, size
            tick += 1
            time.sleep(0.25)
    except KeyboardInterrupt:
        pass
    finally:
        sys.stdout.write("\x1b[?7h\x1b[?25h\x1b[?1049l")


def bar():
    agents = load_agents()
    print(f"{FACES[mood(agents)]} {summary(agents)}".rstrip())


if __name__ == "__main__":
    {"event": on_event, "jump": jump, "toggle": toggle, "pane": pane, "bar": bar}[sys.argv[1]]()
