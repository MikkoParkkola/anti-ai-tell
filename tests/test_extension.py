#!/usr/bin/env python3
"""Self-checks for the cross-media extension. Stdlib assert-based, no framework.

    python3 tests/test_extension.py   # exit 0 = all pass

Covers: fingerprint (derive/gaps/validate/seed), visual_lint (flag/allow/use-mention),
variance_floor (collapse/refuse/no-per-item), lint upgrades (concreteness/score/voice),
and the phase0 scorer math.
"""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SKILL = ROOT / "skills" / "anti-ai-tell"
EXP = ROOT / "experiments"
sys.path.insert(0, str(SKILL))
sys.path.insert(0, str(EXP))

import fingerprint as fp  # noqa: E402
import visual_lint as vl  # noqa: E402
import variance_floor as vf  # noqa: E402

PASS = 0


def ok(cond, label):
    global PASS
    assert cond, f"FAIL: {label}"
    PASS += 1
    print(f"  ok: {label}")


def _tmp(content: str, suffix: str) -> Path:
    f = tempfile.NamedTemporaryFile("w", suffix=suffix, delete=False, encoding="utf-8")
    f.write(content)
    f.close()
    return Path(f.name)


# ── fingerprint ───────────────────────────────────────────────────────────────
print("fingerprint:")
seed = fp.seed()
ok(fp.validate(seed) == [], "seed validates clean")
ok(fp.gaps(seed) == [], "seed has no gaps")
css = _tmp(":root{--font-body:'Fraunces';--accent:#B5472A;}\n.x{border-radius:4px}", ".css")
d = fp.derive(css)
ok(fp._get(d, "fonts.body") == "Fraunces", "derive reads non-default font")
ok(fp._get(d, "palette.accent_hex") == "#B5472A", "derive reads accent hex")
ok(len(fp.gaps(d)) > 0, "partial derive leaves gaps to ask")
ok(fp.validate({"distinctiveness_dial": "nonsense"}), "invalid dial rejected")

# ── visual_lint ─────────────────────────────────────────────────────────────
print("visual_lint:")
slop = _tmp(".b{background:indigo-500;color:#6366f1;font-family:'Inter'}"
            "\n.h{background-clip:text}", ".css")
found = vl.lint_file(slop, fp.seed())
ids = {x["id"] for x in found}
ok("V-CSS-1" in ids and "V-CSS-2" in ids, "indigo flagged even with non-indigo fingerprint")
ok("V-CSS-4" in ids, "Inter flagged")
found_allow = vl.lint_file(slop, {"lint_allow": ["V-CSS-4"]})
ok("V-CSS-4" not in {x["id"] for x in found_allow}, "lint_allow opts out of Inter")
ok("V-CSS-1" in {x["id"] for x in found_allow}, "indigo still flags despite allow-list")
about = _tmp("Avoid the `indigo-500` default and `Inter`.", ".md")
ok(vl.lint_file(about, fp.seed()) == [], "use-mention: doc about tells passes")


fixtures = Path(__file__).resolve().parent / "fixtures"
ok(vl.lint_file(fixtures / "clean.css", fp.seed()) == [], "the clean sample page passes")
ok(vl.lint_file(fixtures / "slop.css", fp.seed()), "the sloppy sample page fails")


def visual_ids(text, ext=".tsx", fingerprint=None):
    return {x["id"] for x in vl.lint_file(_tmp(text, ext), fingerprint or fp.seed())}


ok("V-CSS-12" in visual_ids('<p className="font-mono text-xs uppercase tracking-widest">01 // OVERVIEW</p>'),
   "monospace eyebrow label flagged")
ok("V-CSS-1" in visual_ids('<p className={`bg-indigo-500 ${x}`}>A</p>'),
   "indigo in a template literal flagged")
ok("V-CSS-12" in visual_ids('<p className={`font-mono uppercase tracking-wide ${x}`}>A</p>'),
   "eyebrow label in a template literal flagged")
ok("V-CSS-13" in visual_ids('<i className={`rounded-full bg-green-500 animate-pulse ${x}`} />'),
   "pulsing dot in a template literal flagged")
ok("V-CSS-14" in visual_ids('import "@fontsource/playfair-display";'),
   "editorial font package flagged")
