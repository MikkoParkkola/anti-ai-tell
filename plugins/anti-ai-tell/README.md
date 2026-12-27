# anti-ai-tell for Claude Code

This plugin keeps drafts and designs from reading as AI-generated. It holds:

- a writing skill, with rules Claude applies while it drafts
- `/aat-lint`, which checks a file for prose and visual tells
- `/aat-fingerprint`, which records your accent colour, font, voice and density in `fingerprint.json` in your project
- three hooks: one checks text, style and web files (`.md`, `.css`, `.tsx` and similar) after Claude writes or edits them, one loads your fingerprint when a session starts, and one reminds Claude to ask for missing style choices when your prompt contains words such as "landing page" or "logo"

The checkers are Python 3.10+ scripts with no dependencies. They run on your machine and send nothing anywhere.

Install it from Claude Code:

```
/plugin marketplace add MikkoParkkola/anti-ai-tell
/plugin install anti-ai-tell@anti-ai-tell
```

The [project page](https://github.com/MikkoParkkola/anti-ai-tell) has the evidence behind each rule and the versions for other AI clients. MIT licence, see `LICENSE`.
