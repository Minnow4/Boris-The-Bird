"""
Boris the bird.

Wakes up four times a day (morning, midday, afternoon, evening), checks how he's feeling,
decides where to go and what to do, keeps a diary, works on projects, and composes a melody
every evening. His music skill grows as he practises. On Sunday evenings he has a "big think"
with a cleverer model: he updates his life story and writes a longer piece.

You don't need to edit this file. Change character.md to change who Boris is, and write in
notes-for-boris.md to talk to him.
"""
import datetime as dt
import html
import json
import math
import os
import re
import sys
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).parent
CHARACTER = ROOT / "character.md"
DIARY = ROOT / "diary.json"
STATE = ROOT / "state.json"
NOTES = ROOT / "notes-for-boris.md"
MAKES = ROOT / "makes"
PHOTOS = ROOT / "photos"
TZ = ZoneInfo("Europe/London")

DAILY_MODEL = "claude-haiku-5-5"
WEEKLY_MODEL = "claude-sonnet-5-5"
PRICES = {DAILY_MODEL: (0.10, 0.50), WEEKLY_MODEL: (2.00, 10.00)}  # $ per million tokens (in, out)
ENTRIES_TO_REMEMBER = 12          # about three days of wake-ups, in full detail
DAYS_ON_FRONT_PAGE = 14

NOTES_MARKER = "<!-- Write your message to Boris below this line. -->"
NOTES_TEMPLATE = f"""# Notes for Boris

Leave Boris a message here: say hi, suggest a project, request a tune, or tell him what you
thought of his melodies after playing them. He reads it at his next wake-up, replies in his
diary, and then this box is cleared.

To rate his latest tune, include "rate: 1" to "rate: 5" (or just 👍 / 👎) anywhere in your
message. Ratings teach his learning brain which styles of music you like.

{NOTES_MARKER}

"""

# ---------------------------------------------------------------- the world
PLACES = {
    "nest":    ("🪺", "his home in a crooked old oak. Cosy; the best place to nap."),
    "pond":    ("🦆", "a reedy pond with ducks, frogs and water beetles. Good for foraging and thinking."),
    "orchard": ("🍎", "apple and pear trees, windfalls and worms in the soft ground. The best food."),
    "library": ("📚", "an abandoned library with an old upright piano and books about everything."),
    "station": ("🚂", "an old railway station where trains still rattle past. Full of rhythms."),
    "hill":    ("⛰️", "a windy hill with a view over everything. Good for big thoughts."),
    "square":  ("⛲", "the town square: fountain, notice board, and visitors passing through."),
}
ACTIVITIES = {   # how each activity changes his needs
    "eat":     {"hunger": -45, "happiness": 5},
    "nap":     {"energy": 40},
    "explore": {"curiosity": -30, "energy": -10, "happiness": 10},
    "build":   {"curiosity": -15, "energy": -15, "happiness": 10},
    "compose": {"curiosity": -10, "energy": -10, "happiness": 10},
    "read":    {"curiosity": -20, "happiness": 5},
    "play":    {"happiness": 20, "energy": -10},
    "visit":   {"happiness": 15, "energy": -5, "curiosity": -10},
    "rest":    {"energy": 15, "happiness": 5},
}
ACTIVITY_EMOJI = {"eat": "🍽", "nap": "💤", "explore": "🧭", "build": "🛠", "compose": "🎹",
                  "read": "📖", "play": "🎈", "visit": "👋", "rest": "☕"}
DRIFT = {"energy": -8, "hunger": 10, "happiness": -5, "curiosity": 10}    # every wake-up
OVERNIGHT = {"energy": 45, "hunger": 10}                                  # before the morning one

SLOTS = ["morning", "midday", "afternoon", "evening"]
SLOT_EMOJI = {"morning": "🌅", "midday": "☀️", "afternoon": "🌤", "evening": "🌙"}
SLOT_GUIDE = {
    "morning": "It's morning (about 8am). Wake up, notice the day, and make a plan. "
               "Diary: 1-2 short paragraphs.",
    "midday": "It's midday (about noon). Get stuck into something: your project, or whatever your "
              "needs are telling you. Diary: 1-2 short paragraphs.",
    "afternoon": "It's afternoon (about 4pm). Explore, play, visit somewhere or someone. "
                 "Diary: 1-2 short paragraphs.",
    "evening": "It's evening (about 8pm): your composing and reflecting time. Write the day's LONG "
               "diary entry (3-5 paragraphs separated by blank lines written as \\n\\n): what you did, "
               "what you noticed, how you feel, what's next. Then sit at the library piano (in your "
               "imagination if you're elsewhere) and compose today's melody, and write an honest "
               "practice note about it.",
}
SPECIAL_DAYS = {"01-01": "New Year's Day", "02-14": "Valentine's Day", "10-31": "Halloween",
                "11-05": "Bonfire Night", "12-24": "Christmas Eve", "12-25": "Christmas Day",
                "12-26": "Boxing Day", "12-31": "New Year's Eve"}

# ---------------------------------------------------------------- music
LEVELS = [
    dict(level=1, at=0, bars=[2, 4], times=["4/4"], left="none", durs=[1, 2, 3, 4],
         guide="C major only. Crotchets (1), minims (2), dotted minims (3), semibreves (4). "
               "Mostly step-by-step movement; end on C."),
    dict(level=2, at=7, bars=[4], times=["4/4"], left="none", durs=[0.5, 1, 1.5, 2, 3, 4],
         guide="C or G major. New: quavers (0.5) and dotted crotchets (1.5). Use rests on purpose."),
    dict(level=3, at=18, bars=[4, 8], times=["4/4"], left="none", durs=[0.5, 1, 1.5, 2, 3, 4],
         guide="C, G, F or D major. New: phrases that ask and answer (bars 1-2 ask, 3-4 answer). "
               "Repeat a motif and vary it."),
    dict(level=4, at=33, bars=[8], times=["4/4", "3/4"], left="none", durs=[0.5, 1, 1.5, 2, 3, 4],
         guide="Any major key, plus A, E or D minor. New: waltzes in 3/4, and sharps/flats inside "
               "the tune for colour."),
    dict(level=5, at=63, bars=[8], times=["4/4", "3/4"], left="single", durs=[0.5, 1, 1.5, 2, 3, 4],
         guide="New: a LEFT HAND. One bass note at a time, mostly long notes on the root of the "
               "harmony. Right hand as before."),
    dict(level=6, at=95, bars=[8, 16], times=["4/4", "3/4", "2/4"], left="chords",
         durs=[0.5, 1, 1.5, 2, 3, 4],
         guide="New: left-hand chords (write them like C3+E3+G3). 16-bar pieces can have an A "
               "section, a contrasting B section (maybe in a related key), then return to A."),
    dict(level=7, at=128, bars=[8, 12, 16], times=["4/4", "3/4", "2/4", "6/8"], left="chords",
         durs=[0.25, 0.5, 0.75, 1, 1.5, 2, 3, 4],
         guide="New: both hands moving, syncopation, semiquavers (0.25), 6/8 time. Develop your own "
               "style and bring back motifs from your older tunes."),
]
BAR_BEATS = {"4/4": 4, "3/4": 3, "2/4": 2, "6/8": 3}
RIGHT_RANGE, LEFT_RANGE = (60, 84), (36, 60)          # C4-C6, C2-C4
NOTE_RE = re.compile(r"^([A-G])([#b]?)([0-8])$")
SEMI = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}


def midi(name):
    m = NOTE_RE.match(name)
    if not m:
        return None
    return 12 * (int(m[3]) + 1) + SEMI[m[1]] + {"#": 1, "b": -1, "": 0}[m[2]]


def level_for(tunes):
    return [l for l in LEVELS if tunes >= l["at"]][-1]