ok("V-CSS-14" not in visual_ids('<CormorantCard />'),
   "a component that shares a font's first word is not a font")
ok("V-CSS-12" not in visual_ids('<code className="font-mono text-sm">npm install</code>'),
   "plain monospace code is no eyebrow label")
ok("V-CSS-12" not in visual_ids('<code class="font-mono">x</code><b class="uppercase tracking-wide">y</b>', ".html"),
   "neighbours on one line are no eyebrow label")
ok("V-CSS-13" in visual_ids('<span className="h-2 w-2 rounded-full bg-emerald-500 animate-ping"></span>'),
   "pulsing green dot flagged")
ok("V-CSS-13" not in visual_ids('<div className="h-4 w-full rounded bg-zinc-200 animate-pulse"></div>'),
   "loading skeleton is no pulsing dot")
ok("V-CSS-13" not in visual_ids('<i class="rounded-full bg-green-500"></i><i class="animate-pulse"></i>', ".html"),
   "a still green dot beside a skeleton is no pulsing dot")
for label, css, ext in (
    ("Fraunces", ".h{font-family:'Fraunces',serif}", ".css"),
    ("Playfair through next/font", "import { Playfair_Display } from 'next/font/google'", ".tsx"),
    ("cream paper", ".h{background:#fbf9f5}", ".css"),
):
    ok("V-CSS-14" in visual_ids(css, ext), f"editorial default flagged: {label}")
    ok("V-CSS-14" not in visual_ids(css, ext, {"lint_allow": ["V-CSS-14"]}), f"a fingerprint can choose it: {label}")

