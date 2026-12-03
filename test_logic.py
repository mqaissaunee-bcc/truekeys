"""Logic tests (no GUI). Run: xvfb-run python test_logic.py"""
import truekeys as t
from pynput.keyboard import Key, KeyCode

K = KeyCode.from_char


def new(**over):
    cfg = dict(t.DEFAULTS); cfg.update(over)
    return t.Interpreter(cfg)


i = new()
for ch in "ls": i.feed(K(ch))
i.feed(Key.space); i.feed(K("-")); i.feed(K("L")); i.feed(K("a"))
assert i.render() == "ls␣-La", repr(i.render())          # case preserved
i.feed(Key.enter)
assert i.render().endswith("⏎")
i.feed(K("c")); assert i.render() == "c"                       # fresh line after Enter

i = new(modifier_style="words")
i.mod_down("ctrl"); i.feed(K("\x03")); i.mod_up("ctrl")       # Ctrl+C as control code
assert i.render() == "Ctrl+C", repr(i.render())
i.mod_down("ctrl"); i.mod_down("shift"); i.feed(K("T")); i.mods.clear()
assert i.render() == "Ctrl+C Ctrl+Shift+T", repr(i.render())
i.clear()
for _ in range(3): i.feed(Key.backspace)
assert i.render() == "⌫×3", repr(i.render())
# Backspace takes a mistyped character back off the overlay
i = new(space_symbol=" ")
for ch in "pwf": i.feed(K(ch))
i.feed(Key.backspace); i.feed(K("d"))
assert i.render() == "pwd", repr(i.render())
i.feed(Key.enter); i.feed(Key.backspace)            # the line is finished: show the key instead
assert i.render() == "\u232b", repr(i.render())
i = new(backspace_erases=False)
for ch in "ab": i.feed(K(ch))
i.feed(Key.backspace); assert i.render() == "ab \u232b", repr(i.render())
i.clear(); i.mod_down("shift"); i.feed(Key.tab); i.mods.clear()
assert i.render() == "Shift+⇥"
i.clear(); i.mod_down("shift"); i.feed(K("A")); i.mods.clear()
assert i.render() == "A"                                       # Shift alone is not a combo

i = new(modifier_style="words", combo_uppercase=False)
i.mod_down("ctrl"); i.feed(K("c")); assert i.render() == "Ctrl+c"

i = new(max_characters=10)
for ch in "abcdefghijklmnop": i.feed(K(ch))
assert i.render() == "ghijklmnop", repr(i.render())

i = new(pause_hotkey="ctrl+shift+f9")
assert not i.is_hotkey(Key.f9)
i.mod_down("ctrl"); i.mod_down("shift"); assert i.is_hotkey(Key.f9)
i = new(); assert not i.is_hotkey(K("p"))
i.mod_down("ctrl"); i.mod_down("alt"); assert i.is_hotkey(K("p")) and i.hotkey_spec(K("p")) == "ctrl+alt+p"
i = new(pause_hotkey="f9"); assert i.is_hotkey(Key.f9) and not i.is_hotkey(Key.f8)
i = new(modifier_style="words"); assert i.pretty_hotkey() in ("Ctrl+Alt+P", "Ctrl+Option+P")
# Mac: Option changes the character, so match the physical key instead
t.IS_MAC = True
i = new(modifier_style="words"); i.mod_down("ctrl"); i.mod_down("alt")
assert i.is_hotkey(KeyCode(vk=35, char="\u03c0")), "mac ctrl+option+p"
i.cfg["pause_hotkey"] = ""; i.feed(KeyCode(vk=8, char="\u00e7")); assert i.render().endswith("+C"), repr(i.render())
i = new(); i.mod_down("alt"); i.feed(KeyCode(vk=35, char="\u03c0")); assert i.render() == "\u03c0"
t.IS_MAC = False

i = new(); i.mod_down("altgr"); i.mod_down("ctrl"); i.feed(K("@")); assert i.render() == "@"
# history lines and password hiding
def typ(i, text):
    for ch in text:
        i.feed(Key.enter if ch == "\n" else Key.space if ch == " " else K(ch))