def clean_melody(m, lvl, weekly=False):
    """Check a melody follows the rules for Boris's level. Returns (melody, None) or (None, problem)."""
    if not isinstance(m, dict):
        return None, "it's missing"
    time = str(m.get("time", ""))
    if time not in lvl["times"]:
        return None, f"time must be one of {lvl['times']}, not {time!r}"
    per_bar = BAR_BEATS[time]
    allowed_bars = [8, 12, 16] if weekly else lvl["bars"]
    hands = {"right": m.get("right") or m.get("bars"), "left": m.get("left") or []}
    if not isinstance(hands["right"], list) or len(hands["right"]) not in allowed_bars:
        return None, f"right hand must have {' or '.join(map(str, allowed_bars))} bars"
    if lvl["left"] == "none" and hands["left"]:
        return None, "no left hand yet at your level"
    if lvl["left"] != "none" and len(hands["left"]) != len(hands["right"]):
        return None, "left hand must have the same number of bars as the right hand"
    out = {}
    for hand, bars in hands.items():
        lo, hi = RIGHT_RANGE if hand == "right" else LEFT_RANGE
        clean_bars = []
        for i, bar in enumerate(bars, 1):
            notes = []
            try:
                for name, beats in bar:
                    name, beats = str(name).strip(), float(beats)
                    if not any(abs(beats - d) < 1e-6 for d in lvl["durs"]):
                        return None, f"{hand} hand bar {i}: {beats:g} beats isn't allowed (use {lvl['durs']})"
                    if name.lower() != "rest":
                        parts = name.split("+")
                        if len(parts) > 1 and not (hand == "left" and lvl["left"] == "chords"):
                            return None, f"{hand} hand bar {i}: chords aren't allowed there yet"
                        for p in parts:
                            n = midi(p)
                            if n is None:
                                return None, f"{hand} hand bar {i}: {p!r} isn't a note name like C4 or F#4"
                            if not lo <= n <= hi:
                                return None, f"{hand} hand bar {i}: {p} is out of range for that hand"
                    notes.append(["rest" if name.lower() == "rest" else name, beats])
            except (TypeError, ValueError):
                return None, f"{hand} hand bar {i} isn't a list of [note, beats] pairs"
            if abs(sum(b for _, b in notes) - per_bar) > 1e-6:
                return None, (f"{hand} hand bar {i} adds up to {sum(b for _, b in notes):g} beats, "
                              f"but {time} needs exactly {per_bar}")
            clean_bars.append(notes)
        out[hand] = clean_bars
    tempo = max(40, min(200, int(m.get("tempo", 90) or 90)))
    melody = {"title": str(m.get("title", "Untitled")), "key": str(m.get("key", "")), "time": time,
              "tempo": tempo, "right": out["right"], "level": lvl["level"],
              "style": [t for t in (tidy_topic(x) for x in (m.get("style") or [])[:3]) if t]}
    if out["left"]:
        melody["left"] = out["left"]
    return melody, None


def tune_text(bars):
    return " | ".join(" ".join(f"{n}:{b:g}" for n, b in bar) for bar in bars)


# ---------------------------------------------------------------- selfies
EXPRESSIONS = ["happy", "excited", "content", "curious", "sleepy", "sad", "grumpy", "surprised", "proud"]
PROPS = {"eat": "🍎", "read": "📖", "compose": "🎵", "build": "🔨", "explore": "🧭",
         "play": "🎈", "visit": "👋", "rest": "☕", "nap": ""}
SKY = {"morning": ("#ffd6c0", "#bfe3ff"), "midday": ("#8fd3ff", "#d8f1ff"),
       "afternoon": ("#ffc98a", "#ffe8c4"), "evening": ("#16213e", "#33416b")}


def guess_expression(needs):
    if needs["energy"] < 20:
        return "sleepy"
    if needs["hunger"] > 80 or needs["happiness"] < 25:
        return "sad"
    if needs["curiosity"] > 80:
        return "curious"
    return "happy" if needs["happiness"] > 60 else "content"


def scene_svg(location, slot, winter):
    top, bottom = SKY.get(slot, SKY["midday"])
    s = [f"<defs><linearGradient id='sky-{slot}' x1='0' y1='0' x2='0' y2='1'><stop offset='0' stop-color='{top}'/>"
         f"<stop offset='1' stop-color='{bottom}'/></linearGradient></defs>",
         f"<rect width='200' height='200' fill='url(#sky-{slot})'/>"]
    if slot == "evening":
        s += [f"<circle cx='{x}' cy='{y}' r='1.2' fill='#fff' opacity='.8'/>"
              for x, y in ((20, 20), (55, 40), (150, 18), (175, 50), (120, 35), (90, 12))]
        s.append("<circle cx='165' cy='30' r='10' fill='#fdf3c4'/>")
    elif slot == "morning":
        s.append("<circle cx='30' cy='60' r='14' fill='#ffe08a'/>")
    else:
        s.append("<circle cx='168' cy='32' r='14' fill='#ffe08a'/>")
    if location == "library":   # indoors: shelves and a window
        s.append("<rect width='200' height='200' fill='#e9d8b8'/>")
        s.append(f"<rect x='140' y='20' width='45' height='55' rx='4' fill='{top}' stroke='#8b6b45' stroke-width='4'/>")
        for row, y in enumerate((25, 60, 95)):
            s.append(f"<rect x='8' y='{y + 28}' width='110' height='5' fill='#8b6b45'/>")
            for i, x in enumerate(range(12, 112, 11)):
                col = ["#c0603a", "#4f7a5a", "#3e5c8a", "#d9a441", "#7a4f8a"][(i + row) % 5]
                s.append(f"<rect x='{x}' y='{y + 4 + (i % 3) * 2}' width='9' height='{24 - (i % 3) * 2}' fill='{col}'/>")
        s.append("<rect y='160' width='200' height='40' fill='#a77b52'/>")
    elif location == "pond":
        s += ["<rect y='140' width='200' height='60' fill='#8cc084'/>",
              "<ellipse cx='100' cy='178' rx='95' ry='22' fill='#5aa0c8'/>",
              "<text x='150' y='178' font-size='18'>🦆</text>",
              *[f"<path d='M{x} 160 q3 -25 0 -40' stroke='#4f7a3a' stroke-width='3' fill='none'/>" for x in (12, 20, 185)]]
    elif location == "orchard":
        s += ["<rect y='150' width='200' height='50' fill='#8cc084'/>",
              "<rect x='22' y='90' width='10' height='65' fill='#7a5230'/>",
              "<circle cx='27' cy='80' r='28' fill='#5f9e4f'/>",
              *[f"<circle cx='{x}' cy='{y}' r='4' fill='#d9443a'/>" for x, y in ((15, 75), (35, 70), (28, 92), (42, 86))]]
    elif location == "station":
        s += ["<rect y='150' width='200' height='50' fill='#b9b4ad'/>",
              "<rect y='182' width='200' height='4' fill='#6b5b4b'/><rect y='192' width='200' height='4' fill='#6b5b4b'/>",
              *[f"<rect x='{x}' y='180' width='4' height='18' fill='#7a5230'/>" for x in range(5, 200, 18)],
              "<text x='150' y='170' font-size='26'>🚂</text>"]
    elif location == "hill":
        s += ["<ellipse cx='100' cy='215' rx='150' ry='75' fill='#7fb46a'/>",
              "<path d='M0 150 q50 -20 90 -5' stroke='#fff' stroke-width='2' fill='none' opacity='.6'/>"]
    elif location == "square":
        s += ["<rect y='150' width='200' height='50' fill='#cfc6b8'/>",
              *[f"<line x1='{x}' y1='150' x2='{x - 20}' y2='200' stroke='#b5ab9c'/>" for x in range(20, 220, 25)],
              "<text x='148' y='170' font-size='30'>⛲</text>"]
    else:   # nest
        s += ["<path d='M0 150 Q100 130 200 155 L200 200 L0 200 Z' fill='#6b4a2e'/>",
              "<circle cx='175' cy='70' r='30' fill='#5f9e4f' opacity='.8'/>"]
    if winter and location != "library":
        s += [f"<circle cx='{x}' cy='{y}' r='2' fill='#fff' opacity='.9'/>"
              for x, y in ((15, 40), (45, 100), (70, 25), (130, 70), (160, 110), (185, 85), (100, 55), (30, 130))]
    return "".join(s)


