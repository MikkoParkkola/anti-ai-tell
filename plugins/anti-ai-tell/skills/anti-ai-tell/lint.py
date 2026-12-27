#!/usr/bin/env python3
"""anti-ai-tell linter — flags mechanical tells that text was written by AI.

Tier-1 ONLY. A clean run means the cheap, machine-detectable tells are gone.
It cannot judge reasoning, sycophancy, or concreteness; that is the Tier-2
hand-pass in SKILL.md. Clean lint != reads human.

Checks (IDs referenced by SKILL.md):
  S1  em-dash overuse                 S8  banned vocabulary (era-aware)
  S2  negative parallelism            S9  copulative avoidance (serves as...)
  S3  uniform sentence rhythm         S10 rule-of-three runs
  S4  uniform paragraph length        S11 vague attribution
  S5  throat-clearing openers         S12 markdown in prose
  S6  connective filler               S13 density-watch vocabulary clusters
  S7  closing-bow wrap-ups            S16 hidden and look-alike characters
  S17 staccato drama (No X. No Y.)    S18 sayings that sound deep
  S19 shallow -ing tails              S20 draft history in the text
  S21 list labels that repeat         S22 Title Case headings
  S23 bold as decoration

Usage:
    python3 lint.py FILE [--json] [--prose]
    cat FILE | python3 lint.py
    --prose: enable S12 (markdown flagging) for plain-prose targets
             (emails, posts); leave off for READMEs/docs where markdown
             is the medium.

Exit code: 0 = clean, 1 = tells found (CI-gateable).

Vocabulary lives in data/vocabulary.json next to this repo's root; the linter
finds it relative to its own location so the skill works installed anywhere.
"""
from __future__ import annotations

import json
import re
import statistics
import sys
import unicodedata
from collections import Counter
from pathlib import Path

# ── vocabulary loading ───────────────────────────────────────────────────────


def load_vocab() -> dict:
    here = Path(__file__).resolve().parent
    for candidate in (
        here / "vocabulary.json",
        here / "data" / "vocabulary.json",
        here.parent / "data" / "vocabulary.json",
        here.parent.parent / "data" / "vocabulary.json",
    ):
        if candidate.exists():
            return json.loads(candidate.read_text(encoding="utf-8"))
    return {}


VOCAB = load_vocab()


def word_pattern(words: list[str]) -> re.Pattern | None:
    if not words:
        return None
    alts = "|".join(re.escape(w) for w in sorted(words, key=len, reverse=True))
    return re.compile(rf"\b({alts})\b", re.I)


HARD_BAN = word_pattern(VOCAB.get("hard_ban", {}).get("words", []))
STRONG_FLAG = word_pattern(VOCAB.get("strong_flag", {}).get("words", []))
DENSITY_WATCH = word_pattern(VOCAB.get("density_watch", {}).get("words", []))
COPULATIVE = word_pattern(VOCAB.get("copulative_avoidance", {}).get("phrases", []))

# ── structural patterns ──────────────────────────────────────────────────────

ANTITHESIS = [
    re.compile(r"\bit'?s not (just )?\w[\w\s]{0,40}?[;,]?\s+it'?s\b", re.I),
    re.compile(r"\bnot just \w[\w\s]{0,40}?,?\s+but\b", re.I),
    re.compile(r"\bnot only \w[\w\s]{0,40}?,?\s+but(\s+also)?\b", re.I),
    re.compile(r"\bisn'?t (about|just) \w[\w\s]{0,40}?,?\s+(it'?s|but)\b", re.I),
    re.compile(r"\bnot (merely|simply) \w[\w\s]{0,40}?,?\s+but\b", re.I),
]
OPENERS = re.compile(
    r"^\s*(in today'?s [\w\s-]*world|it'?s worth noting|at its core|in the (ever-)?evolving|"
    r"in the realm of|when it comes to|in an era|needless to say|first and foremost|"
    r"it is important to (note|remember|understand)|in the world of|have you ever wondered|"
    # "from the moment you…" — named by Pangram (the only detector scoring 4/4 in
    # PopSci's 2026-07 five-tool test) as the giveaway phrase in ChatGPT output.
    r"from the moment (you|it|they|we))",
    re.I,
)
FILLER = re.compile(
    r"\b(moreover|furthermore|additionally|ultimately|that said|in essence|"
    r"it'?s important to note|notably|crucially)\b",
    re.I,
)
CLOSERS = re.compile(
    r"^\s*(in conclusion|overall|in summary|to sum up|all in all|at the end of the day|"
    r"in closing|wrapping up|to conclude)\b",
    re.I,
)
VAGUE_ATTRIBUTION = re.compile(
    r"\b(studies (show|suggest|indicate)|experts (say|agree|believe)|"
    r"research (shows|suggests|indicates)|many (critics|observers|analysts) (argue|believe|note)|"
    r"industry reports suggest|it is widely (believed|acknowledged|recognized))\b",
    re.I,
)
EMDASH = re.compile(r"—|\s--\s")
SENT_SPLIT = re.compile(r"[.!?]+(?:\s+|$)")
TRIAD = re.compile(r"\b\w+(?:\s\w+){0,2},\s+\w+(?:\s\w+){0,2},\s+and\s+\w+")
MARKDOWN = re.compile(r"(\*\*[^*]+\*\*|^#{1,6}\s|^\s*[-*]\s|^\s*\d+\.\s)", re.M)


