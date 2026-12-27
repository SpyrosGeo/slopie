# Slopie

A wacky robot that lives in [herdr](https://herdr.dev) and tells you when your
Claude sessions finish or need you.

![Slopie's four moods: idle, working, done and needs you](docs/slopie.png)

| Mood | Face | Meaning |
|---|---|---|
| Idle | `[-_-] zz` | Nothing is running |
| Working | `[O_o]` | At least one session is working |
| Done | `[^o^]` | A session finished and you haven't looked at it yet |
| Needs you | `[O_O]!` | A session is waiting for your answer |

Slopie announces every agent herdr detects, not only Claude.

## Requirements

- Linux or macOS
- herdr 0.9.5 or later
- Python 3 (no packages needed)
- A terminal with true color

## Install

1. Clone the repo and link it as a herdr plugin:

   ```bash
   git clone git@github.com:SpyrosGeo/slopie.git ~/Projects/slopie
   herdr plugin link ~/Projects/slopie
   ```

2. Install herdr's Claude Code integration, then restart any open Claude sessions:

   ```bash
   herdr integration install claude
   ```

3. Add the settings below to `~/.config/herdr/config.toml`.

4. If herdr is already running, reload its config:

   ```bash
   herdr server reload-config
   ```

## Setup

If your config already has a `[ui]` or `[ui.toast]` section, add these keys to it.
TOML doesn't allow the same section twice.

```toml
[ui]
# Slopie's face in the tab bar. Change the path if you cloned somewhere else.
tab_bar_right = [
  { type = "command", command = "python3 ~/Projects/slopie/slopie.py bar", interval_seconds = 2, timeout_seconds = 2 },
]

# Slopie sends its own popups at once. The long delay holds back herdr's own
# popups and sounds, so each event is announced once.
[ui.toast]
delivery = "herdr"
delay_seconds = 3600

[[keys.command]]
key = "prefix+j"
type = "plugin_action"
command = "slopie.jump"
description = "jump to the session that needs you"

[[keys.command]]
key = "prefix+a"
type = "plugin_action"
command = "slopie.toggle"
description = "show or hide Slopie"
```

`prefix+j` is herdr's default key for moving to the pane below. Pick another key
if you use it.

- **Don't set `delivery = "off"`.** It mutes Slopie too.
- **Desktop notifications:** popups show only inside herdr. Set `delivery = "system"`
  to get them on your desktop instead.
- **Reminders:** if a session still needs you after an hour, herdr sends its own
  popup as well.

## Use

- `prefix+a` shows or hides Slopie in the current tab.
- `prefix+j` jumps to the newest session that finished or needs you. Press it again
  for the next one.

The prefix is `ctrl+b` unless you changed it. The robot needs a pane at least 11 rows
tall. Smaller panes show only text.

## Troubleshooting

- **No "done" popup:** herdr counts a session as seen if you are looking at it when it
  finishes, so Slopie stays quiet.
- **Anything else:** check the plugin log from inside herdr:

  ```bash
  herdr plugin log list --plugin slopie
  ```

## Development

Run the tests with:

```bash
python3 -m unittest
```

After changing the sprite, hide and show Slopie to reload it.

## Uninstall

```bash
herdr plugin unlink slopie
```

Then remove the settings above from `config.toml`.
