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

FACES = {"idle": "(-ᴗ-) zz", "working": "(•_•)", "done": "(^ᴗ^)", "blocked": "(°o°)!"}
SOUNDS = {"done": "done", "blocked": "request"}

COLORS = {
    "g": (134, 197, 118), "o": (98, 74, 140), "b": (190, 160, 235), "h": (225, 208, 250),
    "p": (247, 160, 190), "e": (45, 32, 70), "w": (255, 255, 255),
}
BODY = """
.......gg.gg....
........ggg.....
.....oooogoo....
...oobbbbbbboo..
..obhhbbbbbbbbo.
..obhbbbbbbbbbo.
.obbbbbbbbbbbbbo
.obbbbbbbbbbbbbo
.obppbbbbbbbppbo
.obbbbbbbbbbbbbo
..obbbbbbbbbbbo.
...ooooooooooo..
""".split()
# Pixels drawn over BODY: (row, column, color)
EYES_OPEN = [(r, c, "e") for r in (6, 7) for c in (5, 10)]
EYES_SHUT = [(7, c, "e") for c in (4, 5, 10, 11)]
EYES_HAPPY = [(6, 5, "e"), (7, 4, "e"), (7, 6, "e"), (6, 10, "e"), (7, 9, "e"), (7, 11, "e")]
EYES_WIDE = EYES_OPEN + [(r, c, "w") for r in (6, 7) for c in (4, 11)]
SMILE = [(8, 7, "e"), (8, 8, "e")]
MOUTH_OPEN = [(r, c, "e") for r in (8, 9) for c in (7, 8)]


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


def sprite(state, tick):
    """Return the sprite as text rows, two pixels per character cell."""
    blink = tick % 16 == 0
    face = {
        "idle": EYES_SHUT + SMILE,
        "working": (EYES_SHUT if blink else EYES_OPEN) + SMILE,
        "done": EYES_HAPPY + MOUTH_OPEN,
        "blocked": EYES_WIDE + MOUTH_OPEN,
    }[state]
    grid = [list(row) for row in BODY]
    for r, c, color in face:
        grid[r][c] = color
    period = {"idle": 8, "working": 4, "done": 1, "blocked": 2}[state]
    blank = [["."] * len(BODY[0])]
    grid = blank * 2 + grid if tick // period % 2 else blank + grid + blank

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
    if cols >= len(BODY[0]) and rows >= 9:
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