# Rule, a line it must flag, a near miss it must leave alone.
for rule, tell, near_miss in (
    ('V-CSS-15', '<i className="rounded border-l-[3px] border-red-500">',
     '<i className="rounded border-l-[0px]">'),
    ('V-CSS-15', '.c{color:red;border-left:4px solid #2563eb}',
     '.c{--border-left:4px solid #2563eb}'),
    ('V-CSS-16', '.b{color:red;box-shadow:0 0 20px #0000ff}',
     '.b{--box-shadow:0 0 20px #0000ff}'),
    ('V-CSS-17', 'a{background:radial-gradient(red,blue),linear-gradient(#8881 1px,transparent 1px)}',
     'a{background:linear-gradient(red,blue),radial-gradient(#8881 1px,transparent 1px)}'),
    ('V-CSS-18', '<marquee>hi</marquee>',
     '<marquee-widget>hi</marquee-widget>'),
    ('V-CSS-18', '.t{animation:20s marquee}',
     '.t{animation:marquee-fade 300ms}'),
    ('V-CSS-19', "<img src=''/>",
     'const src = ""'),
    ('V-CSS-19', '<img alt="" src=""/>',
     'image.src="";'),
    ('V-CSS-20', '<i className="flex size-12 items-center justify-center rounded-lg bg-primary/10">',
     '<i className="flex size-12 items-center justify-center rounded-lg bg-transparent">'),
    ('V-CSS-23', 'h1{color:red;letter-spacing:-.08em}',
     'h1{--letter-spacing:-.08em}'),
    ('V-CSS-15', '.card{border-left:4px solid #0000ff}',
     '.card{border-left:4px solid rgb(128,128,128)}'),
    ('V-CSS-15', '<p className="rounded-lg border-l-4 border-blue-500">',
     '<blockquote className="rounded-lg border-l-4 border-blue-500">'),
    ('V-CSS-16', '.b{box-shadow:0 0 20px #112211}',
     '.b{box-shadow:0 0 20px #111}'),
    ('V-CSS-15', '.card{border-right:4px  solid  #2563eb}',
     '.card{border-left:4px  solid  transparent}'),
    ('V-CSS-15', '<i className="rounded border-r-4 border-red-500">',
     '<i className="rounded border-l-[#fff]">'),
    ('V-CSS-15', '<i className="rounded border-l-2 border-l-sky-400">',
     '<i className="rounded border-l-2 border-gray-200">'),
    ('V-CSS-16', '.b{box-shadow:0 0 20px #0000ff}',
     '.b{box-shadow:0 0 20px #00000033}'),
    ('V-CSS-16', '<b className="drop-shadow-[0_0_10px_#22d3ee]">',
     '<b className="shadow-[0_0_30px_rgba(15,23,42,.2)]">'),
    ('V-CSS-17', 'a{background:linear-gradient(90deg,#8881 1px,transparent 0)}',
     'a{background:linear-gradient(red,blue)} b{mask:x 1px,transparent 0}'),
    ('V-CSS-18', '.t{animation-name:marquee}',
     '.t{animation:fade 1s} .marquee{gap:0}'),
    ('V-CSS-19', '<img src={""}>',
     '<img data-src="" src="/a.png">'),
    ('V-CSS-20', '<i className="grid size-12 items-center justify-center rounded-lg bg-sky-50">',
     '<i className="flex max-w-16 h-12 items-center justify-center rounded-lg bg-sky-50">'),
    ('V-CSS-21', 'a{transition:all 1s cubic-bezier(.6,-.28,.74,.05)}',
     'a{transition:all 1s cubic-bezier(.4,0,.2,1)}'),
    ('V-CSS-23', 'h1{letter-spacing:-1em}',
     'h1{letter-spacing:.1em}'),
    ('V-CSS-24', 'import "@fontsource/space-grotesk"',
     'import { spaceGroteskish } from "./x"'),
    ('V-CSS-15', '.card{border-left: 4px solid #2563eb}',
     'blockquote{border-left: 4px solid #2563eb}'),
    ('V-CSS-15', '.card{border-inline-start:3px solid var(--accent)}',
     '.card{border-left:3px solid transparent}'),
    ('V-CSS-15', '.card{border-left:4px solid #dc3545}',
     '.card{border-left:4px solid #ccc}'),
    ('V-CSS-16', '.b{box-shadow: 0 0 20px rgba(99, 102, 241, 0.4)}',
     '.b{box-shadow: 0 0 40px rgba(15, 23, 42, 0.18)}'),
    ('V-CSS-16', '.b{text-shadow:0 0 12px #22d3ee}',
     '.b{box-shadow:0 0 20px 0 rgba(0,0,0,.2)}'),
    ('V-CSS-15', '<div className="rounded-lg border-l-4 border-blue-500 p-4">',
     '<blockquote className="border-l-4 pl-4">'),
    ('V-CSS-15', '<div className="border-l-[3px] rounded-xl">',
     '<div className="border-l-4 rounded-none">'),
    ('V-CSS-16', '<b className="shadow-[0_0_30px_rgba(99,102,241,.4)]">',
     '<b className="shadow-[0_1px_2px_rgba(0,0,0,.1)]">'),
    ('V-CSS-16', '<b className="shadow-lg shadow-violet-500/25">',
     '<b className="shadow-[0_0_0_3px] shadow-green-500/20">'),
    ('V-CSS-17', 'a{background:linear-gradient(to right,#8881 1px,transparent 1px)}',
     'a{background:linear-gradient(to right,#888,transparent)}'),
    ('V-CSS-17', '<i className="bg-[linear-gradient(to_right,#8881_1px,transparent_1px)]">',
     '<i className="bg-gradient-to-r from-gray-50">'),
    ('V-CSS-18', '<div className="animate-marquee">',
     '<Marquee.Off />'),
    ('V-CSS-18', '.t{animation: marquee 20s linear infinite}',
     '.t{animation: fade 1s}'),
    ('V-CSS-19', '<img src="" alt="team">',
     '<img src={photo} alt="team">'),
    ('V-CSS-19', '<img src="/api/placeholder/400/300">',
     '<input placeholder="Name">'),
    ('V-CSS-20', '<div className="flex h-12 w-12 items-center justify-center rounded-xl bg-blue-100">',
     '<button className="flex h-12 w-full items-center justify-center rounded-xl bg-blue-600">'),
    ('V-CSS-21', '<i className="animate-bounce">',
     '<i className="animate-spin">'),
    ('V-CSS-21', 'a{transition:all .3s cubic-bezier(.68,-.55,.27,1.55)}',
     'a{transition:all .3s cubic-bezier(.16,1,.3,1)}'),
    ('V-CSS-22', 'a{background:repeating-linear-gradient(45deg,#000 0 2px,#fff 2px 4px)}',
     'a{background:linear-gradient(#000,#fff)}'),
    ('V-CSS-23', '<h1 className="tracking-[-0.06em]">',
     '<h1 className="tracking-[-0.02em]">'),
    ('V-CSS-23', 'h1{letter-spacing:-.08em}',
     'h1{letter-spacing:-0.05em}'),
    ('V-CSS-24', "import { Space_Grotesk } from 'next/font/google'",
     "import { Source_Serif_4 } from 'next/font/google'"),
    ('V-CSS-24', "a{font-family:'Plus Jakarta Sans'}",
     "a{font-family:'Work Sans'}"),
):
    ext = ".css" if "{" in tell.split(":")[0] and "<" not in tell and "import" not in tell else ".tsx"
    ok(rule in visual_ids(tell, ext), f"{rule} flags {tell}")
    ok(rule not in visual_ids(near_miss, ext), f"{rule} passes {near_miss}")

