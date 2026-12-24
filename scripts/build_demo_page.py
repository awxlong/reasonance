"""Build a self-contained demo page for one finished song.

    cd backend && uv run python ../scripts/build_demo_page.py <song_id> <out_dir> [--video demo.mp4] [--poster p.jpg]

Writes <out_dir>/index.html plus song.mp3, logo.svg (and demo.mp4 / poster.jpg if given). The page shows the
facts, plays the real ACE-Step song with an approximate line highlight, and lets visitors try the quiz.
The output is meant for a static host (e.g. a GitHub Pages site), not for this repository: audio is never
committed here.
"""
from __future__ import annotations

import argparse
import html
import json
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.config import load_settings  # noqa: E402
from app.db import DB  # noqa: E402

MODELS = {
    "text": ("Qwen4-35B-A3B", "Apache 2.0", "https://huggingface.co/Qwen"),
    "music": ("ACE-Step 1.5 turbo", "MIT", "https://github.com/ACE-Step/ACE-Step-1.5"),
}


def build(song_id: str, out: Path, video: Path | None, poster: Path | None) -> None:
    settings = load_settings()
    song = DB(settings.db_path).get(song_id)
    if not (song.lyrics and song.quiz and song.audio_file):
        raise SystemExit("That song is not finished (needs lyrics, a quiz and audio).")
    out.mkdir(parents=True, exist_ok=True)
    shutil.copy(settings.audio_dir / song.audio_file, out / "song.mp3")
    shutil.copy(ROOT / "assets" / "brand" / "logo.svg", out / "logo.svg")
    if video:
        shutil.copy(video, out / "demo.mp4")
    if poster:
        shutil.copy(poster, out / "poster.jpg")

    data = {
        "concept": song.concept, "genre": song.genre.value, "level": song.level.value,
        "title": song.lyrics.title, "main_fact_id": song.main_fact_id,
        "facts": [f.model_dump() for f in song.facts],
        "sections": [{"tag": s.tag, "lines": [{"display": l.display, "sung": l.sung, "fact_ids": l.fact_ids}
                                               for l in s.lines]} for s in song.lyrics.sections],
        "quiz": [{"kind": q.kind.value, "prompt": q.prompt, "options": q.options, "answer": q.answer_index,
                  "explanation": q.explanation, "fact_id": q.fact_id} for q in song.quiz],
    }
    page = TEMPLATE
    for key, value in {
        "__DATA__": json.dumps(data, ensure_ascii=False).replace("</", "<\\/"),
        "__TITLE__": html.escape(song.lyrics.title),
        "__CONCEPT__": html.escape(song.concept),
        "__GENRE__": html.escape(song.genre.value),
        "__LEVEL__": html.escape(song.level.value),
        "__VIDEO__": VIDEO_BLOCK if video else "",
        "__TEXT_MODEL__": '<a href="{2}">{0}</a> ({1})'.format(*MODELS["text"]),
        "__MUSIC_MODEL__": '<a href="{2}">{0}</a> ({1})'.format(*MODELS["music"]),
    }.items():
        page = page.replace(key, value)
    (out / "index.html").write_text(page)
    print(f"wrote {out / 'index.html'}")


VIDEO_BLOCK = """
  <section class="card" aria-labelledby="video-h">
    <h2 id="video-h">See it in action (1 minute)</h2>
    <video controls preload="metadata" poster="poster.jpg" playsinline>
      <source src="demo.mp4" type="video/mp4">
      Your browser cannot play this video. <a href="demo.mp4">Download it</a>.
    </video>
  </section>"""