# Emoji sequences and scripts such as Hebrew, Persian and Hindi need joiners, and the
# flags of England, Scotland and Wales end in tag characters.
_SCRIPTS = "\u0590-\u1CFF"
_EMOJI = "\u2600-\u27BF\uFE0F\U0001F000-\U0001FAFF"
_FLAGS = "|".join(
    "\U0001F3F4" + "".join(chr(0xE0000 + ord(c)) for c in f"gb{region}") + "\U000E007F"
    for region in ("eng", "sct", "wls")
)
VISIBLE_USE = re.compile(
    f"{_FLAGS}|(?<=[{_SCRIPTS}])[\u034F\u200C\u200D](?=[{_SCRIPTS}])"
    f"|(?<=[{_EMOJI}])\u200D(?=[\u2190-\u2BFF{_EMOJI}])"
)
# A variation selector picks the look of the character before it, so it needs one.
_VS = "\uFE00-\uFE0F\U000E0100-\U000E01EF"
STRAY_SELECTOR = re.compile(f"(?<![^\\s{_VS}])[{_VS}]")
# Cyrillic, then Greek, letters drawn like a Latin one. Others, as in 5 \u03bcg, are plain to see.
LOOK_ALIKES = set(
    "\u0405\u0406\u0408\u0410\u0412\u0415\u041A\u041C\u041D\u041E\u0420\u0421\u0422\u0425"
    "\u0430\u0435\u043E\u0440\u0441\u0443\u0445\u0455\u0456\u0458\u04BB\u04CF\u0501\u051B\u051D"
    "\u0391\u0392\u0395\u0396\u0397\u0399\u039A\u039C\u039D\u039F\u03A1\u03A4\u03A5\u03A7\u03BF"
)


def hidden_characters(line: str) -> list[str]:
    """Code points in `line` that a reader cannot see or would misread."""
    line = VISIBLE_USE.sub(" ", line)
    found = [c for c in line if c == "\u034F" or unicodedata.category(c) == "Cf"
             or c != " " and unicodedata.category(c) == "Zs"]
    found += STRAY_SELECTOR.findall(line)
    chars = [c for c in line if not unicodedata.category(c).startswith("M")]
    bases = "".join(unicodedata.normalize("NFD", c)[0] for c in chars)  # accents off, one for one
    for word in re.finditer(r"[^\W\d_]+", bases):
        if any("LATIN" in unicodedata.name(c, "") for c in word[0]):
            found += [chars[i] for i in range(*word.span()) if bases[i] in LOOK_ALIKES]
    return [f"U+{ord(c):04X} {unicodedata.name(c, 'unnamed').lower()}" for c in dict.fromkeys(found)]


def paragraphs(text: str) -> list[str]:
    return [p for p in re.split(r"\n\s*\n", text) if p.strip()]


# Use-mention distinction: words inside fenced code blocks, code spans,
# italics, or double quotes are MENTIONED (discussed), not USED. Mask them
# before vocabulary/parallelism scans so a document ABOUT AI tells can pass
# its own lint.
FENCED_BLOCK = re.compile(r"^[ \t]*(```|~~~).*?^[ \t]*\1", re.M | re.S)
MENTION_SPANS = [
    re.compile(r"`[^`\n]+`"),
    re.compile(r"\*[^*\n]+\*"),
    re.compile(r"“[^”\n]+”"),
    re.compile(r'"[^"\n]+"'),
]


def mask_mentions(text: str) -> str:
    # fenced code blocks first (multi-line; preserve line structure)
    text = FENCED_BLOCK.sub(
        lambda m: "\n".join(" " * len(ln) for ln in m.group(0).splitlines()), text
    )
    for pat in MENTION_SPANS:
        text = pat.sub(lambda m: " " * len(m.group(0)), text)
    return text