# ── variance_floor ─────────────────────────────────────────────────────────
print("variance_floor:")
collapsed = ["Unlock seamless AI productivity now."] * 6
varied = ["The harbor froze in 1987.", "Compile times hit 4 seconds.",
          "She moved to Lisbon.", "Churn rose two points.",
          "Burnt sienna, sharp corners.", "Three servers, zero pages."]
ok(vf.diversity(collapsed) < vf.diversity(varied), "collapsed batch scores lower diversity")
with tempfile.TemporaryDirectory() as td:
    p = Path(td)
    (p / "a.txt").write_text("only one")
    res = vf.score_batch(p, None, 5)
    ok(res["ok"] is False, "batch below min_n is refused")
    for i in range(6):
        (p / f"b{i}.txt").write_text(f"distinct sentence number {i} about {i*7} things")
    res2 = vf.score_batch(p, None, 5)
    ok("verdict" not in res2 or "items" not in res2, "no per-item verdict emitted")
    ok(all(k not in res2 for k in ("items", "per_item", "verdicts")), "never labels an artifact")

# ── lint.py upgrades (via subprocess to exercise the real CLI) ───────────────
print("lint upgrades:")
abstract = ("We believe synergy enables transformation across the organization and "
            "our vision empowers stakeholders to realize potential through alignment "
            "collaboration and a shared sense of purpose driving meaningful outcomes "
            "for everyone involved in this journey forward together as one team always.")
r = subprocess.run([sys.executable, str(SKILL / "lint.py"), "-", "--json"],
                   input=abstract, capture_output=True, text=True)
data = json.loads(r.stdout)
ok(any("S14" in f for f in data["findings"]), "S14 flags a no-concrete-anchor paragraph")
ok("machine_likeness" in data and isinstance(data["machine_likeness"], int),
   "machine_likeness score emitted in --json")
fpf = _tmp(json.dumps(fp.seed()), ".json")
r2 = subprocess.run([sys.executable, str(SKILL / "lint.py"), "-", "--fingerprint", str(fpf)],
                    input="This is librarian mode hedge-stacking.", capture_output=True, text=True)
ok("S15" in r2.stdout, "S15 flags fingerprint voice.avoid terms")

# ── phase0 scorer math ──────────────────────────────────────────────────────
print("phase0 scorer:")
import phase0_anchor_distance as p0  # noqa: E402
sc = p0.score(["same centroid text"] * 5,
              ["wildly different one 4", "another distinct two 9", "third unlike three 1",
               "fourth apart four 7", "fifth away five 2"])
ok(sc["mean_dist_to_centroid_B_anchored"] > sc["mean_dist_to_centroid_A_unanchored"],
   "anchored set measured farther from unanchored centroid")
ok(sc["verdict"] in ("GO", "KILL/PIVOT"), "verdict emitted")

