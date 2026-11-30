"""The Options menu (from the title screen or the pause menu) and the title screen's Extras.

The game draws the Options menu's names and settings as pictures; only the line describing the row
the cursor is on is laid out as text, and every screen of the menu is laid out again (all at once)
when it opens or the language changes. So the rows are named from that description line, and the
settings are read from the screens' objects (one per screen, all made when the menu opens; the one
in use has 0x1201 at +0x148).
"""
import logging
import re
import struct
import threading
import time

from . import text as T

ACTIVE = 0x1201                 # +0x148 in the Options screen in use

VT_OPT_TOP = 0x00CDF788         # uGUIOptionTop: +0x298 + +0x29C the row (the list scrolls)
VT_OPT_AUDIO = 0x00CDE7D0       # uGUIOptionAudio: +0x268 row; +0x270 mode, +0x274 subwoofer, +0x278 BGM, +0x27C SFX
VT_OPT_DISPLAY = 0x00CDEAD0     # uGUIOptionDisplay: +0x268 Wide / Original
VT_OPT_KEYS = 0x00CDEE18        # uGUIOptionKeyConfigPC: +0x26C row; +0x274 type, +0x278 vibration, +0x27C guide
VT_OPT_LANG = 0x00CDF158        # uGUIOptionLanguage: +0x270 row; +0x274 language, +0x278 subtitles
VT_OPT_MONITOR = 0x00CDF2D8     # uGUIOptionMonitorTuning: +0x26C tab; +0x270 game brightness
VT_OPT_VIDEO = 0x00CDF430       # uGUIOptionPcSetup: +0x26C row; +0x270.. a setting each
VT_OPT_BONUS = 0x00CDF620       # uGUIOptionSpecialSetup
OPTION_VTS = (VT_OPT_TOP, VT_OPT_AUDIO, VT_OPT_DISPLAY, VT_OPT_KEYS, VT_OPT_LANG, VT_OPT_MONITOR, VT_OPT_VIDEO,
              VT_OPT_BONUS)
VT_MANUAL = 0x00CDBBF0          # uGUIManual (Extras: Manual)
VT_GALLERY = 0x00CDB028         # uGUIGallery (Extras: Gallery)

# The description line of each row -> the row's name (the names are pictures)
TOP_NAMES = {
    "Change display ratio.": "Display",
    "Change volume levels and listening modes.": "Audio",
    "View and change control configurations.": "Controls",
    "Adjust screen brightness.": "Brightness",
    "Change display and subtitle languages.": "Language",
    "Adjust various graphical settings.": "Video",
    "Data upload to RE NET can be set to on or off.": "Auto Upload",
    "Change bonus options.": "Bonus",
    "Quit game and return to the title screen.": "Quit Game",
    "Close this menu.": "Back",
}
BONUS_ROWS = {"Turn infinite ammo on/off.": "Infinite Ammo"}
DISPLAY_VALUES = {"Use widescreen 16:9 ratio.": "Wide", "Use original 4:3 ratio.": "Original"}
MONITOR_TABS = {"Adjust monitor's brightness settings.": "Adjust via TV monitor",
                "Adjust game brightness settings.": "Adjust via game settings, up and down to change it, A to use it"}
VIDEO_ROWS = {   # description -> (row, name)
    "Choose screen resolution.": (0, "Resolution"),
    "Display game in a window or full screen.": (1, "Window Setting"),
    "Turn vertical synchronization on or off.": (2, "Vertical Synchronization"),
    "Choose refresh rate.": (3, "Refresh Rate"),
    "Choose frame rate.": (4, "Frame Rate"),
    "Choose FX-AA mode.": (5, "Anti-aliasing"),
    "Choose the rendering quality of shadows.": (6, "Shadow Quality"),
    "Choose texture quality.": (7, "Texture Quality"),
}
VIDEO_VALUES = {1: ["Window", "Full Screen"], 2: ["Off", "On"], 4: ["Variable", "30 FPS", "60 FPS"],
                5: ["Off", "FX-AA", "FX-AA3", "FX-AA3HQ"], 6: ["Low", "Medium", "High"], 7: ["Low", "Medium", "High"]}