i = new(space_symbol=" ", history_lines=2)
typ(i, "cd /tmp\nls\npwd\nx")
assert i.history == ["ls \u23ce", "pwd \u23ce"] and i.render() == "x", (i.history, i.render())
i = new(space_symbol=" ", history_lines=2); typ(i, "ls\n"); i.clear_line()
assert i.history == ["ls \u23ce"] and i.render() == ""
i = new(); typ(i, "ls\nx"); assert i.history == [] and i.render() == "x"
i = new(space_symbol=" "); typ(i, "sudx"); i.feed(Key.backspace); typ(i, "o reboot\nhunter2")
assert i.masked and "hunter2" not in i.render() + "".join(i.history)
typ(i, "\nls"); assert not i.masked and i.render() == "ls", i.render()
i = new(); typ(i, "echo sudo\n"); assert i.masked
i.mod_down("ctrl"); i.feed(K("c")); i.mods.clear(); assert not i.masked
i = new(); typ(i, "ls sudoers\nabc"); assert not i.masked and i.render() == "abc"
i = new(auto_hide_passwords=False); typ(i, "sudo ls\nabc"); assert not i.masked and i.render() == "abc"
i = new(show_special_keys=False); typ(i, "ssh host\npw"); assert i.masked
# themes: every one must clear the WCAG enhanced (AAA) contrast ratio of 7:1
assert abs(t.contrast_ratio("#000000", "#FFFFFF") - 21.0) < 0.01
for th in t.THEMES:
    r = t.contrast_ratio(th["text_color"], th["background_color"])
    assert r >= 7, (th["name"], r)
    print("  %-14s %5.1f:1" % (th["name"], r))
assert t.matching_theme(dict(t.DEFAULTS)) == "Dark"
assert t.matching_theme({"text_color": "#123456", "background_color": "#000000"}) == "Custom"

# Settings validation: wrong kinds of value go back to the default, numbers are kept in range
cfg = dict(t.DEFAULTS)
assert t.clean_settings(cfg) == [] and cfg == t.DEFAULTS                 # the defaults are valid
cfg = dict(t.DEFAULTS, max_characters="abc", font_size=-5, opacity=float("nan"), bold="yes",
           key_labels=[1], position="middle", custom_x="left", margin=True, history_seconds=1e9)
reset = t.clean_settings(cfg)
assert sorted(reset) == ["bold", "custom_x", "key_labels", "margin", "max_characters", "opacity", "position"], reset
assert cfg["max_characters"] == 40 and cfg["font_size"] == 6 and cfg["opacity"] == 0.88
assert cfg["history_seconds"] == 3600 and cfg["key_labels"] == {} and cfg["bold"] is True
cfg = dict(t.DEFAULTS, font_size=28.0, custom_x=640, custom_y=300.5, key_labels={"enter": "Enter"})
assert t.clean_settings(cfg) == [] and cfg["font_size"] == 28 and cfg["custom_y"] == 300
i = new(max_characters=40); i.feed(K("a")); assert i.render() == "a"

import json, os, tempfile
with tempfile.TemporaryDirectory() as d:
    path = os.path.join(d, "s.json")
    open(path, "w").write('{"max_characters": "abc", "theme": "Paper", "settings_version": "x"}')
    cfg, err = t.load_settings(path)
    assert cfg["max_characters"] == 40 and cfg["theme"] == "Paper" and "max_characters" in err, (cfg, err)
    open(path, "w").write("{not json")
    cfg, err = t.load_settings(path)
    assert cfg == t.DEFAULTS and err
    open(path, "w").write(json.dumps(dict(t.DEFAULTS, font_size=28)))
    cfg, err = t.load_settings(path)
    assert cfg["font_size"] == 28 and err is None

import re
assert re.fullmatch(r"\d+\.\d+\.\d+", t.__version__)

print("all logic tests passed")
