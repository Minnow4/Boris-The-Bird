"""
Boris the bird - wakes up, reads its diary, decides what to do, writes a tiny melody,
and updates its website.
You don't need to edit this file. Change character.md to change the bird.
"""
import datetime
import html
import json
import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).parent
CHARACTER = ROOT / "character.md"
DIARY = ROOT / "diary.json"
MAKES = ROOT / "makes"
MODEL = "claude-haiku-5-5"   # cheap and quick; swap for "claude-sonnet-5-5" for a cleverer bird
DIARY_DAYS_TO_REMEMBER = 14

INSTRUCTIONS = """It is a new day. Read your diary above, then decide what you want to do today.
You may make ONE small thing, or decide to just rest, wander or think.

If you make something, it must be a single self-contained HTML page (any CSS and JavaScript
inside the file, no outside links, images or scripts). Keep it small and charming.
You can also update something you made before by reusing its filename.

Every day you also write ONE short melody (exactly 2 or 4 bars) that fits your mood. A human
friend will play it on the piano with one hand, so keep it simple and singable:
- time signature "4/4" or "3/4" only; every bar's beats must add up exactly (4 or 3)
- each note is [name, beats]. name is a letter A-G, optional # or b, then an octave number
  (C4 is middle C), or "rest". Keep notes between C4 and C6.
- beats can be 0.5, 1, 1.5, 2, 3 or 4

Reply with ONLY a JSON object, nothing else, in exactly this shape:
{
  "mood": "one or two words",
  "diary": "today's diary entry in your own voice: 3-5 short paragraphs separated by blank lines (use \\n\\n). Cover what you did and why, a detail or two you noticed, how you're feeling, and what you might do tomorrow",
  "melody": {"title": "a name for the tune", "key": "e.g. C major", "time": "4/4", "tempo": 90,
             "bars": [[["E4", 1], ["D4", 1], ["C4", 2]], [["G4", 3], ["rest", 1]]]},
  "make": null
}
"make" can instead be {"filename": "short-name.html", "title": "What it's called", "html": "<!DOCTYPE html>..."}"""

NOTE_RE = re.compile(r"^([A-G])([#b]?)([0-8])$")
SEMITONE = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}


def load_diary():
    if DIARY.exists():
        return json.loads(DIARY.read_text(encoding="utf-8"))
    return []


def build_prompt(diary):
    recent = diary[-DIARY_DAYS_TO_REMEMBER:]
    made = sorted(p.name for p in MAKES.glob("*.html")) if MAKES.exists() else []
    lines = [CHARACTER.read_text(encoding="utf-8"), "", "# Your diary (most recent last)"]
    if not recent:
        lines.append("(empty - today is your very first day!)")
    for e in recent:
        tune = f" [melody: {e['melody']['title']}, {e['melody']['key']}]" if e.get("melody") else ""
        lines.append(f"- {e['date']} (mood: {e['mood']}){tune}: {e['diary']}")
    lines += ["", "# Things you have made so far", ", ".join(made) or "(nothing yet)", "", INSTRUCTIONS]
    return "\n".join(lines)


def ask_the_bird(prompt):
    import anthropic
    # strip any stray spaces or line breaks that sneak in when the key is pasted
    key = re.sub(r"\s", "", os.environ.get("ANTHROPIC_API_KEY", ""))
    if not key:
        sys.exit("No ANTHROPIC_API_KEY secret found - add it in the repo's Settings > Secrets > Actions.")
    client = anthropic.Anthropic(api_key=key)
    msg = client.messages.create(model=MODEL, max_tokens=8000,
                                 messages=[{"role": "user", "content": prompt}])
    return "".join(b.text for b in msg.content if b.type == "text")