def boris_svg(expr, activity, hat):
    tilt = {"curious": -8, "sad": 6, "excited": -3}.get(expr, 0)
    nest = "<ellipse cx='100' cy='158' rx='48' ry='14' fill='#8b6b45'/>" if activity == "nap" else ""
    feet = "" if activity == "nap" else (
        "<path d='M90 154 v8 M86 162 h8 M110 154 v8 M106 162 h8' stroke='#e08a2c' stroke-width='3' stroke-linecap='round'/>")
    wings_up = expr in ("excited", "proud")
    wings = ("<ellipse cx='60' cy='112' rx='10' ry='22' fill='#6e4a2e' transform='rotate(35 60 112)'/>"
             "<ellipse cx='140' cy='112' rx='10' ry='22' fill='#6e4a2e' transform='rotate(-35 140 112)'/>") if wings_up else (
             "<ellipse cx='64' cy='125' rx='10' ry='22' fill='#6e4a2e' transform='rotate(15 64 125)'/>"
             "<ellipse cx='136' cy='125' rx='10' ry='22' fill='#6e4a2e' transform='rotate(-15 136 125)'/>")
    body = ("<ellipse cx='100' cy='118' rx='40' ry='38' fill='#8b5e3c'/>"
            "<ellipse cx='100' cy='130' rx='25' ry='22' fill='#ecd2ad'/>"
            "<path d='M96 82 q4 -12 10 -4' stroke='#6e4a2e' stroke-width='4' fill='none' stroke-linecap='round'/>")
    E = {   # eyes, brows, beak, extras
        "happy": ("<path d='M82 106 q6 -7 12 0 M106 106 q6 -7 12 0' stroke='#2b1d14' stroke-width='3' fill='none' stroke-linecap='round'/>",
                  "<path d='M93 113 l7 9 l7 -9 z' fill='#f2a03d'/>", True, ""),
        "excited": ("<circle cx='88' cy='105' r='7' fill='#2b1d14'/><circle cx='112' cy='105' r='7' fill='#2b1d14'/>"
                    "<circle cx='90' cy='102' r='2.5' fill='#fff'/><circle cx='114' cy='102' r='2.5' fill='#fff'/>",
                    "<path d='M92 113 l8 11 l8 -11 z' fill='#f2a03d'/><path d='M94 116 h12' stroke='#b5651d' stroke-width='2'/>", True,
                    "<text x='40' y='70' font-size='16'>✨</text><text x='145' y='65' font-size='14'>✨</text>"),
        "content": ("<path d='M82 106 h12 M106 106 h12' stroke='#2b1d14' stroke-width='3' stroke-linecap='round'/>",
                    "<path d='M94 112 l6 8 l6 -8 z' fill='#f2a03d'/>", True, ""),
        "curious": ("<circle cx='88' cy='105' r='4.5' fill='#2b1d14'/><circle cx='112' cy='104' r='7' fill='#2b1d14'/>"
                    "<circle cx='114' cy='101' r='2' fill='#fff'/>",
                    "<path d='M94 112 l6 8 l6 -8 z' fill='#f2a03d'/>", False,
                    "<text x='128' y='72' font-size='22' fill='#c0603a' font-family='Georgia'>?</text>"),
        "sleepy": ("<path d='M82 107 q6 4 12 0 M106 107 q6 4 12 0' stroke='#2b1d14' stroke-width='3' fill='none' stroke-linecap='round'/>",
                   "<path d='M94 112 l6 8 l6 -8 z' fill='#f2a03d'/>", False,
                   "<text x='128' y='80' font-size='14' fill='#5b6c8f' font-family='Georgia'>z</text>"
                   "<text x='138' y='66' font-size='18' fill='#5b6c8f' font-family='Georgia'>z</text>"),
        "sad": ("<circle cx='88' cy='107' r='4' fill='#2b1d14'/><circle cx='112' cy='107' r='4' fill='#2b1d14'/>"
                "<path d='M81 98 l12 4 M119 98 l-12 4' stroke='#2b1d14' stroke-width='2.5' stroke-linecap='round'/>",
                "<path d='M94 114 l6 7 l6 -7 z' fill='#f2a03d'/>", False,
                "<path d='M85 114 q-3 6 0 8 q3 -2 0 -8' fill='#7fc3ea'/>"),
        "grumpy": ("<path d='M82 107 h12 M106 107 h12' stroke='#2b1d14' stroke-width='4' stroke-linecap='round'/>"
                   "<path d='M81 97 l13 6 M119 97 l-13 6' stroke='#2b1d14' stroke-width='3' stroke-linecap='round'/>",
                   "<path d='M94 113 l6 7 l6 -7 z' fill='#f2a03d'/>", False,
                   "<text x='130' y='78' font-size='14'>💢</text>"),
        "surprised": ("<circle cx='88' cy='104' r='7' fill='#fff' stroke='#2b1d14' stroke-width='2'/><circle cx='88' cy='104' r='3' fill='#2b1d14'/>"
                      "<circle cx='112' cy='104' r='7' fill='#fff' stroke='#2b1d14' stroke-width='2'/><circle cx='112' cy='104' r='3' fill='#2b1d14'/>",
                      "<ellipse cx='100' cy='118' rx='6' ry='7' fill='#f2a03d'/><ellipse cx='100' cy='119' rx='3' ry='4' fill='#b5651d'/>",
                      False, "<text x='132' y='74' font-size='22' fill='#c0603a' font-family='Georgia' font-weight='bold'>!</text>"),
        "proud": ("<path d='M82 106 q6 -7 12 0 M106 106 q6 -7 12 0' stroke='#2b1d14' stroke-width='3' fill='none' stroke-linecap='round'/>",
                  "<path d='M93 112 l7 8 l7 -8 z' fill='#f2a03d'/>", True, "<text x='135' y='70' font-size='16'>⭐</text>"),
    }[expr]
    eyes, beak, blush, extra = E
    cheeks = ("<circle cx='78' cy='116' r='5' fill='#f29a9a' opacity='.7'/>"
              "<circle cx='122' cy='116' r='5' fill='#f29a9a' opacity='.7'/>") if blush else ""
    hats = {
        "santa": "<path d='M76 86 Q100 50 128 84 Z' fill='#d23b3b'/><rect x='72' y='82' width='58' height='8' rx='4' fill='#fff'/>"
                 "<circle cx='128' cy='62' r='6' fill='#fff'/><path d='M100 58 Q120 52 128 62' stroke='#d23b3b' stroke-width='8' fill='none'/>",
        "party": "<path d='M86 86 L100 50 L114 86 Z' fill='#7a4f8a'/><circle cx='100' cy='50' r='4' fill='#ffd34d'/>"
                 "<path d='M90 76 l18 0 M94 66 l11 0' stroke='#ffd34d' stroke-width='3'/>",
        "scarf": "<path d='M70 134 Q100 146 130 134 L130 142 Q100 154 70 142 Z' fill='#c0603a'/>"
                 "<rect x='112' y='140' width='9' height='20' rx='3' fill='#c0603a'/>",
    }
    hat_svg = "".join(hats[h] for h in hat)
    prop = PROPS.get(activity, "")
    prop_svg = f"<text x='{150 if activity != 'compose' else 40}' y='{140 if activity != 'compose' else 80}' font-size='24'>{prop}</text>" if prop else ""
    if activity == "compose":
        prop_svg += "<text x='145' y='95' font-size='18'>🎶</text>"
    return (f"{nest}<g transform='rotate({tilt} 100 130)'>{wings}{body}{feet}{cheeks}{eyes}{beak}{hat_svg}</g>"
            f"{extra}{prop_svg}")