TEMPLATE = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="color-scheme" content="light dark">
<title>Reasonance demo: __TITLE__</title>
<meta name="description" content="Reasonance turns a science topic into a song you can remember, then quizzes you. Listen to a sample about __CONCEPT__.">
<link rel="icon" type="image/svg+xml" href="logo.svg">
<style>
:root{--accent:#534ab7;--accent-strong:#40389a;--accent-soft:#ecebfa;--on-accent:#fff;--bg:#f7f7fb;--surface:#fff;--surface-2:#f0eff7;
--text:#1c1b29;--muted:#55536a;--border:#d6d4e6;--ok:#1d6b3a;--ok-soft:#e3f3e8;--bad:#a3261f;--bad-soft:#fbe7e5;--focus:#534ab7}
@media (prefers-color-scheme:dark){:root{--accent:#a9a2f2;--accent-strong:#c4bff7;--accent-soft:#2b2850;--on-accent:#16142b;--bg:#121120;
--surface:#1c1b2e;--surface-2:#26243c;--text:#ecebf7;--muted:#b3b1c9;--border:#3a3856;--ok:#7fd69c;--ok-soft:#16301f;--bad:#ff9b92;--bad-soft:#3a1b1a;--focus:#c4bff7}}
*{box-sizing:border-box}html{font-size:112.5%}
body{margin:0;background:var(--bg);color:var(--text);font-family:system-ui,-apple-system,"Segoe UI",Roboto,sans-serif;line-height:1.55}
main{max-width:980px;margin:0 auto;padding:1.5rem 1.25rem 4rem}
h1,h2,h3{line-height:1.25;margin:0 0 .5em}h2{font-size:1.3rem}a{color:var(--accent)}
:focus-visible{outline:3px solid var(--focus);outline-offset:3px;border-radius:6px}
.hero{display:flex;gap:1.25rem;align-items:center;margin:1rem 0 1.5rem}.hero img{width:96px;height:96px;flex:none}
.hero h1{font-size:2.2rem;margin:0}.tag{font-size:1.15rem;color:var(--accent);font-weight:650;margin:.2rem 0 0}
.card{background:var(--surface);border:1px solid var(--border);border-radius:14px;padding:1.25rem 1.4rem;margin-bottom:1.25rem}
.muted{color:var(--muted)}.small{font-size:.88rem}
video{width:100%;border-radius:10px;display:block;background:#000}
.grid{display:grid;gap:1.25rem;grid-template-columns:1fr 1fr}@media (max-width:760px){.grid{grid-template-columns:1fr}.hero h1{font-size:1.7rem}}
.steps{display:grid;gap:.8rem;grid-template-columns:repeat(4,1fr);counter-reset:s;padding:0;margin:0;list-style:none}
@media (max-width:760px){.steps{grid-template-columns:1fr 1fr}}
.steps li{background:var(--surface-2);border-radius:12px;padding:.8rem .9rem;counter-increment:s}
.steps li::before{content:counter(s);display:inline-grid;place-items:center;width:1.6rem;height:1.6rem;border-radius:50%;background:var(--accent);color:var(--on-accent);font-weight:800;margin-right:.4rem}
audio{width:100%;margin:.4rem 0 .6rem}
.section-tag{font-weight:700;color:var(--muted);font-size:.8rem;text-transform:uppercase;letter-spacing:.05em;margin:.9rem 0 .2rem}
.line{padding:.25rem .6rem;border-radius:8px;border-left:4px solid transparent;font-size:1.05rem}
.line.now{background:var(--accent-soft);border-left-color:var(--accent);font-weight:700}
.facts{list-style:none;padding:0;margin:0;display:grid;gap:.6rem}
.fact{display:grid;grid-template-columns:auto 1fr;gap:.7rem;align-items:start}
.fid{min-width:2.1rem;height:2.1rem;border-radius:8px;background:var(--surface-2);display:grid;place-items:center;font-weight:700;font-size:.82rem}
.fact.main .fid{background:var(--accent);color:var(--on-accent)}.key{font-weight:700;color:var(--accent)}
.badge{display:inline-block;font-size:.75rem;font-weight:700;padding:.05rem .5rem;border-radius:99px;background:var(--accent-soft)}
.note{background:var(--accent-soft);border-radius:10px;padding:.6rem .8rem;font-size:.9rem;margin-bottom:.9rem}
.q{margin-bottom:1.1rem}.q legend{font-weight:650;margin-bottom:.4rem;padding:0}fieldset{border:0;padding:0;margin:0}
.opt{display:flex;align-items:center;gap:.7rem;min-height:52px;padding:.5rem .9rem;margin:.4rem 0;border:2px solid var(--border);border-radius:12px;cursor:pointer;background:var(--surface)}
.opt:has(input:checked){border-color:var(--accent);background:var(--accent-soft)}.opt input{width:1.15rem;height:1.15rem;accent-color:var(--accent);margin:0}
.opt:has(input:focus-visible){outline:3px solid var(--focus);outline-offset:2px}
.fb{margin:.3rem 0 0;padding:.5rem .8rem;border-radius:10px;font-size:.95rem}.fb.right{background:var(--ok-soft);color:var(--ok)}.fb.wrong{background:var(--bad-soft);color:var(--bad)}
button{font:inherit;font-weight:600;cursor:pointer;min-height:48px;padding:.6rem 1.2rem;border-radius:12px;border:2px solid var(--accent);background:var(--accent);color:var(--on-accent)}
.scores{display:flex;gap:1rem;flex-wrap:wrap;margin-top:.8rem;font-weight:700}
.scores span{background:var(--surface-2);border-radius:10px;padding:.5rem .9rem}
footer{font-size:.85rem;color:var(--muted)}
</style>
</head>
<body>
<main>
  <header class="hero">
    <img src="logo.svg" alt="Reasonance logo: a brain with a music note">
    <div>
      <h1>Reasonance</h1>
      <p class="tag">Turn any science topic into a song you can remember, then test yourself.</p>
    </div>
  </header>

  <section class="card" aria-labelledby="how-h">
    <h2 id="how-h">How it works</h2>
    <ol class="steps">
      <li>A local AI writes short, checkable <strong>facts</strong> about your topic.</li>
      <li>It turns only those facts into original <strong>lyrics</strong>, which you review.</li>
      <li>A local music model <strong>sings</strong> them in the style you picked.</li>
      <li>A <strong>quiz</strong> checks both memory of the song and real understanding.</li>
    </ol>
    <p class="small muted" style="margin:.9rem 0 0">Everything runs on the learner's own computer: no accounts, no cloud, free.</p>
  </section>
__VIDEO__
  <section aria-labelledby="sample-h">
    <h2 id="sample-h" style="margin-top:1.5rem">Sample: &ldquo;__CONCEPT__&rdquo; (__GENRE__, __LEVEL__)</h2>
    <p class="muted">This is exactly what Reasonance produced for this topic, unedited. Press play and read along.</p>
    <div class="grid">
      <div class="card">
        <h3>__TITLE__</h3>
        <audio id="audio" controls preload="metadata" src="song.mp3"></audio>
        <p class="small muted" style="margin:0">The highlighted line is an <strong>approximate</strong> guess at what is being sung.
          AI singers can blur or skip words, so the lyrics are always shown.</p>
        <div id="lyrics" aria-live="off"></div>
      </div>
      <div class="card">
        <h3>The facts behind the song</h3>
        <p class="note"><strong>Written by AI.</strong> In the app, learners check and can edit these before the song is made. Always compare with your course material.</p>
        <ul class="facts" id="facts"></ul>
      </div>
    </div>
  </section>

  <section class="card" aria-labelledby="quiz-h">
    <h2 id="quiz-h">Try the quiz</h2>
    <p class="muted">Three questions test memory of the song; three apply the facts to new situations. They are scored separately.</p>
    <form id="quiz"></form>
    <div id="score" aria-live="polite"></div>
  </section>

  <footer class="card">
    <h2 style="font-size:1.05rem">Credits and disclosure</h2>
    <p>The facts, lyrics and quiz were generated by __TEXT_MODEL__ and the song, including the voice, by __MUSIC_MODEL__,
      both running locally. The lyrics are original and the music style prompt names no artist or song.
      No real person's voice was cloned. This is a non-commercial research demo.</p>
    <p style="margin:0">Reasonance &middot; created by Xuelong An Wang &middot; grew out of Studio&amp;Play (2021).</p>
  </footer>
</main>
<script>
const D = __DATA__;
const $ = (s) => document.querySelector(s);
const esc = (s) => s.replace(/[&<>"]/g, (c) => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c]));

// Facts, with the key term emphasised and the main fact marked.
$("#facts").innerHTML = D.facts.map((f) => {
  const i = f.statement.toLowerCase().indexOf(f.key_term.toLowerCase());
  const st = i < 0 ? esc(f.statement) : esc(f.statement.slice(0, i)) + '<span class="key">' +
    esc(f.statement.slice(i, i + f.key_term.length)) + "</span>" + esc(f.statement.slice(i + f.key_term.length));
  const main = f.id === D.main_fact_id;
  return `<li class="fact ${main ? "main" : ""}"><span class="fid" aria-hidden="true">${f.id}</span><span>${st}` +
    (main ? ' <span class="badge">Main fact &middot; in the chorus</span>' : "") + "</span></li>";
}).join("");

// Lyrics and APPROXIMATE timing: lines spread over the song by syllable count (same rule as the app).
function syl(w){w=w.toLowerCase().replace(/[^a-z]/g,"");if(!w)return 0;if(w.length<=3)return 1;
  w=w.replace(/(?:[^laeiouy]es|[^laeiouy]ed|[^laeiouy]e)$/,"").replace(/^y/,"");return Math.max(1,(w.match(/[aeiouy]+/g)||[]).length);}
const lineSyl = (l) => (l.match(/[A-Za-z']+/g) || []).reduce((n, w) => n + syl(w), 0);
let html = "", items = [];
D.sections.forEach((s, si) => {
  html += `<div class="section-tag">${esc(s.tag)}</div>`;
  s.lines.forEach((l, li) => {
    items.push({ w: Math.max(1, lineSyl(l.sung)), gap: li === 0 && si > 0 ? 4 : 0 });
    html += `<div class="line" id="l${items.length - 1}">${esc(l.display)}</div>`;
  });
});
$("#lyrics").innerHTML = html;
const audio = $("#audio");
let times = [];
audio.addEventListener("loadedmetadata", () => {
  const d = audio.duration, total = items.reduce((n, it) => n + it.w + it.gap, 0), per = d * 0.88 / total;
  let t = d * 0.06;
  times = items.map((it) => { t += it.gap * per; const r = [t, t + it.w * per]; t = r[1]; return r; });
});
let cur = -1;
audio.addEventListener("timeupdate", () => {
  const now = audio.currentTime, i = times.findIndex(([a, b]) => now >= a && now < b);
  if (i === cur) return;
  if (cur >= 0) $("#l" + cur).classList.remove("now");
  if (i >= 0) $("#l" + i).classList.add("now");
  cur = i;
});

// Quiz: answer everything, then check. Right and wrong are shown with words and marks, not colour alone.
const form = $("#quiz");
form.innerHTML = D.quiz.map((q, n) => `<fieldset class="q" id="q${n}"><legend>${n + 1}. ${esc(q.prompt)}
  <span class="badge">${q.kind === "blank" ? "Remember the song" : "Use what you learned"}</span></legend>` +
  q.options.map((o, i) => `<label class="opt"><input type="radio" name="q${n}" value="${i}">${esc(o)}</label>`).join("") +
  `<div class="fb-slot"></div></fieldset>`).join("") + '<button type="submit">Check my answers</button>';
form.addEventListener("submit", (e) => {
  e.preventDefault();
  const sc = { blank: [0, 0], understanding: [0, 0] };
  D.quiz.forEach((q, n) => {
    const chosen = form.querySelector(`input[name=q${n}]:checked`);
    const ok = chosen && Number(chosen.value) === q.answer;
    sc[q.kind][1]++; if (ok) sc[q.kind][0]++;
    $(`#q${n} .fb-slot`).innerHTML = `<p class="fb ${ok ? "right" : "wrong"}">${ok ? "&#10003; Correct." : "&#10007; Not quite. Answer: <strong>" + esc(q.options[q.answer]) + "</strong>."} ${esc(q.explanation)}</p>`;
  });
  $("#score").innerHTML = `<div class="scores"><span>Remembering the song: ${sc.blank[0]} / ${sc.blank[1]}</span>` +
    `<span>Understanding: ${sc.understanding[0]} / ${sc.understanding[1]}</span></div>`;
});
</script>
</body>
</html>
"""

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("song_id")
    ap.add_argument("out_dir", type=Path)
    ap.add_argument("--video", type=Path)
    ap.add_argument("--poster", type=Path)
    a = ap.parse_args()
    build(a.song_id, a.out_dir, a.video, a.poster)