def fake_bird(prompt):
    return json.dumps({
        "mood": "testy", "diary": "This is a pretend day.\n\nSecond paragraph to check spacing works.",
        "melody": {"title": "Test Tune", "key": "C major", "time": "4/4", "tempo": 96,
                   "bars": [[["E4", 1], ["D4", 1], ["C4", 2]], [["G4", 1.5], ["F#4", 0.5], ["G4", 1], ["rest", 1]]]},
        "make": {"filename": "hello.html", "title": "Hello", "html": "<!DOCTYPE html><h1>Hello from Boris</h1>"}})


def parse(reply):
    reply = re.sub(r"^```(json)?|```$", "", reply.strip(), flags=re.M).strip()
    start, end = reply.find("{"), reply.rfind("}")
    return json.loads(reply[start:end + 1])


def clean_melody(m):
    """Check the melody is playable; return a tidy copy, or None if it's broken."""
    try:
        time = str(m.get("time", "4/4"))
        beats_per_bar = {"4/4": 4, "3/4": 3}[time]
        bars = []
        for bar in m["bars"]:
            notes = []
            for name, beats in bar:
                name, beats = str(name).strip(), float(beats)
                if name.lower() != "rest" and not NOTE_RE.match(name):
                    return None
                if beats <= 0:
                    return None
                notes.append([name if name.lower() != "rest" else "rest", beats])
            if abs(sum(b for _, b in notes) - beats_per_bar) > 0.01:
                return None
            bars.append(notes)
        if len(bars) not in (2, 4):
            return None
        tempo = max(40, min(200, int(m.get("tempo", 90))))
        return {"title": str(m.get("title", "Untitled")), "key": str(m.get("key", "")),
                "time": time, "tempo": tempo, "bars": bars}
    except (KeyError, TypeError, ValueError):
        return None


def note_label(name, beats):
    nice = {0.5: "½", 1: "1", 1.5: "1½", 2: "2", 3: "3", 4: "4"}.get(beats, f"{beats:g}")
    shown = "rest" if name == "rest" else name.replace("#", "♯").replace("b", "♭") if len(name) > 2 else name
    return f"<span class='n'>{html.escape(shown)}<sub>{nice}</sub></span>"


def melody_html(m):
    bars = " <span class='bar'>|</span> ".join(" ".join(note_label(n, b) for n, b in bar) for bar in m["bars"])
    data = html.escape(json.dumps({"tempo": m["tempo"], "bars": m["bars"]}))
    return (f"<div class='tune'><p>🎹 <b>{html.escape(m['title'])}</b> "
            f"<small>· {html.escape(m['key'])} · {m['time']} · {m['tempo']} bpm</small> "
            f"<button onclick='play(this)' data-tune='{data}'>▶ Play</button></p>"
            f"<p class='notes'><span class='bar'>|</span> {bars} <span class='bar'>||</span></p></div>")


PLAYER_JS = """
<script>
const SEMI={C:0,D:2,E:4,F:5,G:7,A:9,B:11};
function freq(n){const m=n.match(/^([A-G])([#b]?)(\\d)$/);let s=SEMI[m[1]]+(m[2]=='#'?1:m[2]=='b'?-1:0);
 const midi=12*(+m[3]+1)+s;return 440*Math.pow(2,(midi-69)/12);}
let ctx;
function play(btn){
 ctx=ctx||new (window.AudioContext||window.webkitAudioContext)();
 const t=JSON.parse(btn.dataset.tune),beat=60/t.tempo;let at=ctx.currentTime+0.1;
 for(const bar of t.bars)for(const [n,b] of bar){const d=b*beat;
  if(n!='rest'){const o=ctx.createOscillator(),g=ctx.createGain();o.type='triangle';o.frequency.value=freq(n);
   g.gain.setValueAtTime(0.0001,at);g.gain.exponentialRampToValueAtTime(0.3,at+0.02);
   g.gain.exponentialRampToValueAtTime(0.0001,at+d*0.95);o.connect(g).connect(ctx.destination);o.start(at);o.stop(at+d);}
  at+=d;}
}
</script>"""


