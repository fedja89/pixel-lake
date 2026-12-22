# Phase 0 findings: a window between the desktop icons and the wallpaper

Tested 2026-12-19 on Linux Mint 27, Cinnamon 6.8.7, X11, one 1920x1080 monitor, with
`desktop/smoke_test.py` (removed, its window code is now in `desktop/pixel_lake/desktop_window.py`).

**Result: it works.** The wallpaper sits beneath the desktop icons, and the icons stay usable.
It needs one Nemo setting (see "Nemo setting").

## Recommended method
1. Create a borderless pygame window with `SDL_X11_WINDOW_TYPE=_NET_WM_WINDOW_TYPE_DESKTOP`.
2. While it is still hidden, use python-xlib to set:
   - class `pixel-lake`
   - states below, sticky, skip-taskbar and skip-pager
   - no keyboard focus, and an empty input area so clicks pass through
3. Show it, then lower it once.
4. Keep checking the stacking order and lower the window again if it is ever above the icons.
   This was never needed in testing.

## Test results
| Test | Result |
|---|---|
| Color fills the screen, icons and panel on top | OK |
| Icons open and right-click normally | OK |
| Dragging icons | Not possible, but the user reports the same without our window |
| Order after clicking the desktop, Show Desktop, opening/closing windows | OK |
| Alt+Tab | OK, not listed |
| `nemo-desktop` restarted while our window runs | Failed at first, OK with the Nemo setting |
| Cinnamon restarted (Ctrl+Alt+Esc) | OK, window kept its size and place. See "Open points" |
| Window and process gone after exit | OK |

Cost at 10 FPS with a plain color: about 3.1-3.4% of one core and 150 MB of memory, plus a little
extra in Xorg and Cinnamon. The real scene will need more, so measure again in Phases 1 and 2.

## Problems found

### Nemo setting
When `nemo-desktop` starts, it looks for other desktop-type windows. If it finds one, it logs
"Desktop already managed by another application, skipping desktop setup" and quits, so there are no
icons. Cinnamon treats it as a required part of the session, so this could also break login (not
tested).

Fix, already applied on this machine:

    gsettings set org.nemo.desktop ignored-desktop-handlers "['conky', 'csd-background', 'pixel-lake']"

Undo:

    gsettings set org.nemo.desktop ignored-desktop-handlers "['conky', 'csd-background']"

For Phase 4:
- The install script adds `pixel-lake` to the existing list, and the uninstall script removes only
  that entry.
- Autostart also waits for `nemo-desktop` before starting the wallpaper.

### Segfault in pygame 2.6.1
`Window.from_display_module().show()` crashed the program twice. pygame keeps a raw pointer to the
`Window` object without owning it. Python frees the temporary object, and window events then point
at freed memory.

Fix: keep the object in a variable until the program ends. No crash in 35 runs since.
`faulthandler` is enabled, so any future crash prints the Python line.

## Open points
- A black border around a smaller version of the color was seen when Cinnamon restarted. The window
  was the correct size when checked afterwards. Cause unknown.
- Not tested: a real login, switching workspaces, screen lock, suspend, multiple monitors.

## Notes for Phase 3
- Screen lock: listen for `ActiveChanged` from `org.cinnamon.ScreenSaver` on the session D-Bus.
- Fullscreen: pause when a window has `_NET_WM_STATE_FULLSCREEN`. Slay the Spire 2 sets it.
