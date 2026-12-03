# TrueKeys

Shows your keystrokes on screen exactly as typed, so a class can follow along:
`a` is `a`, `A` is `A`. Shortcuts show as `Ctrl+C` or `⌘C`.

**Status:** tested by hand on macOS and on a Windows classroom PC.

## Download

Get `TrueKeys-mac.zip` (Apple Silicon) or `TrueKeys.exe` from the
[Releases page](../../releases).

Each release also has a `SHA256SUMS.txt` file. To check that a download is the file
the build produced, compare its checksum with the line in that file:

    shasum -a 256 TrueKeys-mac.zip          (Mac, in Terminal)
    Get-FileHash TrueKeys.exe               (Windows, in PowerShell)

The version you are running is shown at the top of the Keys menu (tray menu on
Windows), in the right-click menu, and at the bottom of the Settings window.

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
- Backspace removes the last character from the overlay, so a corrected typo
  doesn't stay on screen. Settings can show a ⌫ symbol instead.
- Optional: Settings can keep the last few finished command lines above the
  current one (off by default).
- **Ctrl+Option+P** (Ctrl+Alt+P on Windows) pauses and resumes. Pause before typing a
  password. A short message confirms it, then the overlay stays hidden; the menu
  bar icon shows ⏸ while paused. You can record a different shortcut in Settings.
- After a command starting with `sudo`, `su`, `ssh`, `scp`, `sftp` or `passwd`, typing
  is hidden until the next Enter. This is a best-effort guess, not a guarantee:
  pause by hand for anything else sensitive. Switch it off in Settings or the Keys
  menu ("Hide typing after sudo, ssh") when you want everything shown; your sudo
  password will then appear on the overlay unless you pause first.
- Settings, including the theme, are kept per user (Mac: `~/Library/Application
  Support/TrueKeys`, Windows: `%APPDATA%\TrueKeys`), so they carry over when you
  replace the app with a newer build.
- The **Keys** icon in the Mac menu bar (tray icon on Windows) has Settings, Pause
  and Quit. Right-clicking the overlay offers the same.
- Drag the overlay to move it.

Settings cover font, size, colors, opacity, position, how long keys and earlier
lines stay on screen, how spaces and shortcuts are shown, and the pause shortcut.
Changes apply as you make them.

## Classroom PCs that reset (Deep Freeze and similar)

On a PC that is wiped at every restart, anything saved on the PC is lost, the app
and its settings included. Keep both on a USB drive:

1. Copy `TrueKeys.exe` to the USB drive and run it from there.
2. In Settings, tick **Keep settings beside the app**. Your theme, position and
   shortcut are then stored in `truekeys_settings.json` next to the app.
3. In class, plug in the drive and start `TrueKeys.exe` from it.

## Themes

Pick a theme in Settings, from the Keys menu (Theme), or by right-clicking the
overlay. Choosing your own colors switches the theme to "Custom", and Settings
shows the contrast ratio of whatever you pick.

| Theme | Text on background | Contrast | Use it for |
|---|---|---|---|
| Dark | white on near-black | 16.7:1 | General demos; stands out over any window |
| Light | near-black on white | 18.9:1 | Bright rooms and projectors |
| Soft dark | light gray on dark gray | 11.3:1 | Dim rooms; gentler than pure white on black |
| Paper | near-black on warm off-white | 16.4:1 | A light theme with less glare |
| High contrast | yellow on black, solid | 19.6:1 | Low vision; washed-out projectors |
| Amber | orange on black | 9.3:1 | Telling the overlay apart from white terminal text |

What the choices rest on:

- **Contrast.** Every theme exceeds 7:1, the WCAG "enhanced" (AAA) ratio, which W3C
  chose to compensate for vision of roughly 20/80. The app's tests fail if a theme
  drops below it. See [W3C: Understanding Contrast](https://www.w3.org/WAI/WCAG21/Understanding/contrast-enhanced).
- **Light themes.** Proofreading and acuity experiments repeatedly find dark text on
  a light background a little more legible, for younger and older readers, most
  likely because the brighter screen narrows the pupil
  ([Piepenbrock, Mayr and Buchner](https://docserv.uni-duesseldorf.de/servlets/DerivateServlet/Derivate-31413)).
  A later glance-reading study found the gap small across lighting conditions
  ([Dobres et al., 2017](https://pubmed.ncbi.nlm.nih.gov/28166901/)), so the dark
  themes are a reasonable choice too.
- **Soft dark.** Accessibility guidance warns that pure white on pure black can
  blur ("halation") for viewers with astigmatism. This rests on practitioner
  guidance more than controlled studies.
- **Color vision.** Each theme uses one text color and depends on light/dark
  difference, not hue, so none relies on telling colors apart. Amber uses orange
  from the Okabe-Ito color-blind-safe palette.

## Run from source

Use Python 3.10+ from python.org (Apple's built-in Python crashes on the overlay).

    python3 -m pip install -r requirements.txt
    python3 truekeys.py

On a Mac, allow Terminal under Input Monitoring. A "This process is not trusted"
line in Terminal is harmless if keys are showing.

## Build

Every push to `main` builds both apps and runs a self-test of each on a real Mac and
Windows machine (Actions > Build TrueKeys > Artifacts, including screenshots).

To release: set `__version__` near the top of `truekeys.py`, push, then push a tag
with the same number, such as `v0.4.0`. The release is made only if the tag matches
the version in the app, and it carries both apps plus `SHA256SUMS.txt`.

The build is locked down so that it cannot change without a change in this repository:

- Packages are installed from `build-requirements/windows.txt` and `macos.txt`, which
  pin every package to an exact version and checksum. To refresh them, edit the `.in`
  file if needed and run, in `build-requirements/`:

      uv pip compile windows.in --python-version 3.15 --python-platform x86_64-pc-windows-msvc --generate-hashes --no-header -o windows.txt
      uv pip compile macos.in --python-version 3.15 --python-platform aarch64-apple-darwin --generate-hashes --no-header -o macos.txt

- The Mac Python installer is pinned by version and checksum at the top of
  `.github/workflows/build.yml`, and its Python Software Foundation signature is checked.
- GitHub Actions steps are pinned to exact commits.
- Only the release job, which runs for version tags, may write to the repository.