# ── regression: the 4 Codex pre-merge findings ──────────────────────────────
print("codex-fixes:")
# (3) validate honors NESTED schema constraints, not just top-level
bad_nested = fp.validate({"imagery": {"type": "garbage"}, "voice": {"avoid": "not-a-list"}})
ok(any("imagery.type" in e for e in bad_nested), "validate rejects bad imagery.type enum")
ok(any("voice.avoid" in e for e in bad_nested), "validate rejects non-list voice.avoid")
ok(fp.validate(fp.seed()) == [], "seed still validates clean under stricter check")
# (1) fresh repo (no fingerprint.json) = every slot is a gap, so active-ask fires
ok(len(fp.gaps({})) == len(fp.SLOTS), "empty fingerprint yields all gaps (fresh-repo asks)")
ok(fp.gaps(fp.load(None)) == [], "load(None) seed still has no gaps (session inject unaffected)")
# (4) phase0 refuses to score failed/empty generations instead of faking a verdict
ok(p0.score(["only one"], [])["ok"] is False, "phase0 score refuses <2 samples")
ok(p0.gen.__doc__ and "None" in p0.gen.__doc__, "phase0 gen documents None-on-failure")
sc_empty = p0.score(["a real one", "", "  "], ["b one", "b two"])
ok(sc_empty.get("ok") is False or sc_empty["n_a"] == 1, "phase0 score drops empty samples")

# (2) post_tool_lint hook actually passes fingerprint.json so opt-outs are honored
with tempfile.TemporaryDirectory() as td:
    tdp = Path(td)
    (tdp / "fingerprint.json").write_text(json.dumps({"lint_allow": ["V-CSS-4"]}))
    (tdp / "x.css").write_text(".a{font-family:'Inter'}")
    hook = ROOT / "hooks" / "post_tool_lint.py"
    pay = json.dumps({"tool_name": "Write", "tool_input": {"file_path": str(tdp / "x.css")}})
    r = subprocess.run([sys.executable, str(hook)], input=pay, capture_output=True, text=True, cwd=td)
    ok("V-CSS-4" not in r.stdout, "hook honors fingerprint.json lint_allow (Inter opt-out)")
    (tdp / "y.css").write_text(".a{background:indigo-500}")
    pay2 = json.dumps({"tool_name": "Write", "tool_input": {"file_path": str(tdp / "y.css")}})
    r2 = subprocess.run([sys.executable, str(hook)], input=pay2, capture_output=True, text=True, cwd=td)
    ok("V-CSS-1" in r2.stdout, "hook still warns on a non-allowed tell")

# (precision) directory walk skips vendored/library files (shadcn components/ui/)
with tempfile.TemporaryDirectory() as td:
    root = Path(td)
    (root / "components" / "ui").mkdir(parents=True)
    (root / "app.css").write_text(".h{background-clip:text}")  # authored tell
    (root / "components" / "ui" / "card.tsx").write_text(".c{background-clip:text}")  # library noise
    tgt, skipped = vl._collect([str(root)])
    names = {p.name for p in tgt}
    ok("app.css" in names and "card.tsx" not in names, "dir walk skips components/ui/ by default")
    ok(skipped == 1, "skipped vendored count reported (no silent drop)")
    tgt_all, _ = vl._collect([str(root)], include_all=True)
    ok("card.tsx" in {p.name for p in tgt_all}, "--all includes vendored files")
    tgt_one, _ = vl._collect([str(root / "components" / "ui" / "card.tsx")])
    ok(len(tgt_one) == 1, "explicitly-named vendored file still lints")

print("skill dispatch description:")
fm = (SKILL / "SKILL.md").read_text(encoding="utf-8").split("---", 2)
ok(len(fm) >= 3 and "sound human" in fm[1] and "Three-tier" in fm[1],
   "SKILL.md description keeps auto-activation triggers")
plugin_fm = (ROOT / "plugins" / "anti-ai-tell" / "skills" / "anti-ai-tell" / "SKILL.md").read_text(encoding="utf-8").split("---", 2)
ok(len(plugin_fm) >= 3 and "sound human" in plugin_fm[1] and "Three-tier" in plugin_fm[1],
   "plugin SKILL.md description matches")

print("s5 from-the-moment:")
s5 = subprocess.run(
    [sys.executable, str(SKILL / "lint.py"), "-", "--json"],
    input="From the moment you open the app, everything just works.\n",
    capture_output=True,
    text=True,
)
s5_data = json.loads(s5.stdout)
ok(any("S5" in f and "from the moment" in f.lower() for f in s5_data["findings"]),
   "S5 flags a from-the-moment-you opener")