def safe_filename(name):
    name = re.sub(r"[^a-z0-9-]", "-", name.lower().removesuffix(".html")).strip("-")[:40]
    return (name or "thing") + ".html"


def build_website(diary):
    makes = {e["make_file"]: e.get("make_title", e["make_file"]) for e in diary if e.get("make_file")}
    entries = "\n".join(
        f"<article><h3>{html.escape(e['date'])} <small>· {html.escape(e['mood'])}</small></h3>"
        + "".join(f"<p>{html.escape(p.strip())}</p>" for p in e["diary"].split("\n\n") if p.strip())
        + (melody_html(e["melody"]) if e.get("melody") else "")
        + (f"<p>🛠 Made: <a href='makes/{e['make_file']}'>{html.escape(e.get('make_title', ''))}</a></p>"
           if e.get("make_file") else "")
        + "</article>"
        for e in reversed(diary))
    things = "\n".join(f"<li><a href='makes/{f}'>{html.escape(t)}</a></li>" for f, t in makes.items())
    page = f"""<!DOCTYPE html><html><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>Boris's corner</title>
<style>
body{{font-family:Georgia,serif;background:#fdf6ec;color:#3b2f2f;max-width:680px;margin:2rem auto;padding:0 1rem;line-height:1.6}}
h1{{font-size:2.2rem;margin-bottom:0}} small{{color:#9a7b5f;font-weight:normal}}
article{{background:#fff;border-radius:14px;padding:.8rem 1.2rem;margin:1rem 0;box-shadow:0 2px 8px #0001}}
a{{color:#c0603a}}
.tune{{background:#f6efe4;border-radius:10px;padding:.2rem .9rem;margin:.6rem 0}}
.notes{{font-family:ui-monospace,Menlo,monospace;font-size:1.05rem;line-height:2}}
.n{{display:inline-block;margin:0 .25rem}} .n sub{{color:#9a7b5f;font-size:.7em;margin-left:1px}}
.bar{{color:#c0603a;margin:0 .2rem}}
button{{font:inherit;font-size:.85rem;border:0;border-radius:20px;padding:.15rem .8rem;background:#c0603a;color:#fff;cursor:pointer}}
</style></head><body>
<h1>🐦 Boris's corner</h1><p><small>An AI bird that wakes up once a day and does whatever it likes.</small></p>
<p><small>🎹 Reading Boris's tunes: each note shows its name, and the small number after it is how many beats to hold it
(1 = crotchet, 2 = minim, ½ = quaver). C4 is middle C. | marks the end of a bar.</small></p>
<h2>Things I've made</h2><ul>{things or "<li>Nothing yet!</li>"}</ul>
<h2>Diary</h2>{entries or "<p>No entries yet.</p>"}
{PLAYER_JS}
</body></html>"""
    (ROOT / "index.html").write_text(page, encoding="utf-8")


def main():
    test_mode = "--test" in sys.argv
    diary = load_diary()
    reply = (fake_bird if test_mode else ask_the_bird)(build_prompt(diary))
    day = parse(reply)
    entry = {"date": datetime.date.today().isoformat(),
             "mood": str(day.get("mood", "?")), "diary": str(day.get("diary", ""))}
    melody = clean_melody(day.get("melody") or {})
    if melody:
        entry["melody"] = melody
    make = day.get("make")
    if make and make.get("html"):
        MAKES.mkdir(exist_ok=True)
        fname = safe_filename(make.get("filename", "thing"))
        (MAKES / fname).write_text(make["html"], encoding="utf-8")
        entry["make_file"], entry["make_title"] = fname, str(make.get("title", fname))
    diary.append(entry)
    DIARY.write_text(json.dumps(diary, indent=2, ensure_ascii=False), encoding="utf-8")
    build_website(diary)
    print(f"{entry['date']} ({entry['mood']}): {entry['diary']}")
    print("melody:", json.dumps(melody) if melody else "none (missing or didn't add up)")


if __name__ == "__main__":
    main()