# S17-S20: ideas from blader/humanizer (MIT, github.com/blader/humanizer), patterns
# written here. Trial on 600 READMEs of published packages: no hits.
_SHORT = r"[\w'’-]+(?: [\w'’-]+){0,3}\."
PHRASES = [
    (re.compile(rf"\b(?:No|Zero(?! is\b)) {_SHORT}\s+(?:No|Zero|(?:Just|Only) (?:one|an?|your)) {_SHORT}"),
     "S17 staccato drama", "say it in one sentence"),
    (re.compile(
        r"\b(?:is|are|becomes?) the (?:(?:heartbeat|lifeblood|soul|oxygen|bedrock) of\b|"
        r"(?:language|currency|architecture) of (?:\w+ )?(?:trust|love|power|success|growth|"
        r"progress|influence|attention|innovation|leadership|work)\b)|"
        r"(?<=[\w,] )at (?:its|their) core\b|"  # S5 has the paragraph opener
        r"\bwhat (?:really|truly) matters\b|\bthe deeper (?:issue|question|truth)\b|"
        r"\bthat['’]s the real (?:win|point|story)\b|\blet that sink in\b", re.I),
     "S18 saying that sounds deep", "say what happened"),
    (re.compile(
        r",\s+(?:thereby\s+)?(?:(?:underscoring|symboli[sz]ing|showcasing|cementing|solidifying)\b|"
        r"(?:highlighting|reflecting|emphasi[sz]ing) (?:[\w-]+ ){0,2}(?:importance|need|value|"
        r"commitment|demand|role|significance|potential|power|impact|shift|trend|strength)\b)", re.I),
     "S19 shallow -ing tail", "end the sentence at the fact"),
    (re.compile(
        r"\bthis [\w-]+ (?:was|has been) (?:added|introduced|created) to replace\b|"
        r"\b(?:an?|the) (?:earlier|previous) (?:(?:draft|revision) of this|"
        r"version of this (?:brief|doc|document|page|section|table|text))\b", re.I),
     "S20 draft history", "describe what is true now"),
]
LABEL = re.compile(r"\s*[-*+]\s+\*\*([^*`\s][^*`]{1,39}?):?\*\*:?\s+(?:The |An? )?\1\b", re.I)
HEADING = re.compile(r"^#{1,6}[ \t]+(\S.*)", re.M)
SMALL_WORDS = set("a an and as at but by for from in is nor of on or per the to via vs with".split())
# Capitals on these mid-heading cannot come from a product name.
ORDINARY = re.compile(r"\s(?:It|Its|Your|You|This|That|The|And|Is|Are|Not|Works?|"
                      r"Guide|Overview|Setup|Usage|Tests|Errors|Reference)\b")
UI_STEP = re.compile(r"\b(?:click|select|choose|press|tap|open|go to)\b", re.I)


def title_case(heading: str) -> bool:
    words = re.findall(r"[A-Za-z][\w'’-]*", re.sub(r"`[^`]*`|\([^()]*\)", "", heading))
    big = [w for w in words[1:] if w.lower() not in SMALL_WORDS and not w.isupper()]
    return len(big) >= 2 and all(w[0].isupper() for w in big)


def pattern_findings(text: str, masked: str) -> list[str]:
    out = []
    for i, ln in enumerate(masked.splitlines(), 1):
        for pat, name, fix in PHRASES:
            m = pat.search(ln)
            if m:
                out.append(f"{name} L{i}: '{m.group(0).strip(', ')}' — {fix}.")

    code_free = FENCED_BLOCK.sub("", text)
    labels = [m.group(1) for m in map(LABEL.match, code_free.splitlines())
              if m]
    if labels:
        out.append(f"S21 list label repeats itself: {', '.join(labels[:5])}. Drop the label.")

    headings = HEADING.findall(code_free)
    titled = [h for h in headings if title_case(h)]
    if len(titled) >= 3 and len(titled) * 2 > len(headings) and any(map(ORDINARY.search, titled)):
        out.append(f"S22 Title Case headings: {len(titled)} of {len(headings)}. Use sentence case.")

    prose = "\n".join(ln for ln in code_free.splitlines() if not re.match(r"\s*([-*+|]\s|\d+\.)", ln) and not UI_STEP.search(ln))
    prose = re.sub(r"`[^`\n]*`", "", prose)
    bold = len(re.findall(r"(?<=\S )\*\*[^*\n]+\*\*", prose))  # not a label that opens a line
    if bold >= 6 and bold * 50 > len(prose.split()):
        out.append(f"S23 bold as decoration: {bold} in {len(prose.split())} words. Keep the one that matters.")
    return out


