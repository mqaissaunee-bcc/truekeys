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

**After every update:** macOS treats each new build as a different app. The old
TrueKeys entry under Input Monitoring stays switched on but no longer works, and
macOS does not ask again. Select it, remove it with the − button, then add the new
app and switch it on. TrueKeys notices as soon as access is granted (no restart),
and the Keys menu has a **Keyboard permission…** shortcut to that settings page.

## Use it

- Type anywhere; the overlay appears and clears after a few seconds.
- Optional: Settings can keep the last few finished command lines above the
  current one (off by default).
- **Ctrl+Option+P** (Ctrl+Alt+P on Windows) pauses and resumes. Pause before typing a
  password. A short message confirms it, then the overlay stays hidden; the menu
  bar icon shows ⏸ while paused. You can record a different shortcut in Settings.
- After a command starting with `sudo`, `su`, `ssh`, `scp`, `sftp` or `passwd`, typing
  is hidden until the next Enter. This is a best-effort guess, not a guarantee:
  pause by hand for anything else sensitive.
- The **Keys** icon in the Mac menu bar (tray icon on Windows) has Settings, Pause
  and Quit. Right-clicking the overlay offers the same.
- Drag the overlay to move it.

Settings cover font, size, colors, opacity, position, how long keys and earlier
lines stay on screen, how spaces and shortcuts are shown, and the pause shortcut.
Changes apply as you make them.

## Run from source

Use Python 3.10+ from python.org (Apple's built-in Python crashes on the overlay).

    python3 -m pip install -r requirements.txt
    python3 truekeys.py

On a Mac, allow Terminal under Input Monitoring. A "This process is not trusted"
line in Terminal is harmless if keys are showing.

## Build

Every push to `main` builds both apps and runs a self-test of each on a real Mac and
Windows machine (Actions > Build TrueKeys > Artifacts, including screenshots).
Pushing a tag such as `v1.0.0` also attaches them to a release.