# Descriptions said by the mod from the screens' objects instead (rows and settings read there)
QUIET_DESCS = {"Choose dynamic range preset.", "Turn subwoofer on/off.", "Adjust music volume.",
               "Adjust sound and voice volume.", "Choose language displayed in game.", "Turn subtitles on/off.",
               "Choose voiceover language."}
AUDIO_ROWS = ["Listening Mode", "Subwoofer", "BGM", "SFX and Voices"]
LISTENING = ["Home Theater", "TV", "Midnight"]
ON_OFF = ["On", "Off"]
VOLUME_MAX = 241.0
LANG_ROWS = ["Language", "Subtitles", "Voices"]
LANGUAGES = ["Japanese", "English", "French", "Spanish", "German", "Italian"]
KEY_ROWS = ["Control Type", "Vibration", "Button guide"]
KEY_VALUES = [["Alternate", "Original"], ["On", "Off"], ["Controller", "Keyboard"]]
EXTRAS = ["Manual", "Gallery", "Credits", "Wesker Mode"]
TITLE_EXTRAS_AT = 0x27C          # in the title screen object: 42 while Extras' list is up (32 the main menu)
TITLE_EXTRAS_ROW = 0x2B8         # the row on Extras' list


TOP_DEFAULT = ["Display", "Audio", "Controls", "Brightness", "Language", "Video", "Back"]


def _pick(names, i):
    return names[i] if 0 <= i < len(names) else str(i)