def main() -> int:
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    as_json = "--json" in sys.argv
    prose_mode = "--prose" in sys.argv

    if args and args[0] not in ("-",):
        text = open(args[0], encoding="utf-8", errors="replace").read()
        label = args[0]
    else:
        text = sys.stdin.read().replace("\r\n", "\n").replace("\r", "\n")  # as open() does
        label = "<stdin>"

    findings: list[str] = []
    lines = text.splitlines()
    paras = paragraphs(text)
    # vocabulary + parallelism scans run on mention-masked text (use-mention)
    masked = mask_mentions(text)
    masked_lines = masked.splitlines()
    masked_paras = paragraphs(masked)

    # S1 em-dash density (soft cap ~1 per 3 paragraphs)
    emdash_count = len(EMDASH.findall(text))
    cap = max(1, len(paras) // 3)
    if emdash_count > cap:
        findings.append(
            f"S1 em-dash overuse: {emdash_count} found, soft cap ~{cap} "
            f"({len(paras)} paragraphs). Swap most for periods/commas/parens."
        )

    # S2 negative parallelism / antithesis reflex
    for i, ln in enumerate(masked_lines, 1):
        for pat in ANTITHESIS:
            if pat.search(ln):
                findings.append(f"S2 negative parallelism L{i}: {ln.strip()[:90]}")
                break

    # S3 rhythm uniformity (low variance in sentence length = robotic cadence)
    sent_lens = [len(s.split()) for s in SENT_SPLIT.split(text) if len(s.split()) > 2]
    if len(sent_lens) >= 6:
        stdev = statistics.pstdev(sent_lens)
        mean = statistics.mean(sent_lens)
        cv = stdev / mean if mean else 0
        if cv < 0.45:
            findings.append(
                f"S3 uniform rhythm: sentence-length CV={cv:.2f} (<0.45 = robotic). "
                f"mean={mean:.0f}w stdev={stdev:.0f}. Mix short punches with long builds."
            )
        # also: runs of 3+ near-identical-length sentences
        run = 1
        for a, b in zip(sent_lens, sent_lens[1:]):
            run = run + 1 if abs(a - b) <= 3 else 1
            if run >= 4:
                findings.append(
                    "S3 length run: 4+ consecutive sentences within ±3 words of "
                    "each other. Break the meter."
                )
                break

    # S4 paragraph uniformity
    para_lens = [len(p.split()) for p in paras if len(p.split()) > 5]
    if len(para_lens) >= 4:
        pstdev = statistics.pstdev(para_lens)
        pmean = statistics.mean(para_lens)
        pcv = pstdev / pmean if pmean else 0
        if pcv < 0.30:
            findings.append(
                f"S4 evenly paced paragraphs: CV={pcv:.2f} (<0.30). Vary: mix a "
                "one-sentence paragraph into the longer blocks."
            )

    # S5 throat-clearing openers (paragraph starts)
    for p in paras:
        if OPENERS.match(p):
            findings.append(f"S5 throat-clearing opener: {p.strip()[:80]}")

    # S6 connective filler
    fil = FILLER.findall(text)
    if fil:
        c = Counter(w.lower() for w in fil)
        findings.append(
            "S6 connective filler: " + ", ".join(f"{w}×{n}" for w, n in c.most_common())
        )

    # S7 closing bow
    for p in paras:
        if CLOSERS.match(p):
            findings.append(f"S7 closing-bow wrap-up: {p.strip()[:80]}")

    # S8 banned vocabulary
    if HARD_BAN:
        hits = HARD_BAN.findall(masked)
        if hits:
            c = Counter(w.lower() for w in hits)
            findings.append(
                "S8 hard-ban vocabulary (measured AI markers — replace): "
                + ", ".join(f"{w}×{n}" for w, n in c.most_common())
            )
    if STRONG_FLAG:
        hits = STRONG_FLAG.findall(masked)
        if len(hits) >= 2:  # one may be deliberate; a cluster is a tell
            c = Counter(w.lower() for w in hits)
            findings.append(
                "S8 strong-flag vocabulary cluster: "
                + ", ".join(f"{w}×{n}" for w, n in c.most_common())
            )

    # S9 copulative avoidance
    if COPULATIVE:
        hits = COPULATIVE.findall(masked)
        if hits:
            c = Counter(h.lower() for h in hits)
            findings.append(
                "S9 copulative avoidance (prefer plain is/are/has): "
                + ", ".join(f"'{w}'×{n}" for w, n in c.most_common())
            )

    # S10 rule-of-three compulsion
    triads = TRIAD.findall(text)
    if len(triads) >= 3 and len(paras) > 0 and len(triads) / max(len(paras), 1) > 0.5:
        findings.append(
            f"S10 rule-of-three compulsion: {len(triads)} comma-triads in "
            f"{len(paras)} paragraphs. Vary list lengths (2 items, 4 items, none)."
        )

    # S11 vague attribution
    for i, ln in enumerate(masked_lines, 1):
        m = VAGUE_ATTRIBUTION.search(ln)
        if m:
            findings.append(f"S11 vague attribution L{i}: '{m.group(0)}' — name the source.")

    # S12 markdown in prose contexts (opt-in)
    if prose_mode:
        md = MARKDOWN.findall(text)
        if md:
            findings.append(
                f"S12 markdown artifacts in prose: {len(md)} (bold/headers/bullets). "
                "Strip for plain-prose targets."
            )

    # S13 density-watch clusters (common words, AI-elevated)
    if DENSITY_WATCH:
        for idx, p in enumerate(masked_paras, 1):
            hits = DENSITY_WATCH.findall(p)
            words_in_p = len(p.split())
            if words_in_p > 30 and len(hits) >= 4:
                c = Counter(w.lower() for w in hits)
                findings.append(
                    f"S13 density-watch cluster in paragraph {idx}: "
                    + ", ".join(f"{w}×{n}" for w, n in c.most_common())
                )

    # S14 concreteness (AAT.TXT.2): a long paragraph with zero concrete anchors
    # (no digit, no proper noun after the first word) is the "nothing concrete"
    # tell — partly mechanical where Tier-2 judgment used to be required.
    for idx, p in enumerate(masked_paras, 1):
        words = p.split()
        if len(words) <= 30:
            continue
        digits = len(re.findall(r"\d", p))
        propers = len(re.findall(r"(?<=\s)[A-Z][a-z]{2,}", p))  # capitalized, not para-start
        if digits == 0 and propers == 0:
            findings.append(
                f"S14 no concrete anchor in paragraph {idx}: {len(words)} words, "
                "zero numbers, zero named things. Name one real number or thing."
            )

    # Voice fingerprint (AAT.TXT.4): the fingerprint's voice.avoid terms become
    # extra banned vocabulary — the positive identity layer, not just a blocklist.
    if "--fingerprint" in sys.argv:
        fi = sys.argv.index("--fingerprint")
        try:
            fp = json.loads(open(sys.argv[fi + 1], encoding="utf-8").read())
            avoid = (fp.get("voice") or {}).get("avoid") or []
            for term in avoid:
                if re.search(rf"\b{re.escape(term)}\b", masked, re.I):
                    findings.append(f"S15 fingerprint voice.avoid hit: '{term}'")
        except Exception:
            pass

    # Headline machine-likeness score (AAT.TXT.3): 0–100, low sentence-length
    # variance + many tells => high. A single number that says "how machine."
    _sl = [len(s.split()) for s in SENT_SPLIT.split(text) if len(s.split()) > 2]
    if len(_sl) >= 6:
        _cv = statistics.pstdev(_sl) / statistics.mean(_sl) if statistics.mean(_sl) else 0
        _uniformity = max(0.0, 1 - min(_cv, 0.6) / 0.6)  # 1 = robotic, 0 = varied
    else:
        _uniformity = 0.0
    ml_score = round(min(100, 100 * (0.6 * _uniformity + 0.08 * len(findings))))

    # S16 hidden and look-alike characters. After the score by choice: they were rare
    # in the model output we counted (docs/hidden-characters.md).
    for i, ln in enumerate(text.removeprefix("\ufeff").split("\n"), 1):
        hidden = hidden_characters(ln)
        if hidden:
            findings.append(f"S16 hidden or look-alike characters L{i}: {', '.join(hidden)}")

    # S17-S23 also stay outside the score, so scores remain comparable between versions.
    findings += pattern_findings(text, masked)

    # ── report ──
    if as_json:
        print(json.dumps({"file": label, "clean": not findings,
                          "machine_likeness": ml_score, "findings": findings}, indent=1))
        return 0 if not findings else 1

    if not findings:
        print(
            f"OK {label}: Tier-1 clean (machine-likeness {ml_score}/100). Now do the "
            "Tier-2 hand-pass (visible reasoning, anti-sycophancy, concreteness, "
            "committed judgment) — the linter can't see those."
        )
        return 0

    print(f"FAIL {label}: {len(findings)} Tier-1 tell(s), machine-likeness {ml_score}/100:")
    for f in findings:
        print(f"  - {f}")
    print("\nFix these, then the Tier-2 hand-pass (SKILL.md). Clean lint != reads human.")
    return 1


if __name__ == "__main__":
    sys.exit(main())