def selfie_svg(expr, activity, location, slot, date, hatch):
    md = date.strftime("%m-%d")
    hat = []
    if season(date.month) == "winter" and location != "library":
        hat.append("scarf")
    if md in ("12-24", "12-25", "12-26"):
        hat.append("santa")
    elif md == hatch.strftime("%m-%d"):
        hat.append("party")
    return (f"<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 200 200' width='200' height='200'>"
            f"{scene_svg(location, slot, season(date.month) == 'winter')}{boris_svg(expr, activity, hat)}</svg>")


# ---------------------------------------------------------------- loading and saving
def load_json(path, default):
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else default


def save_json(path, data):
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")


def load_state(diary, today):
    state = load_json(STATE, {})
    state.setdefault("hatch_date", diary[0]["date"] if diary else today.isoformat())
    state.setdefault("needs", {"energy": 70, "hunger": 30, "happiness": 70, "curiosity": 60})
    state.setdefault("location", "nest")
    state.setdefault("tunes", sum(1 for e in diary if e.get("melody")))
    state.setdefault("practice_log", [])
    state.setdefault("project", None)
    state.setdefault("past_projects", [])
    state.setdefault("life_story", "")
    state.setdefault("spent_usd", 0.0)
    state.setdefault("brain", {"features": {}, "wakeups": 0, "week_ago": {}})
    return state


def read_note():
    if not NOTES.exists():
        return ""
    text = NOTES.read_text(encoding="utf-8")
    return text.split(NOTES_MARKER, 1)[1].strip() if NOTES_MARKER in text else ""


def nudge(needs, changes):
    for k, v in changes.items():
        needs[k] = max(0, min(100, needs[k] + v))