class OptionsMixin:
    """Mixed into the App: options_filter (from poll_text) and poll_options."""

    opt_objs = None
    opt_seen = None

    # -- finding the screens' objects (one scan of the game's memory, in the background) ------
    def opt_find(self):
        if getattr(self, "opt_busy", False):
            return
        now = time.monotonic()
        if now - getattr(self, "opt_tried", -99.0) < 3.0:
            return
        self.opt_tried = now
        self.opt_busy = True

        def run():
            try:
                self.opt_found = self.game.find_lives(OPTION_VTS)
            except Exception:
                logging.exception("options find")
            self.opt_busy = False
        threading.Thread(target=run, daemon=True).start()

    def opt_obj(self, vt):
        objs = self.opt_objs or {}
        return objs.get(vt)

    def opt_active(self, vt):
        a = self.opt_obj(vt)
        if not a:
            return False
        try:
            return self.mem.u32(a) == vt and self.mem.u32(a + 0x148) == ACTIVE
        except Exception:
            return False

    def opt_u32(self, vt, off):
        a = self.opt_obj(vt)
        try:
            return self.mem.u32(a + off) if a else None
        except Exception:
            return None

    # -- the laid-out lines ---------------------------------------------------------------
    def options_filter(self, batch, now):
        """Lines of the Options menu: the whole menu laid out again is dropped (the line for the
        row the cursor is on is kept), and each row's line is said with the row's name."""
        if not batch:
            return batch
        binds = sum(1 for _c, _h, r in batch if r.startswith("<BIND ") or r.startswith("<CNTR><BTN "))
        descs = [T.clean(r) for _c, _h, r in batch]
        types = [d for d in descs if re.match(r"^(Type [A-E]|Custom)$", d)]
        if types:
            # (the controls screen's button layout, laid out with its guide: named after it)
            self.opt_key_type = types[-1]
            logging.info("controls layout: %s", types)
        known = [d for d in descs if d in TOP_NAMES or d in DISPLAY_VALUES or d in MONITOR_TABS or d in VIDEO_ROWS
                 or d in QUIET_DESCS]
        if binds or known:
            self.opt_seen = now
            if not self.opt_objs:
                self.opt_find()
        if binds >= 3 or (binds and len(batch) > 15):
            # (the menu laid out again: on opening it, changing the language, or the controls'
            # button guide; the row's line in it is said, the rest not)
            self.opt_whole_at = now
            keep = [b for b in batch if T.clean(b[2]) in TOP_NAMES or T.clean(b[2]) in VIDEO_ROWS
                    or T.clean(b[2]) in DISPLAY_VALUES or T.clean(b[2]) in MONITOR_TABS]
            keep = keep[-1:]
            for b in batch:
                self.text_seen[b[2]] = now
            return [(c, h, self.opt_words(T.clean(r)) or r) for c, h, r in keep]
        video_row = any(d in VIDEO_ROWS for d in descs)
        for w in descs:
            if re.match(r"^\d+x\d+$", w):
                self.opt_res = w
            elif re.match(r"^\d+(\.\d+)?Hz$", w):
                self.opt_hz = w
        # (Extras' Manual: its page number, laid out as "1", "/", "5"; turning a page lays out
        # just the new number)
        if getattr(self, "extras_sub", None) == 51 and len(descs) == 1 and descs[0].isdigit() \
                and getattr(self, "manual_page", None):
            total = self.manual_page.split(" of ")[-1]
            page = "Page %s of %s" % (descs[0], total)
            self.manual_page, self.manual_at = page, now
            return [(0, 0, page)]
        if len(descs) >= 3:
            for i in range(len(descs) - 2):
                if descs[i].isdigit() and descs[i + 1] == "/" and descs[i + 2].isdigit():
                    page = "Page %s of %s" % (descs[i], descs[i + 2])
                    if page != getattr(self, "manual_page", None) or now - getattr(self, "manual_at", 0) > 5:
                        self.manual_page, self.manual_at = page, now
                        return [(0, 0, page)]
                    return []
        out = []
        for c, h, r in batch:
            w = T.clean(r)
            if getattr(self, "extras_sub", None) == 53:
                # (the Gallery: its page, and how much of the films you have seen)
                m = re.match(r"^(\d+)/(\d+)$", w)
                if m:
                    out.append((c, h, "Page %s of %s" % m.groups()))
                    continue
                m = re.match(r"^(\d+) ?%$", w)
                if m:
                    out.append((c, h, "%s percent seen" % m.group(1)))
                    continue
            if w in ("Default", "Options", "Keyboard", "Controller") and \
                    (getattr(self, "opt_screen", None) is not None or now - getattr(self, "opt_whole_at", -99.0) < 3.0
                     or now - getattr(self, "opt_closed_at", -99.0) < 3.0):
                continue            # (the menu's heading and the controls screen's buttons, laid out
                                    # again as its screens change: the mod says the controls' settings)
            if video_row and w not in VIDEO_ROWS and (re.match(r"^\d+x\d+$", w) or w.endswith("Hz") or w in
                                                     ("Window", "Full Screen", "On", "Off", "Variable", "30 FPS",
                                                      "60 FPS", "FX-AA", "FX-AA3", "FX-AA3HQ", "Low", "Medium",
                                                      "High", "Lowest", "Highest")):
                continue            # (the screen's settings, laid out with the row's line: said with it)
            if w in QUIET_DESCS:
                continue            # (said from the screen's object: poll_options)
            if self.opt_active(VT_OPT_KEYS) and (r.startswith("<ICON") or r.startswith("<CNTR><BTN")):
                continue
            said = self.opt_words(w)
            out.append((c, h, said) if said else (c, h, r))
        return out

    def opt_top_row(self):
        a, b = self.opt_u32(VT_OPT_TOP, 0x298), self.opt_u32(VT_OPT_TOP, 0x29C)
        return a + b if a is not None and b is not None and a + b < 20 else None

    def opt_words(self, w):
        """What to say for a line of the Options menu, or None (not one of its lines). (In its
        screens A keeps the changes and B goes back without them.)"""
        if w in TOP_NAMES:
            i = self.opt_top_row()
            if i is not None:
                if not hasattr(self, "opt_top_names"):
                    self.opt_top_names = {}
                self.opt_top_names[i] = TOP_NAMES[w]     # (the rows this menu has: learnt as they are said)
            return "%s. %s" % (TOP_NAMES[w], w)
        if w in DISPLAY_VALUES:
            hint = self.opt_hint() if getattr(self, "opt_screen", None) != VT_OPT_DISPLAY else ""
            return "Display: %s. %s %s" % (DISPLAY_VALUES[w], w, hint)
        if w in BONUS_ROWS:
            return "%s. %s" % (BONUS_ROWS[w], w)
        if w in MONITOR_TABS:
            return "%s. %s" % (MONITOR_TABS[w], w)
        if w in VIDEO_ROWS:
            row, name = VIDEO_ROWS[w]
            val = self.opt_video_value(row)
            words = "%s: %s" % (name, val) if val else name
            if getattr(self, "opt_screen", None) != VT_OPT_VIDEO:
                words = ", ".join(w for w in ("Video", words, self.opt_hint()) if w)   # (the screen opening)
            return words
        return None

    def opt_video_value(self, row):
        if row == 0:
            return getattr(self, "opt_res", None)
        if row == 3:
            return getattr(self, "opt_hz", None)
        v = self.opt_u32(VT_OPT_VIDEO, 0x270 + 4 * row)
        names = VIDEO_VALUES.get(row)
        return _pick(names, v) if names and v is not None else None

    # -- the screens read from their objects ------------------------------------------------
    def poll_options(self):
        found = getattr(self, "opt_found", None)
        if found is not None:
            self.opt_found = None
            self.opt_objs = found
            logging.info("options screens: %s", {("%08X" % k): ("%08X" % v) for k, v in found.items()})
        objs = self.opt_objs
        if not objs:
            self.poll_extras()
            return
        top = objs.get(VT_OPT_TOP)
        try:
            alive = top and self.game.live(top, VT_OPT_TOP)
        except Exception:
            alive = False
        if not alive:
            self.opt_objs = None
            self.opt_state = None
            if getattr(self, "opt_screen", None) is not None:
                self.opt_screen = None      # (the menu's screens gone: closed)
                self.opt_closed_at = time.monotonic()
            return
        screen = None
        for vt in OPTION_VTS:
            if self.opt_active(vt):
                screen = vt
                break
        now = time.monotonic()
        if screen is None:
            # (between two of the menu's screens none is in use for a moment: closed only if it
            # lasts)
            if getattr(self, "opt_screen", None) is not None and now - getattr(self, "opt_screen_at", 0.0) > 1.5:
                self.opt_screen = None
                self.opt_state = None
                self.opt_closed_at = now
                self.title_seen = None      # (back on the title screen's menu: its row is said again)
            if getattr(self, "opt_screen", None) is None:
                self.poll_extras()
            return
        was = getattr(self, "opt_screen", None)
        self.opt_screen = screen
        self.opt_screen_at = now
        st = self.opt_read(screen)
        old = getattr(self, "opt_state", None)
        self.opt_state = st
        if st is None:
            return
        if old is None or old[0] != screen:
            words = self.opt_enter_words(screen, st, was)
            if words:
                self.say_menu(words)
            return
        if st != old:
            words = self.opt_change_words(screen, old, st)
            if words:
                self.say_menu(words)

    def opt_read(self, vt):
        u = lambda off: self.opt_u32(vt, off)
        if vt == VT_OPT_AUDIO:
            return (vt, u(0x268), u(0x270), u(0x274), u(0x278), u(0x27C))
        if vt == VT_OPT_LANG:
            return (vt, u(0x270), u(0x274), u(0x278), u(0x27C))
        if vt == VT_OPT_KEYS:
            return (vt, u(0x26C), u(0x274), u(0x278), u(0x27C))
        if vt == VT_OPT_MONITOR:
            return (vt, u(0x26C), u(0x270))
        return (vt,)

    def opt_value(self, vt, st, row):
        if vt == VT_OPT_AUDIO:
            v = st[2 + row] if 0 <= row < 4 else None
            if v is None:
                return ""
            if row == 0:
                return _pick(LISTENING, v)
            if row == 1:
                return _pick(ON_OFF, v)
            return "%d percent" % round(v * 100 / VOLUME_MAX)
        if vt == VT_OPT_LANG:
            v = st[2 + row] if 0 <= row < 3 else None
            if v is None:
                return ""
            return _pick(ON_OFF, v) if row == 1 else _pick(LANGUAGES, v)
        if vt == VT_OPT_KEYS:
            v = st[2 + row] if 0 <= row < 3 else None
            if row == 0 and v is not None and v > 1:
                # (more than Alternate and Original: a button layout, named from the guide)
                return getattr(self, "opt_key_type", None) or "layout %d" % v
            return _pick(KEY_VALUES[row], v) if v is not None and 0 <= row < 3 else ""
        return ""

    def opt_row_words(self, vt, st):
        if len(st) < 2:
            return None
        row = st[1]
        names = {VT_OPT_AUDIO: AUDIO_ROWS, VT_OPT_LANG: LANG_ROWS, VT_OPT_KEYS: KEY_ROWS}.get(vt)
        if not names or row is None:
            return None
        return "%s: %s" % (_pick(names, row), self.opt_value(vt, st, row))

    def opt_enter_words(self, vt, st, was=None):
        if vt == VT_OPT_TOP:
            # (back from one of its screens: the row's line is laid out again, and said with its
            # name; opening the menu: the row is said from the cursor)
            if was is not None:
                return None
            i = self.opt_top_row()
            names = getattr(self, "opt_top_names", None) or {}
            name = names.get(i) or (_pick(TOP_DEFAULT, i) if i is not None else "")
            return "Options: %s" % name if name else "Options"
        if vt in (VT_OPT_VIDEO, VT_OPT_DISPLAY, VT_OPT_MONITOR):
            return None     # (their rows' lines are laid out as they open, and said with the screen's name)
        title = {VT_OPT_AUDIO: "Audio", VT_OPT_LANG: "Language", VT_OPT_KEYS: "Controls",
                 VT_OPT_MONITOR: "Brightness", VT_OPT_VIDEO: "Video", VT_OPT_DISPLAY: "Display",
                 VT_OPT_BONUS: "Bonus"}.get(vt, "")
        row = self.opt_row_words(vt, st)
        return ", ".join(w for w in (title, row, self.opt_hint()) if w)

    def opt_hint(self):
        """Once a run, on opening one of the menu's screens: A keeps the changes made there, B goes
        back without them."""
        if getattr(self, "opt_hinted", False):
            return ""
        self.opt_hinted = True
        return "A to keep changes, B to cancel"

    def opt_change_words(self, vt, old, st):
        if vt == VT_OPT_MONITOR:
            # (on the game settings tab, up and down set the brightness; A picks the tab and goes back)
            if old[2] != st[2] and st[2] is not None:
                return "Brightness %d" % st[2]
            return None
        if len(st) < 2:
            return None
        if old[1] != st[1]:
            return self.opt_row_words(vt, st)
        row = st[1]
        if row is not None and old[2 + row:3 + row] != st[2 + row:3 + row]:
            return self.opt_value(vt, st, row)
        return None

    # -- Extras (the title screen's) -------------------------------------------------------
    def poll_extras(self):
        """The title screen's Extras: its list (42 at +0x27C, 32 on the main menu), and its
        screens (51 the Manual, 53 the Gallery, 55 the credits)."""
        t = self.game.title()
        if not t:
            self.extras_sub = None
            return
        try:
            sub = self.mem.u32(t + TITLE_EXTRAS_AT)
            row = self.mem.u32(t + TITLE_EXTRAS_ROW)
        except Exception:
            return
        prev = getattr(self, "extras_sub", None)
        self.extras_sub = sub
        if sub == 42 and 0 <= row < len(EXTRAS):
            if prev != 42:
                self.extras_row = row
                self.say_menu("Extras: " + EXTRAS[row])
            elif row != getattr(self, "extras_row", None):
                self.extras_row = row
                self.say_menu(EXTRAS[row])
        elif sub != prev:
            if sub == 32 and prev not in (None, 31, 32):
                self.title_seen = None      # (back on the main menu from Extras: its row is said again)
            elif sub == 51:
                self.say_menu("Manual")
            elif sub == 53:
                self.say_menu("Gallery")
            elif sub == 55:
                self.say_menu("Credits. Press B to stop them.")      # (the credits are pictures)
