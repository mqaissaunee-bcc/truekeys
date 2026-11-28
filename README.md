# TrueKeys

Shows your keystrokes on screen exactly as typed, so a class can follow along:
`a` is `a`, `A` is `A`. Shortcuts show as `Ctrl+C` or `⌘C`.

**Status:** tested on macOS. The Windows build is not yet tested.

## Download

Get `TrueKeys-mac.zip` (Apple Silicon) or `TrueKeys.exe` from the
[Releases page](../../releases).

### First launch on a Mac

1. Unzip and move `TrueKeys.app` to Applications.
2. Open it. macOS will block it because the app is not signed by Apple: go to
   System Settings > Privacy & Security, scroll down, and click **Open Anyway**.
3. Allow **TrueKeys** under System Settings > Privacy & Security >
   **Input Monitoring**, then quit and reopen it.

Each new download counts as a new app, so the Input Monitoring step repeats after
an update.

## Use it

- Type anywhere; the overlay appears and clears after a few seconds.
- **Ctrl+Option+P** (Ctrl+Alt+P on Windows) pauses and resumes. Pause before typing a
  password. You can record a different shortcut in Settings.
- Drag the overlay to move it.
- Right-click the overlay for **Settings**, pause and quit. On a Mac, clicking the
  Dock icon also opens Settings.

Settings cover font, size, colors, opacity, position, how long keys stay on
screen, how spaces and shortcuts are shown, and the pause shortcut. Changes apply
as you make them.

## Run from source

Use Python 3.10+ from python.org (Apple's built-in Python crashes on the overlay).

    python3 -m pip install pynput
    python3 truekeys.py

On a Mac, allow Terminal under Input Monitoring. A "This process is not trusted"
line in Terminal is harmless if keys are showing.

## Build

Every push to `main` builds both apps (Actions > Build TrueKeys > Artifacts).
Pushing a tag such as `v1.0.0` also attaches them to a release.