def describe_needs(n):
    def word(v, words):
        return words[min(len(words) - 1, v * len(words) // 101)]
    return (f"energy {n['energy']}/100 ({word(n['energy'], ['exhausted', 'tired', 'fine', 'lively', 'bursting'])}), "
            f"hunger {n['hunger']}/100 ({word(n['hunger'], ['full', 'peckish', 'hungry', 'very hungry', 'starving'])}), "
            f"happiness {n['happiness']}/100 ({word(n['happiness'], ['miserable', 'low', 'okay', 'cheerful', 'joyful'])}), "
            f"curiosity {n['curiosity']}/100 ({word(n['curiosity'], ['content', 'calm', 'interested', 'itching to explore', 'buzzing with questions'])})")


def season(month):
    return {12: "winter", 1: "winter", 2: "winter", 3: "spring", 4: "spring", 5: "spring",
            6: "summer", 7: "summer", 8: "summer"}.get(month, "autumn")


# ---------------------------------------------------------------- the prompt
def build_prompt(diary, state, slot, now, note, lvl, sunday):
    today = now.date()
    hatch = dt.date.fromisoformat(state["hatch_date"])
    age = (today - hatch).days
    md = today.strftime("%m-%d")
    days = [f"Today is {today.strftime('%A %-d %B %Y')} ({season(today.month)}). You are {age} days old."]
    if md == hatch.strftime("%m-%d") and age > 0:
        days.append("It's your hatch-day anniversary - your birthday!")
    elif age == 0:
        days.append("Today is the day you hatched.")
    if md in SPECIAL_DAYS:
        days.append(f"It's {SPECIAL_DAYS[md]}.")

    lines = [CHARACTER.read_text(encoding="utf-8"), "",
             "# Your world", *[f"- {k}: {v[1]}" for k, v in PLACES.items()], "",
             "# Right now", *days, SLOT_GUIDE[slot],
             f"You are at the {state['location']}. How you feel: {describe_needs(state['needs'])}.",
             "Let your needs guide you: if you're hungry, go and eat; if exhausted, nap; if bursting "
             "with curiosity, explore or build. You don't have to obey them perfectly, but they matter.", ""]

    if state["life_story"]:
        lines += ["# Your life story so far (your long-term memory)", state["life_story"], ""]
    lines.append("# Your recent diary (oldest first)")
    recent = diary[-ENTRIES_TO_REMEMBER:]
    if not recent:
        lines.append("(empty - this is your very first wake-up!)")
    for e in recent:
        where = f"{e.get('location', '?')}, {e.get('activity', '?')}"
        lines.append(f"- {e['date']} {e.get('slot', 'evening')} ({where}; mood: {e['mood']}): {e['diary']}")
        if e.get("note"):
            lines.append(f"  (your friend wrote: {e['note']!r}; you replied: {e.get('reply', '')!r})")
    lines.append("")

    lines += brain_instincts(state["brain"])
    lines.append("# Your project")
    p = state["project"]
    if p:
        lines.append(f"Current project: {p['name']} - goal: {p['goal']}. Progress so far: "
                     + " / ".join(p.get("updates", [])[-5:]))
    else:
        lines.append("No project at the moment. Start one when you feel like it (something that takes "
                     "several wake-ups: a game, a map, a collection, a songbook...).")
    if state["past_projects"]:
        lines.append("Past projects: " + ", ".join(f"{x['name']} ({x['status']})" for x in state["past_projects"][-8:]))
    made = sorted(p.name for p in MAKES.glob("*.html")) if MAKES.exists() else []
    lines += ["Pages you've made: " + (", ".join(made) or "none yet"), ""]

    if note:
        lines += ["# A note from your friend (they play your tunes on the piano)", note,
                  "Reply to it in 'reply'. If it gives feedback on your music, take it seriously in "
                  "your practice note.", ""]

    if slot == "evening":
        nxt = next((l for l in LEVELS if l["at"] > state["tunes"]), None)
        lines += ["# Your music", f"You are a level {lvl['level']} composer with {state['tunes']} tunes written"
                  + (f"; you reach level {nxt['level']} at {nxt['at']} tunes." if nxt else " (top level!)."),
                  f"Level {lvl['level']} focus: {lvl['guide']}",
                  "Rules your melody MUST follow (it gets checked):",
                  f"- time signature: one of {lvl['times']}. Beats are counted in crotchets, so every bar "
                  f"adds up to exactly {', '.join(f'{BAR_BEATS[t]} in {t}' for t in lvl['times'])}.",
                  f"- {' or '.join(map(str, lvl['bars']))} bars.",
                  f"- note lengths allowed (in beats): {lvl['durs']}.",
                  "- each note is [name, beats]; name is a letter A-G, optional # or b, then octave "
                  "(C4 = middle C), or \"rest\".",
                  "- right hand stays between C4 and C6." + (
                      "" if lvl["left"] == "none" else
                      " Left hand (\"left\") stays between C2 and C4, with the same number of bars."
                      + (" Left-hand chords are written C3+E3+G3." if lvl["left"] == "chords" else
                         " Left hand plays ONE note at a time.")),
                  "Build on what you've learned: look at your practice notes and recent tunes, try the "
                  "thing you said you'd try, and don't just repeat yourself."]
        if state["practice_log"]:
            lines.append("Your recent practice notes: " + " / ".join(
                f"{x['date']}: {x['note']}" for x in state["practice_log"][-5:]))
        tunes = [e["melody"] for e in diary if e.get("melody")][-4:]
        for t in tunes:
            lines.append(f"Recent tune '{t['title']}' ({t['key']}, {t['time']}): "
                         f"{tune_text(t.get('right') or t.get('bars'))}")
        lines.append("")

    fields = [
        f'  "location": one of {list(PLACES)}',
        f'  "activity": one of {list(ACTIVITIES)}',
        '  "mood": "one or two words"',
        '  "diary": "your diary entry"',
        '  "project": null if nothing changed, or {"name": "...", "goal": "...", "update": "what you did on '
        'it this time", "status": "active" or "done" or "dropped"}',
        '  "make": null, or a small self-contained web page you made (all CSS/JS inside, no outside links): '
        '{"filename": "short-name.html", "title": "...", "html": "<!DOCTYPE html>..."}',
        '  "reply": null, or your reply to your friend\'s note',
        f'  "selfie": {{"expression": one of {EXPRESSIONS} (how you look right now), "caption": "a short selfie caption"}}',
        '  "topics": 1-4 short lowercase things that caught your attention this time (e.g. "trains", "frost", "water beetles")',
        '  "enjoyment": how much you enjoyed this part of your day, 1-10 (be honest - boring is fine)'
    ]
    if slot == "evening":
        fields += ['  "melody": {"title": "...", "key": "C major", "time": "4/4", "tempo": 90, '
                   '"style": ["2-3 words describing it, e.g. waltz, gentle, leaps"], "right": [[["E4", 1], ["D4", 1], ["C4", 2]], ...]'
                   + (', "left": [[["C3", 4]], ...]' if lvl["left"] != "none" else "") + "}",
                   '  "practice_note": "an honest critique of today\'s tune and ONE specific thing to try next time"']
    if sunday:
        lines += ["# Sunday big think",
                  "It's Sunday evening: time to look back on your week.",
                  "1. Rewrite your life story (max ~250 words), keeping the important older memories and "
                  "adding this week's. This is how you'll remember things in the future.",
                  "2. Write a longer 'weekly_piece' (8, 12 or 16 bars, same rules as your melody) that "
                  "develops the best ideas from this week's tunes.", ""]
        fields += ['  "weekly_piece": {same format as melody}',
                   '  "life_story": "your updated life story"']
    lines += ["Reply with ONLY a JSON object, nothing else:", "{", ",\n".join(fields), "}"]
    return "\n".join(lines)


# ---------------------------------------------------------------- Boris's learning brain
# A small reinforcement-learning model. Every place, activity and topic has a learned "value":
# how rewarding it has turned out to be for Boris. After each wake-up the things he did are
# nudged towards the reward he got (his own enjoyment, whether his happiness went up, and any
# rating from his friend). Values slowly fade back towards 0 if not revisited, so his tastes
# drift over time. Before each wake-up the model suggests what it expects he'll enjoy, with a
# curiosity bonus for things he hasn't tried much (so he keeps exploring).
FORGET = 0.995          # per wake-up: unvisited tastes fade (half-life roughly a month)
MIN_RATE = 0.15         # how strongly one new experience can move a value
CURIOSITY = 0.35        # bonus for rarely-tried things


def tidy_topic(t):
    t = re.sub(r"[^a-z0-9 '\-]", "", str(t).lower()).strip()
    return " ".join(t.split()[:3])


def brain_update(brain, keys, reward):
    """Move each feature's value towards the reward. Returns {key: change}."""
    feats, changes = brain.setdefault("features", {}), {}
    for k in dict.fromkeys(keys):
        f = feats.setdefault(k, {"value": 0.0, "n": 0})
        rate = max(MIN_RATE, 1 / (f["n"] + 1))
        old = f["value"]
        f["value"] = round(old + rate * (reward - old), 4)
        f["n"] += 1
        changes[k] = f["value"] - old
    return changes


def brain_forget(brain):
    brain["wakeups"] = brain.get("wakeups", 0) + 1
    for f in brain.get("features", {}).values():
        f["value"] = round(f["value"] * FORGET, 4)


def brain_score(brain, key):
    f = brain.get("features", {}).get(key, {"value": 0.0, "n": 0})
    total = max(1, brain.get("wakeups", 1))
    return f["value"] + CURIOSITY * (math.log(total + 1) / (f["n"] + 1)) ** 0.5


def brain_instincts(brain):
    places = sorted(PLACES, key=lambda p: -brain_score(brain, f"place:{p}"))
    acts = sorted(ACTIVITIES, key=lambda a: -brain_score(brain, f"activity:{a}"))
    feats = brain.get("features", {})
    topics = [(k[6:], f) for k, f in feats.items() if k.startswith("topic:")]
    loved = [t for t, f in sorted(topics, key=lambda x: -x[1]["value"]) if f["value"] > 0.2][:6]
    gone_off = [t for t, f in sorted(topics, key=lambda x: x[1]["value"]) if f["value"] < -0.2 and f["n"] >= 2][:3]
    fresh = [t for t, f in topics if f["n"] == 1][-4:]
    lines = ["# Your instincts (learned from your own experiences - not rules, just pulls)",
             f"Places you expect to enjoy: {', '.join(places[:3])}. Activities: {', '.join(acts[:3])}."]
    if loved:
        lines.append("Things you've grown to love: " + ", ".join(loved) + ".")
    if gone_off:
        lines.append("Things you've gone off: " + ", ".join(gone_off) + ".")
    if fresh:
        lines.append("New curiosities you've only met once: " + ", ".join(fresh) + ".")
    return lines + [""]


def parse_rating(note):
    """Friend's rating from a note: 'rate: 4' (1-5), or 👍 / 👎. Returns -1..1 or None."""
    m = re.search(r"rat(?:e|ing)\s*[:=]?\s*([1-5])", note or "", re.I)
    if m:
        return (int(m[1]) - 3) / 2
    if "👍" in (note or ""):
        return 1.0
    if "👎" in (note or ""):
        return -1.0
    return None


def interests_html(brain):
    feats = brain.get("features", {})
    week = brain.get("week_ago", {})
    items = sorted(((k, f) for k, f in feats.items() if f["n"] >= 1), key=lambda x: -abs(x[1]["value"]))[:10]
    if not items:
        return ""
    rows = ""
    for k, f in sorted(items, key=lambda x: -x[1]["value"]):
        kind, name = k.split(":", 1)
        icon = {"place": PLACES.get(name, ("📍",))[0], "activity": ACTIVITY_EMOJI.get(name, "•"),
                "topic": "💡", "music": "🎵"}.get(kind, "•")
        v = f["value"]
        diff = v - week.get(k, 0.0)
        trend = "↑" if diff > 0.05 else "↓" if diff < -0.05 else ""
        width, left = abs(v) * 50, 50 if v >= 0 else 50 - abs(v) * 50
        colour = "#c0603a" if v >= 0 else "#8aa0b8"
        rows += (f"<span>{icon} {html.escape(name)} <small>{trend}</small></span><span class='meter' "
                 f"style='position:relative'><i style='position:absolute;left:{left}%;width:{width}%;"
                 f"background:{colour}'></i></span>")
    return (f"<div class='card'><h2 style='margin-top:0'>🧠 What I'm into</h2><p><small>Learned from my own "
            f"experiences: orange = loves it, blue = gone off it, ↑↓ = change this week.</small></p>"
            f"<div class='needs' style='grid-template-columns:11rem 1fr'>{rows}</div></div>")


# ---------------------------------------------------------------- talking to the AI
def ask(model, messages):
    import anthropic
    key = re.sub(r"\s", "", os.environ.get("ANTHROPIC_API_KEY", ""))   # strip stray spaces/newlines
    if not key:
        sys.exit("No ANTHROPIC_API_KEY secret found - add it in Settings > Secrets and variables > Actions.")
    msg = anthropic.Anthropic(api_key=key).messages.create(
        model=model, max_tokens=12000 if model == WEEKLY_MODEL else 8000, messages=messages)
    text = "".join(b.text for b in msg.content if b.type == "text")
    pin, pout = PRICES[model]
    return text, (msg.usage.input_tokens * pin + msg.usage.output_tokens * pout) / 1e6


def fake_ask(model, messages, slot, sunday, lvl, broken_first):
    """Pretend AI for --test runs."""
    attempt = len(messages) // 2
    l = lvl["level"]
    right = [[["E4", 1], ["D4", 1], ["C4", 2]], [["G4", 3], ["C4", 1]]]
    if l >= 2:
        right = [[["E4", 1], ["D4", 0.5], ["C4", 0.5], ["G4", 2]]] * min(8, lvl["bars"][-1])
    left = [[["C3+E3+G3" if lvl["left"] == "chords" else "C3", 4]]] * len(right)
    tune = {"title": f"Test tune L{l}", "key": "C major", "time": "4/4", "tempo": 96, "right": right,
            "style": ["gentle", "stepwise"]}
    if lvl["left"] != "none":
        tune["left"] = left
    if broken_first and attempt == 0:
        tune = {**tune, "right": [[["E4", 1], ["D4", 1]]] * 2}
    out = {"location": "library" if slot == "evening" else "orchard",
           "activity": "compose" if slot == "evening" else "eat", "mood": "testy",
           "diary": f"A pretend {slot}.\n\nSecond paragraph.", "reply": "Thanks for the note!",
           "topics": [["apples", "frost"], ["trains"], ["water beetles", "frost"], ["the piano"]][SLOTS.index(slot)],
           "enjoyment": [8, 6, 3, 9][SLOTS.index(slot)],
           "selfie": {"expression": ["happy", "curious", "sleepy", "excited"][SLOTS.index(slot)], "caption": f"me, this {slot}"},
           "project": {"name": "Map of the town", "goal": "draw every place", "update": f"{slot} sketch",
                       "status": "active"},
           "make": {"filename": "map.html", "title": "Town map", "html": "<!DOCTYPE html><h1>Map</h1>"}}
    if slot == "evening":
        out["melody"], out["practice_note"] = tune, "The ending was weak; next time try a leap up before resolving."
    if sunday:
        out["weekly_piece"] = {**tune, "title": "Sunday piece", "right": right * (8 // len(right))}
        if "left" in tune:
            out["weekly_piece"]["left"] = left * (8 // len(right))
        out["life_story"] = "I hatched in December in a crooked oak and taught myself the piano."
    return json.dumps(out), 0.0


def parse(reply):
    reply = re.sub(r"^```(json)?|```$", "", reply.strip(), flags=re.M).strip()
    return json.loads(reply[reply.find("{"): reply.rfind("}") + 1])


def safe_filename(name):
    name = re.sub(r"[^a-z0-9-]", "-", str(name).lower().removesuffix(".html")).strip("-")[:40]
    return (name or "thing") + ".html"


# ---------------------------------------------------------------- website
PLAYER_JS = """<script>
const SEMI={C:0,D:2,E:4,F:5,G:7,A:9,B:11};
function freq(n){const m=n.match(/^([A-G])([#b]?)(\\d)$/);const s=SEMI[m[1]]+(m[2]=='#'?1:m[2]=='b'?-1:0);
 return 440*Math.pow(2,(12*(+m[3]+1)+s-69)/12);}
let ctx;
function playPart(bars,beat,start,vol){let at=start;
 for(const bar of bars)for(const [n,b] of bar){const d=b*beat;
  if(n!='rest')for(const p of n.split('+')){const o=ctx.createOscillator(),g=ctx.createGain();
   o.type='triangle';o.frequency.value=freq(p);g.gain.setValueAtTime(0.0001,at);
   g.gain.exponentialRampToValueAtTime(vol,at+0.02);g.gain.exponentialRampToValueAtTime(0.0001,at+d*0.95);
   o.connect(g).connect(ctx.destination);o.start(at);o.stop(at+d);}
  at+=d;}}
function play(btn){ctx=ctx||new (window.AudioContext||window.webkitAudioContext)();
 const t=JSON.parse(btn.dataset.tune),beat=60/t.tempo,start=ctx.currentTime+0.1;
 playPart(t.right,beat,start,0.25);if(t.left)playPart(t.left,beat,start,0.12);}
</script>"""

CSS = """
body{font-family:Georgia,serif;background:#fdf6ec;color:#3b2f2f;max-width:720px;margin:2rem auto;padding:0 1rem;line-height:1.6}
h1{font-size:2.2rem;margin-bottom:0} small,.dim{color:#9a7b5f;font-weight:normal}
nav a{margin-right:1rem}
.card,article{background:#fff;border-radius:14px;padding:.8rem 1.2rem;margin:1rem 0;box-shadow:0 2px 8px #0001}
.slot{border-top:1px dashed #e8dccb;padding-top:.4rem;margin-top:.6rem}
.slot:first-of-type{border-top:0} .slot::after{content:'';display:block;clear:both}
.pic{float:right;width:130px;margin:.2rem 0 .5rem 1rem;text-align:center}
.pic img{width:130px;border-radius:12px;display:block} figcaption{font-size:.75rem;color:#9a7b5f;line-height:1.3;margin-top:.2rem}
.big{float:right;width:180px;margin:0 0 .5rem 1rem;text-align:center} .big img{width:180px;border-radius:14px}
@media (max-width:520px){.pic,.pic img{width:100px}.big,.big img{width:130px}}
a{color:#c0603a}
.needs{display:grid;grid-template-columns:7rem 1fr;gap:.2rem .6rem;align-items:center;font-size:.9rem}
.meter{height:.6rem;background:#f1e6d6;border-radius:6px;overflow:hidden}
.meter i{display:block;height:100%;background:#c0603a}
.tune{background:#f6efe4;border-radius:10px;padding:.2rem .9rem;margin:.6rem 0}
.notes{font-family:ui-monospace,Menlo,monospace;font-size:1rem;line-height:2;margin:.2rem 0}
.n{display:inline-block;margin:0 .22rem} .n sub{color:#9a7b5f;font-size:.7em;margin-left:1px}
.bar{color:#c0603a;margin:0 .15rem} .hand{display:inline-block;width:2.2rem;color:#9a7b5f;font-size:.8rem}
.note{background:#eef4ea;border-radius:10px;padding:.3rem .9rem;margin:.5rem 0;font-size:.95rem}
.grid{display:flex;flex-wrap:wrap;gap:.4rem;margin:.4rem 0 .6rem;font-family:ui-monospace,Menlo,monospace}
.bx{background:#fff;border-radius:8px;padding:.2rem .5rem;min-width:6rem} .bx>small{font-size:.65rem}
.bx .lh{border-top:1px solid #e8dccb;color:#6b5546}
button{font:inherit;font-size:.85rem;border:0;border-radius:20px;padding:.15rem .8rem;background:#c0603a;color:#fff;cursor:pointer}
"""

LEGEND = ("<p><small>🎹 Reading Boris's tunes: each note shows its name, and the small number after it is "
          "how many beats to hold it (1 = crotchet, 2 = minim, ½ = quaver, ¼ = semiquaver). C4 is middle C, "
          "♯ = black key to the right, ♭ = black key to the left, | ends a bar. RH = right hand, LH = left "
          "hand; chords like C3+E3+G3 are played together.</small></p>")

FRACTIONS = {0.25: "¼", 0.5: "½", 0.75: "¾", 1.5: "1½"}


def note_label(name, beats):
    # "Bb4" -> "B♭4" (only the accidental changes, never the letter B itself)
    shown = name if name == "rest" else "+".join(
        p[0] + p[1:].replace("b", "♭").replace("#", "♯") for p in name.split("+"))
    return f"<span class='n'>{html.escape(shown)}<sub>{FRACTIONS.get(beats, f'{beats:g}')}</sub></span>"


def bars_html(bars):
    inner = " <span class='bar'>|</span> ".join(" ".join(note_label(n, b) for n, b in bar) for bar in bars)
    return f"<span class='bar'>|</span> {inner} <span class='bar'>||</span>"


def melody_html(m, label="🎹"):
    right = m.get("right") or m.get("bars")
    data = html.escape(json.dumps({"tempo": m["tempo"], "right": right, "left": m.get("left")}))
    lvl = f" · level {m['level']}" if m.get("level") else ""
    out = (f"<div class='tune'><p>{label} <b>{html.escape(m['title'])}</b> <small>· {html.escape(m['key'])} · "
           f"{m['time']} · {m['tempo']} bpm{lvl}</small> "
           f"<button onclick='play(this)' data-tune='{data}'>▶ Play</button></p>")
    if not m.get("left"):
        return out + f"<p class='notes'>{bars_html(right)}</p></div>"
    # two hands: one box per bar, right hand on top, left hand underneath
    boxes = "".join(
        f"<div class='bx'><small>{i}</small><div>{' '.join(note_label(n, b) for n, b in r)}</div>"
        f"<div class='lh'>{' '.join(note_label(n, b) for n, b in l)}</div></div>"
        for i, (r, l) in enumerate(zip(right, m["left"]), 1))
    return out + f"<p class='dim' style='font-size:.8rem;margin:0'>top = right hand · bottom = left hand</p><div class='grid'>{boxes}</div></div>"


def paragraphs(text):
    return "".join(f"<p>{html.escape(p.strip())}</p>" for p in str(text).split("\n\n") if p.strip())


def entry_html(e):
    slot = e.get("slot", "evening")
    place = PLACES.get(e.get("location"), ("", ""))[0]
    where = (f"{place} {html.escape(e.get('location', ''))} · {ACTIVITY_EMOJI.get(e.get('activity'), '')} "
             f"{html.escape(e.get('activity', ''))} · ") if e.get("location") else ""
    pic = (f"<figure class='pic'><img src='photos/{e['photo']}' alt='Boris looking {e.get('expression', '')}'>"
           f"<figcaption>{html.escape(e.get('caption', ''))}</figcaption></figure>") if e.get("photo") else ""
    out = f"<div class='slot'>{pic}<b>{SLOT_EMOJI.get(slot, '')} {slot}</b> <small>· {where}{html.escape(e['mood'])}</small>"
    out += paragraphs(e["diary"])
    if e.get("level_up"):
        out += f"<p>⭐ <b>Levelled up to music level {e['level_up']}!</b></p>"
    if e.get("note"):
        out += (f"<div class='note'>✉️ <b>Note from my friend:</b> {html.escape(e['note'])}<br>"
                f"<b>My reply:</b> {html.escape(e.get('reply') or '')}</div>")
    if e.get("project_update"):
        out += f"<p><small>🛠 Project: {html.escape(e['project_update'])}</small></p>"
    if e.get("melody"):
        out += melody_html(e["melody"])
    if e.get("learned"):
        bits = ", ".join(f"{html.escape(k.split(':', 1)[1])} {'↑' if v > 0 else '↓'}" for k, v in e["learned"])
        out += f"<p><small>🧠 Learned: {bits} <span class='dim'>(enjoyed it {e.get('enjoyment', '?')}/10)</span></small></p>"
    if e.get("practice_note"):
        out += f"<p><small>📝 Practice note: {html.escape(e['practice_note'])}</small></p>"
    if e.get("weekly_piece"):
        out += melody_html(e["weekly_piece"], "🎼 Sunday piece:")
    if e.get("make_file"):
        out += f"<p>🛠 Made: <a href='makes/{e['make_file']}'>{html.escape(e.get('make_title', ''))}</a></p>"
    return out + "</div>"


def page(title, body):
    return (f"<!DOCTYPE html><html><head><meta charset='utf-8'><meta name='viewport' "
            f"content='width=device-width, initial-scale=1'><title>{title}</title><style>{CSS}</style></head>"
            f"<body><h1>🐦 Boris's corner</h1><nav><a href='index.html'>Home</a><a href='songbook.html'>"
            f"Songbook</a><a href='archive.html'>Full diary</a></nav>{body}{PLAYER_JS}</body></html>")


def days_html(diary):
    by_day = {}
    for e in diary:
        by_day.setdefault(e["date"], []).append(e)
    return "".join(
        f"<article><h3>{dt.date.fromisoformat(d).strftime('%A %-d %B %Y')}</h3>"
        + "".join(entry_html(e) for e in sorted(es, key=lambda e: SLOTS.index(e.get('slot', 'evening'))))
        + "</article>"
        for d, es in sorted(by_day.items(), reverse=True))


def build_website(diary, state):
    n, last = state["needs"], diary[-1] if diary else {}
    lvl = level_for(state["tunes"])
    nxt = next((l for l in LEVELS if l["at"] > state["tunes"]), None)
    repo = os.environ.get("GITHUB_REPOSITORY", "")
    note_link = (f"<p>✉️ <a href='https://github.com/{repo}/edit/main/notes-for-boris.md'>Leave Boris a note</a> "
                 f"<small>(he reads it at his next wake-up)</small></p>") if repo else ""
    meters = "".join(f"<span>{k} <small>{v}</small></span><span class='meter'><i style='width:{v}%'></i></span>"
                     for k, v in n.items())
    p = state["project"]
    status = (
        f"<div class='card'>"
        + (f"<figure class='big'><img src='photos/{last['photo']}' alt='Boris right now'>"
           f"<figcaption>{html.escape(last.get('caption', ''))}</figcaption></figure>" if last.get("photo") else "")
        + "<h2 style='margin-top:0'>Right now</h2>"
        f"<p>{PLACES[state['location']][0]} At the <b>{state['location']}</b>"
        + (f", last seen {ACTIVITY_EMOJI.get(last.get('activity'), '')} {last.get('activity', '')} "
           f"<small>({last.get('slot', '')}, {last.get('date', '')}) · feeling {html.escape(last.get('mood', ''))}</small>"
           if last else "") + "</p>"
        f"<div class='needs'>{meters}</div>"
        f"<p>🎹 Music level <b>{lvl['level']}</b> · {state['tunes']} tunes written"
        + (f" · next level at {nxt['at']}" if nxt else " · top level!") + "</p>"
        + (f"<p>🛠 Working on: <b>{html.escape(p['name'])}</b> <small>— {html.escape(p['goal'])}</small></p>" if p else "")
        + note_link + "<div style='clear:both'></div></div>")
    story = (f"<div class='card'><h2 style='margin-top:0'>My story so far</h2>{paragraphs(state['life_story'])}</div>"
             if state["life_story"] else "")
    makes = {e["make_file"]: e.get("make_title", e["make_file"]) for e in diary if e.get("make_file")}
    things = "".join(f"<li><a href='makes/{f}'>{html.escape(t)}</a></li>" for f, t in makes.items())
    cutoff = (dt.date.fromisoformat(diary[-1]["date"]) - dt.timedelta(days=DAYS_ON_FRONT_PAGE)).isoformat() if diary else ""
    recent = [e for e in diary if e["date"] > cutoff]
    (ROOT / "index.html").write_text(page("Boris's corner",
        "<p><small>An AI bird who wakes up four times a day and lives his own little life.</small></p>"
        + status + interests_html(state["brain"]) + story + f"<h2>Things I've made</h2><ul>{things or '<li>Nothing yet!</li>'}</ul>"
        + "<h2>Diary</h2>" + (days_html(recent) or "<p>No entries yet.</p>")), encoding="utf-8")
    (ROOT / "archive.html").write_text(page("Boris's full diary", "<h2>Every diary entry</h2>" + days_html(diary)),
                                       encoding="utf-8")
    songs = ""
    for e in reversed(diary):
        for key, label in (("weekly_piece", "🎼"), ("melody", "🎹")):
            if e.get(key):
                songs += (f"<article><small>{e['date']}</small>{melody_html(e[key], label)}"
                          + (f"<p><small>📝 {html.escape(e['practice_note'])}</small></p>"
                             if key == "melody" and e.get("practice_note") else "") + "</article>")
    (ROOT / "songbook.html").write_text(page("Boris's songbook",
        f"<h2>Songbook</h2><p>Music level <b>{lvl['level']}</b> · {state['tunes']} tunes. "
        f"<small>{html.escape(lvl['guide'])}</small></p>" + LEGEND + (songs or "<p>No tunes yet.</p>")),
        encoding="utf-8")


# ---------------------------------------------------------------- one wake-up
def slot_for(hour):
    return "morning" if hour < 10 else "midday" if hour < 14 else "afternoon" if hour < 18 else "evening"


def main():
    args = sys.argv[1:]
    test = "--test" in args
    now = dt.datetime.now(TZ)
    for a in args:
        if a.startswith("--date="):
            now = dt.datetime.fromisoformat(a[7:]).replace(tzinfo=TZ)
    slot = next((a[7:] for a in args if a.startswith("--slot=")), slot_for(now.hour))
    sunday = (now.weekday() == 6 and slot == "evening") or "--sunday" in args
    if sunday:
        slot = "evening"

    diary = load_json(DIARY, [])
    state = load_state(diary, now.date())
    nudge(state["needs"], OVERNIGHT if slot == "morning" else {})
    nudge(state["needs"], DRIFT)
    note = read_note()
    brain = state["brain"]
    brain_forget(brain)
    rating = parse_rating(note)
    rated_tune = next((e for e in reversed(diary) if e.get("melody")), None) if rating is not None else None
    if rated_tune:   # the friend's rating teaches Boris about the style of his last tune
        brain_update(brain, [f"music:{t}" for t in rated_tune["melody"].get("style", [])] + ["activity:compose"], rating)
    lvl = level_for(state["tunes"])
    model = WEEKLY_MODEL if sunday else DAILY_MODEL

    messages = [{"role": "user", "content": build_prompt(diary, state, slot, now, note, lvl, sunday)}]
    day, melody, piece = None, None, None
    for attempt in range(3):
        reply, cost = (fake_ask(model, messages, slot, sunday, lvl, "--broken-tune" in args) if test
                       else ask(model, messages))
        state["spent_usd"] = round(state["spent_usd"] + cost, 5)
        problems = []
        try:
            day = parse(reply)
        except (json.JSONDecodeError, ValueError) as err:
            day, problems = None, [f"your reply wasn't valid JSON ({err})"]
        if day is not None and slot == "evening":
            melody, err = clean_melody(day.get("melody"), lvl)
            if err:
                problems.append(f"melody: {err}")
        if day is not None and sunday:
            piece, err = clean_melody(day.get("weekly_piece"), lvl, weekly=True)
            if err:
                problems.append(f"weekly_piece: {err}")
        if not problems:
            break
        print(f"attempt {attempt + 1} had problems: {problems}")
        messages += [{"role": "assistant", "content": reply},
                     {"role": "user", "content": "Some rules were broken:\n- " + "\n- ".join(problems)
                      + "\nPlease reply with the whole JSON object again, fixed."}]
    if day is None:
        sys.exit("Boris's reply couldn't be understood after 3 tries.")

    location = day.get("location") if day.get("location") in PLACES else state["location"]
    activity = day.get("activity") if day.get("activity") in ACTIVITIES else "rest"
    state["location"] = location
    nudge(state["needs"], ACTIVITIES[activity])

    entry = {"date": now.date().isoformat(), "slot": slot, "location": location, "activity": activity,
             "mood": str(day.get("mood", "?")), "diary": str(day.get("diary", ""))}
    selfie = day.get("selfie") if isinstance(day.get("selfie"), dict) else {}
    expr = selfie.get("expression") if selfie.get("expression") in EXPRESSIONS else guess_expression(state["needs"])
    PHOTOS.mkdir(exist_ok=True)
    photo = f"{entry['date']}-{slot}.svg"
    (PHOTOS / photo).write_text(selfie_svg(expr, activity, location, slot, now.date(),
                                           dt.date.fromisoformat(state["hatch_date"])), encoding="utf-8")
    entry.update(photo=photo, expression=expr, caption=str(selfie.get("caption") or ""))
    if note:
        entry["note"], entry["reply"] = note, str(day.get("reply") or "")
        NOTES.write_text(NOTES_TEMPLATE, encoding="utf-8")

    proj = day.get("project")
    if isinstance(proj, dict) and proj.get("name"):
        cur = state["project"] if state["project"] and state["project"]["name"] == proj["name"] else \
            {"name": str(proj["name"]), "goal": str(proj.get("goal", "")), "started": entry["date"], "updates": []}
        if proj.get("goal"):
            cur["goal"] = str(proj["goal"])
        if proj.get("update"):
            cur["updates"] = (cur["updates"] + [f"{entry['date']} {slot}: {proj['update']}"])[-20:]
            entry["project_update"] = f"{cur['name']} — {proj['update']}"
        if proj.get("status") in ("done", "dropped"):
            state["past_projects"].append({"name": cur["name"], "status": proj["status"], "ended": entry["date"]})
            state["project"] = None
        else:
            state["project"] = cur

    make = day.get("make")
    if isinstance(make, dict) and make.get("html"):
        MAKES.mkdir(exist_ok=True)
        fname = safe_filename(make.get("filename", "thing"))
        (MAKES / fname).write_text(str(make["html"]), encoding="utf-8")
        entry["make_file"], entry["make_title"] = fname, str(make.get("title", fname))

    for m, key in ((melody, "melody"), (piece, "weekly_piece")):
        if m:
            entry[key] = m
            before = level_for(state["tunes"])["level"]
            state["tunes"] += 1
            after = level_for(state["tunes"])["level"]
            if after > before:
                entry["level_up"] = after
    if melody and day.get("practice_note"):
        entry["practice_note"] = str(day["practice_note"])
        state["practice_log"] = (state["practice_log"] + [{"date": entry["date"], "note": entry["practice_note"]}])[-30:]
    if sunday and day.get("life_story"):
        state["life_story"] = str(day["life_story"])

    # learn from this wake-up
    try:
        enjoyment = max(1, min(10, int(day.get("enjoyment", 5))))
    except (TypeError, ValueError):
        enjoyment = 5
    reward = (enjoyment - 5.5) / 4.5
    topics = [t for t in (tidy_topic(x) for x in (day.get("topics") or [])[:4]) if t]
    keys = [f"place:{location}", f"activity:{activity}"] + [f"topic:{t}" for t in topics]
    if melody:
        keys += [f"music:{t}" for t in melody.get("style", [])]
    changes = brain_update(brain, keys, reward)
    entry.update(topics=topics, enjoyment=enjoyment)
    if rated_tune:
        entry["rating"] = rating
    entry["learned"] = [[k, round(v, 3)] for k, v in sorted(changes.items(), key=lambda x: -abs(x[1]))[:3] if abs(v) > 0.02]
    if sunday:
        brain["week_ago"] = {k: f["value"] for k, f in brain["features"].items()}

    diary.append(entry)
    save_json(DIARY, diary)
    save_json(STATE, state)
    build_website(diary, state)
    print(f"{entry['date']} {slot} at the {location} ({activity}, {entry['mood']}): {entry['diary'][:200]}")
    print(f"melody: {'yes' if melody else 'no'} | weekly piece: {'yes' if piece else 'no'} | "
          f"level {level_for(state['tunes'])['level']} ({state['tunes']} tunes) | "
          f"spent so far: ${state['spent_usd']:.4f}")


if __name__ == "__main__":
    main()