s5_mid = subprocess.run(
    [sys.executable, str(SKILL / "lint.py"), "-", "--json"],
    input="The product changed from the moment you mentioned last quarter.\n",
    capture_output=True,
    text=True,
)
s5_mid_data = json.loads(s5_mid.stdout)
ok(not any("S5" in f for f in s5_mid_data["findings"]),
   "S5 does not flag the phrase mid-paragraph")

print("s16 hidden characters:")


def lint_stdin(text):
    r = subprocess.run([sys.executable, str(SKILL / "lint.py"), "-", "--json"],
                       input=text.encode("utf-8"), capture_output=True)
    return r.returncode, json.loads(r.stdout)


def s16(text):
    return [f for f in lint_stdin(text)[1]["findings"] if f.startswith("S16")]


for label, line, code in (
    ("zero-width space", "Ship\u200bit.", "U+200B"),
    ("word joiner", "Ship\u2060it.", "U+2060"),
    ("tag character", "Ship\U000E0041 it.", "U+E0041"),
    ("right-to-left override", "Ship\u202eit.", "U+202E"),
    ("non-breaking space", "Ship\u00a0it.", "U+00A0"),
    ("narrow non-breaking space", "Ship\u202fit.", "U+202F"),
    ("Cyrillic look-alike", "Open p\u0430ypal now.", "U+0430"),
    ("Greek look-alike", "Open g\u03bfogle now.", "U+03BF"),
    ("look-alike beside a combining accent", "Un cafe\u0301\u0430 here.", "U+0430"),
    ("joiner between Vietnamese letters", "R\u1ea5\u200d\u1ea5t.", "U+200D"),
    ("joiner between arrows", "Go \u2192\u200d\u2190 on.", "U+200D"),
    ("accented look-alike by its own code point", "Un caf\u0451 here.", "U+0451"),
    ("Cyrillic palochka", "Buy app\u04cfe now.", "U+04CF"),
    ("variation selector on nothing", "Ship \ufe0fit.", "U+FE0F"),
    ("second variation selector", "Ship \u2764\ufe0f\ufe01 it.", "U+FE01"),
    ("combining grapheme joiner", "Sh\u034fip it.", "U+034F"),
    ("tag characters after a black flag", "Go \U0001F3F4\U000E0068\U000E0069 now.", "U+E0068"),
):
    hits = s16("First line.\n" + line + "\n")
    ok(len(hits) == 1 and "L2" in hits[0] and code in hits[0], f"flags {label} with line and code point")
ok(s16("One\u2028two\nShip\u200bit.\n")[0].count("L2") == 1, "counts lines by newline only")
ok("L3" in s16("One.\r\nTwo.\rShip\u200bit.\r\n")[0], "counts Windows and old Mac line ends once")
clean, marked = lint_stdin("Ship it.\n"), lint_stdin("Ship\u200b it.\n")
ok((clean[0], clean[1]["clean"], marked[0], marked[1]["clean"]) == (0, True, 1, False), "a hidden character fails the text")
ok(clean[1]["machine_likeness"] == marked[1]["machine_likeness"], "a hidden character leaves the score alone")
for label, text in (
    ("plain text", "Ship it. Caf\u00e9, na\u00efve, 5 \u20ac.\n"),
    ("a leading byte order mark", "\ufeffShip it.\n"),
    ("joined and flag emoji", "\U0001F642\u200d\u2194\ufe0f \u2764\ufe0f\u200d\U0001F525 \U0001F468\u200d\U0001F469 \u2764\ufe0f \U0001F3F4\U000E0067\U000E0062\U000E0073\U000E0063\U000E0074\U000E007F\n"),
    ("a Greek word after a flag after a Latin word", "Go\U0001F3F4\U000E0067\U000E0062\U000E0065\U000E006E\U000E0067\U000E007F\u03bf\u03c7\u03b9.\n"),
    ("units with a Greek letter", "Take 5 \u03bcg, 3 k\u03a9 and \u0394T.\n"),
    ("Persian with a zero-width non-joiner", "\u0645\u06cc\u200c\u062e\u0648\u0627\u0647\u0645\n"),
    ("whole Russian and Greek words", "\u041f\u0440\u0438\u0432\u0435\u0442, \u03ba\u03cc\u03c3\u03bc\u03b5.\n"),
):
    ok(s16(text) == [], f"leaves {label} alone")

