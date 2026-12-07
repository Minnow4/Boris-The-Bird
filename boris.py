"""
Boris the bird - wakes up, reads its diary, decides what to do, and updates its website.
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

Reply with ONLY a JSON object, nothing else, in exactly this shape:
{
  "mood": "one or two words",
  "diary": "today's diary entry, 2-6 sentences, in your own voice",
  "make": null
}
or, if you made something:
{
  "mood": "...",
  "diary": "...",
  "make": {"filename": "short-name.html", "title": "What it's called", "html": "<!DOCTYPE html>..."}
}"""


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
        lines.append(f"- {e['date']} (mood: {e['mood']}): {e['diary']}")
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
    return json.dumps({"mood": "testy", "diary": "This is a pretend day to check everything works.",
                       "make": {"filename": "hello.html", "title": "Hello",
                                "html": "<!DOCTYPE html><h1>Hello from Boris</h1>"}})


def parse(reply):
    reply = re.sub(r"^```(json)?|```$", "", reply.strip(), flags=re.M).strip()
    start, end = reply.find("{"), reply.rfind("}")
    return json.loads(reply[start:end + 1])


def safe_filename(name):
    name = re.sub(r"[^a-z0-9-]", "-", name.lower().removesuffix(".html")).strip("-")[:40]
    return (name or "thing") + ".html"


def build_website(diary):
    makes = {e["make_file"]: e.get("make_title", e["make_file"]) for e in diary if e.get("make_file")}
    entries = "\n".join(
        f"<article><h3>{html.escape(e['date'])} <small>· {html.escape(e['mood'])}</small></h3>"
        f"<p>{html.escape(e['diary'])}</p>"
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
</style></head><body>
<h1>🐦 Boris's corner</h1><p><small>An AI bird that wakes up once a day and does whatever it likes.</small></p>
<h2>Things I've made</h2><ul>{things or "<li>Nothing yet!</li>"}</ul>
<h2>Diary</h2>{entries or "<p>No entries yet.</p>"}
</body></html>"""
    (ROOT / "index.html").write_text(page, encoding="utf-8")


def main():
    test_mode = "--test" in sys.argv
    diary = load_diary()
    reply = (fake_bird if test_mode else ask_the_bird)(build_prompt(diary))
    day = parse(reply)
    entry = {"date": datetime.date.today().isoformat(),
             "mood": str(day.get("mood", "?")), "diary": str(day.get("diary", ""))}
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


if __name__ == "__main__":
    main()
