<div align="center">

# Dynamic Island for GNOME

**A notch for the top of your GNOME desktop, tuned for people who live in terminals.**<br>
Claude Code sessions, SSH hosts, token usage, music and system stats, one click away.

![GNOME Shell 42](https://img.shields.io/badge/GNOME%20Shell-42-1d1d1f?logo=gnome&logoColor=white)
![Linux](https://img.shields.io/badge/platform-Linux-1d1d1f?logo=linux&logoColor=white)
![No telemetry](https://img.shields.io/badge/telemetry-none-1d1d1f)

<img src="screenshots/agents.png" alt="The notch open on the Agents tab, listing four Claude Code sessions: one needs approval, two are running and one is done" width="620">

<a href="#the-pill"><img src="screenshots/nav/pill.svg" alt="The pill" width="15%"></a><a href="#seven-tabs"><img src="screenshots/nav/tabs.svg" alt="Tabs" width="15%"></a><a href="#themes"><img src="screenshots/nav/themes.svg" alt="Themes" width="15%"></a><a href="#install"><img src="screenshots/nav/install.svg" alt="Install" width="15%"></a><a href="#configuration"><img src="screenshots/nav/configure.svg" alt="Configure" width="15%"></a><a href="#privacy"><img src="screenshots/nav/privacy.svg" alt="Privacy" width="15%"></a>

</div>

This is a fork of [ebrahimabdelghfar/dynamic_island_Ubuntu](https://github.com/ebrahimabdelghfar/dynamic_island_Ubuntu), which built the notch, its animations, themes and media controls. This version:

- adds the **Agents** and **SSH** tabs, and alerts when a Claude Code session finishes, needs approval or fails
- shows Claude Code **token use per day** instead of plan percentages, without reading the login
- keeps GNOME's default panel height, and fixes fullscreen flicker on other monitors
- drops the Prayer, Focus and Apps tabs

The Agents and SSH tabs are labelled in Chinese; the rest of the interface is in English.

## The pill

<img src="screenshots/pill.png" alt="Four pill states: the clock with companion eyes, today's token use, a session waiting for approval, and a live SSH connection" width="620">

At rest, the pill shows the time and every 5 seconds glances at something else: today's token use, a session that needs you, a live SSH connection, system load or your latest notification. While music plays, it shows the track. Click to open the matching tab, or right-click for GNOME's calendar and notifications.

Notifications, charging and low battery, network changes, volume and brightness, and Bluetooth devices with their battery level appear in the notch too, then get out of the way.

### Claude Code alerts

<img src="screenshots/claude-alerts.png" alt="Three alerts: a session needs approval, a session is done, and a session stopped on an error" width="620">

Click an alert to jump to the session's terminal tab (GNOME Terminal; other terminals get their window raised). Alerts queue up, the ones that need you go first, and they stay quiet while you are looking at that session. They need [one extra step](#claude-code-alerts-1) at install.

### Companion eyes

<img src="screenshots/eyes.png" alt="The seven eye moods: calm, happy, focus, curious, playful, sleepy and alert" width="620">

They blink, look around and follow your cursor when it comes near. On **Auto** the mood follows your day: sleepy late at night, alert when the microphone is live. Change or hide them under **System → Eyes**.

## Seven tabs

<table>
  <tr>
    <td width="50%" valign="top">
      <img src="screenshots/agents.png" alt="Agents tab with four sessions" width="100%">
      <h3>Agents</h3>
      Every Claude Code session and its state. Click one to jump to its terminal. A session appears once you send it a message.
    </td>
    <td width="50%" valign="top">
      <img src="screenshots/ssh.png" alt="SSH tab with connected, online and offline hosts" width="100%">
      <h3>SSH</h3>
      Recent hosts: connected first, then online, then offline. Open one in a terminal or VS Code, or copy the command. Right-click to name, pin or remove it.
    </td>
  </tr>
  <tr>
    <td valign="top">
      <img src="screenshots/claude.png" alt="Claude tab with a bar chart of token use over seven days" width="100%">
      <h3>Claude</h3>
      Claude Code token use per day for the last 7 days. Hover a bar for that day's input (cached and new) and output.
    </td>
    <td valign="top">
      <img src="screenshots/music.png" alt="Music tab with seek bar, transport controls and volume" width="100%">
      <h3>Music</h3>
      Controls any MPRIS player: Spotify, browsers, VLC and others. Click the bar to seek, scroll to change the volume.
    </td>
  </tr>
  <tr>
    <td valign="top">
      <img src="screenshots/shelf.png" alt="Shelf tab with four clipboard items and four downloads" width="100%">
      <h3>Shelf</h3>
      Copy a sum and it is solved, a hex colour and you see it, a link and you can open it. Recent downloads sit beside it.
    </td>
    <td valign="top">
      <img src="screenshots/alerts.png" alt="Alerts tab listing three notifications" width="100%">
      <h3>Alerts</h3>
      Your last 30 notifications. Click one to open it, dismiss it, or clear them all, in GNOME's tray too.
    </td>
  </tr>
  <tr>
    <td valign="top">
      <img src="screenshots/system.png" alt="System tab with CPU, GPU, RAM, power, privacy and the theme picker" width="100%">
      <h3>System</h3>
      CPU and GPU load and temperature, memory, battery, and a warning while an app is using the microphone. Themes and eyes live here.
    </td>
    <td></td>
  </tr>
</table>

## Themes

<img src="screenshots/themes.png" alt="The Claude tab in seven themes" width="100%">

Left to right, top to bottom: **Glass**, which blurs whatever is behind it, **Midnight** (the default), **Outline**, **Forest**, **Ocean**, **Ember** and **Retro**.

## Install

You need GNOME Shell 42 (Ubuntu 22.04) and `python3`. If `node` is present, `deploy.sh` checks the sources and runs the tests before installing.

```bash
git clone https://github.com/RAN314/dynamic_island_Ubuntu.git
cd dynamic_island_Ubuntu
./deploy.sh --copy
```

On X11 the script restarts GNOME Shell for you, so save your work first. On Wayland, log out and back in.

| Command | What it does |
| --- | --- |
| `./deploy.sh --copy` | Installs a standalone copy |
| `./deploy.sh` | Links this folder instead, so edits apply on reload |
| `./deploy.sh --zip` | Builds a shareable `.shell-extension.zip` |
| `./deploy.sh --uninstall` | Disables and removes the extension |

### Claude Code alerts

The Agents tab and the alerts rely on Claude Code [hooks](https://code.claude.com/docs/en/hooks). Add them to your user settings with:

```bash
python3 setup_claude_hooks.py            # add; a backup of settings.json is kept beside it
python3 setup_claude_hooks.py --remove   # take them out again
```

Only the extension's own entries are touched. Run `--remove` before you uninstall.

## Configuration

Settings live in `~/.config/dynamic-island/config.json`, and both can be set from the System tab:

| Key | Values |
| --- | --- |
| `theme` | `glass`, `midnight`, `outline`, `forest`, `ocean`, `ember`, `retro` |
| `eyeMood` | `auto`, `calm`, `happy`, `focused`, `curious`, `playful`, `sleepy`, `alert`, or `off` |

## Privacy

- The clipboard evaluator, system stats and the downloads shelf all run locally.
- The Claude tab counts tokens from the local Claude Code session logs (`~/.claude/projects`). It does not read the login or use the network.
- The SSH tab reads host names from `~/.ssh/config`, bash history and running `ssh` processes. It never reads keys, and stores its list in `~/.local/share/dynamic-island/ssh.json`. Opening the tab checks whether the listed hosts answer on their SSH port.
- The Agents tab shows the state of local Claude Code sessions. The hook writes it, with the first 60 characters of the last prompt, to `$XDG_RUNTIME_DIR` (in memory only).
- No telemetry.

## Development

```bash
./deploy.sh          # symlinked install, so edits take effect on reload
node test_helpers.js # unit tests for the pure helpers
```

| File | Purpose |
| --- | --- |
| `extension.js` | Capsule, hub tabs, animation and system integrations |
| `eyes.js` | How the companion eyes move and are drawn; no Shell imports, covered by `test_helpers.js` |
| `helpers.js` | Pure helpers (math evaluation, springs, formatting), covered by `test_helpers.js` |
| `claude_hook.py` | Claude Code hook that records each session's state for the alerts and the Agents tab |
| `setup_claude_hooks.py` | Adds that hook to the Claude Code user settings, or removes it with `--remove` |
| `ssh_monitor.py` | Tracks recent SSH hosts and live connections for the SSH tab |
| `claude_usage.py` | Sums Claude Code tokens per day from local logs |
| `stylesheet.css` | Themes and layout |
| `screenshots/` | README images (not shipped in the extension package) |

## Credits

- Original extension: [ebrahimabdelghfar/dynamic_island_Ubuntu](https://github.com/ebrahimabdelghfar/dynamic_island_Ubuntu).
- Bluetooth device art: [Microsoft Fluent Emoji](https://github.com/microsoft/fluentui-emoji) (MIT), and earbuds from [Streamline](https://github.com/webalys-hq/streamline-vectors) Plump Color (CC BY 4.0, recoloured). See [`icons/devices/CREDITS.txt`](icons/devices/CREDITS.txt).
- Interface icons: [Phosphor](https://github.com/phosphor-icons/core) (MIT, see [`icons/ui/LICENSE.txt`](icons/ui/LICENSE.txt)).
- Site logos and the Claude mark: [Simple Icons](https://github.com/simple-icons/simple-icons) (CC0). They are trademarks of their owners.

<sub>Screenshots are captured from the extension itself. The sessions, hosts, tracks, files, notifications and usage figures in them are demo content.</sub>