print("s17-s23 borrowed habits:")
# Rule, text it must flag, a near miss it must leave alone.
for rule, tell, near_miss in (
    ("S17", "It is free. No cookies. No user accounts.", "It uses no cookies. Sign in when you are ready."),
    ("S17", "Zero downtime. Just one command.", "Zero is a number. Just type it."),
    ("S17", "No setup. No accounts.", "No problem. Just use pip."),
    ("S18", "Trust is the currency of remote work.", "The euro is the currency of Finland's shops."),
    ("S18", "The tool is, at its core, a queue.", "At its core, it is a queue."),  # S5 owns the opener
    ("S18", "Speed is the language of success.", "This is the grammar of regular expressions."),
    ("S18", "Let that sink in.", "Let the dye sink in."),
    ("S19", "Revenue grew 18%, underscoring strong execution.", "Revenue grew 18% after the paper underscoring the risk."),
    ("S19", "Sales rose, reflecting growing demand.", "It prints a table, highlighting the role that lacks permission."),
    ("S20", "The previous version of this page was wrong.", "This flag was added to replace the environment variable."),
    ("S20", "An earlier draft of this table said twelve.", "The previous version of this library needs Python 3.8."),
    ("S21", "- **Search:** Search now checks invoice numbers.", "- **Search:** checks invoice numbers."),
    ("S21", "* **Audit logging**: Audit logging covers every call.", "* **`json`**: json output."),
    ("S21", "- **Fuzz:** fuzz tests.", "- **Offline search:** Search works after indexing."),
    ("S21", "- **Read:** Read the file.", "- **Read:** Read-only access."),
    ("S22", "# Getting Started With Tools\n\n## How The Cache Works\n\n## Known Open Items\n",
     "# Getting started\n\n## Minimum Supported Rust Version (MSRV)\n\n## How the cache works\n"),
    ("S22", "# How It Works\n\n## Run Windows Terminal\n\n## Fix Common Errors\n",
     "# Install Visual Studio\n\n## Configure GitHub Actions\n\n## Run Windows Terminal\n"),
    ("S22", "# How It Works\n\n## Where It Runs\n\n## Why It Helps\n", "#\nHow It Works\n#\nWhere It Runs\n#\nWhy It Helps\n"),
    ("S22", "# The Full Setup Guide\n\n## Run The Unit Tests\n\n## Fix Common Errors\n\n## Notes\n",
     "```\n# Run The Tests\n# Fix Common Errors\n# Read The Notes\n```\n"),
    ("S23", "We ship " + "a **big** and ".join([""] * 8) + "small thing.",
     "**Checks:** all pass.\n\n" * 8),
    ("S23", "It has " + "**fast** and " * 6 + "small parts.", "Type " + "`**x**` and " * 8 + "stop."),
    ("S23", "It has " + "**fast** and " * 6 + "small parts.", "So " + "2 ** 3 ** 4 and " * 8 + "stop."),
    ("S23", "It has " + "**fast** and " * 6 + "small parts.", "Click " + "**Save**, then " * 8 + "stop."),
):
    def found(text):
        return any(f.startswith(rule + " ") for f in lint_stdin(text)[1]["findings"])
    ok(found(tell), f"{rule} flags {tell[:40]!r}")
    ok(not found(near_miss), f"{rule} passes {near_miss[:40]!r}")
ok(lint_stdin("- **  ** Note\\n")[0] == 0, "a blank bold label is no crash")
ok(lint_stdin("Free. No ads. No tracking.\n")[1]["machine_likeness"] == 0, "S17-S23 leave the score alone")
for fence in ("~~~\n{}\n~~~\n", "- step\n\n  ```\n  {}\n  ```\n"):
    ok(lint_stdin(fence.format("Free. No ads. No tracking."))[0] == 0, f"passes code in {fence[:4]!r} fences")
ok(not any(f[:3] in ("S17", "S18", "S19", "S20") for f in lint_stdin('Avoid "No hacks. No workarounds." and `let that sink in`.\n')[1]["findings"]),
   "quoted habits are mentions, not uses")

print(f"\nALL {PASS} CHECKS PASSED")
