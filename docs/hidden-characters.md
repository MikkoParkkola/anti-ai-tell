# Do AI models hide characters in their text?

Almost never, in the output we checked. Text can hold things a reader does not see: zero-width
characters, tag characters, odd spaces, or a Cyrillic letter that looks Latin. We counted
them in stored output from six model families (December 2026).

| Model family | Latest 200 outputs with a mark | All stored outputs | With a mark |
| --- | ---: | ---: | ---: |
| Claude | 0 | 2,541 | 1 |
| GPT | 0 | 20,000 | 12 |
| Gemini | 0 | 1,158 | 0 |
| Muse | 0 | 5,286 | 2 |
| Grok | 0 | 10,264 | 9 |
| Kimi | 0 | 3,616 | 1 |

That is 25 of 42,865 outputs, about 94 million characters.

- **Source:** technical English, mostly code reviews and assistant replies of more than 300
  characters, received through command-line tools and APIs. Text copied from a chat web page may differ;
  we did not test that.
- **What counted as a mark:** every format character (Unicode category Cf), every space other
  than the ordinary one (category Zs), every variation selector, and every word that mixes Latin
  with Cyrillic or Greek letters. That is wider than the check in `lint.py`, which leaves a unit such
  as μg alone.
- **What it found:** 14 words with mixed alphabets, 33 odd spaces and 6 invisible characters, in
  those 25 outputs. No tag characters and no variation selectors.
- **What you cannot check:** the outputs are private, so we publish the counts and not the text.
- **GPT:** capped at the newest 20,000 outputs.
- **The 25 hits:** we counted them and did not trace where each came from. A model can also
  repeat a character from the text it was given.
- **The counter works:** a planted zero-width space, word joiner, byte order mark, tag
  character, non-breaking space and Cyrillic letter were all found.
- **Not covered:** statistical watermarks, which live in the choice of words. No character
  check can see them.

`lint.py` still flags hidden characters (S16), because they break search, links and code
copied from a page. They were this rare in the output we counted, so we chose to leave them out of the
machine-likeness score. We did not count human text, so this says nothing about who wrote a page.
