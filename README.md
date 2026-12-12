# Whole-Archive Guardian

**Audit an entire archive — repo + docs + decision records + logs + chat
exports — in ONE SubQ Savant request. No chunking. No embeddings. No RAG.**

Built for [The Contextmaxxing Competition](https://subq.ai/contextmax)
(Best Document Intelligence / Best Agent Workflow).

## The problem retrieval can't solve

The expensive defects in a long-lived project are *relational*:

- pricing says **$20/month** in the docs and **$12/month** on the landing page;
- an ADR retired API `/v1` in January, the client still calls `/v1` in March;
- policy says *two approvers for production*, the deploy log shows one;
- a compliance pack is "complete" in the summary and `TODO: paste evidence`
  in the attachment.

Chunk-and-retrieve can't find these. Retrieval returns passages that resemble
your query — but neither side of a contradiction resembles the other, and you
don't know the query until you've already found the defect. The only way to
compare every statement against every other statement is to hold the whole
archive in one context. That is exactly what Savant's 4M-token window is for.

## How it uses Savant

1. **Pack** — every text file is inlined with stable `path:line` anchors
   (`@@FILE path@@`, lines numbered `N|text`), up to ~3M estimated tokens,
   leaving headroom in the 4M window. Omitted text files (over budget / oversize / unreadable) are listed in
   an `@@OMITTED@@` section, never silently dropped; non-text files and
   benchmark ground-truth files are excluded by design.
2. **One request** — the entire packed archive goes to `subq-savant-1.4`
   (`https://api.subq.ai/v1`, OpenAI-compatible) in a single chat-completions
   call. Savant does all the long-context work: cross-referencing decisions,
   policies, code and logs against each other.
3. **Verify** — the model must cite *both sides* of every finding with exact
   quotes. A local anti-hallucination gate checks every quote really exists
   at its cited `file:line`; findings that fail are withheld in a separate
   "rejected" section, never silently kept.
4. **Report** — verified findings as Markdown + JSON, each with severity
   (BLOCK/WARN), both citations, and one deterministic next action.

Finding kinds: `CONTRADICTION`, `SUPERSEDED_STILL_CITED`,
`GUARDRAIL_VIOLATION`, `ORPHAN_COMMITMENT`, `PLACEHOLDER_AS_DONE`.
The taxonomy extends our earlier agent-guardrail work (PASS/WARN/BLOCK
verdicts over single execution traces) from one trace to a whole archive.

## Quickstart

```bash
git clone https://github.com/raychanAA44/whole-archive-guardian
cd whole-archive-guardian

# 1. Get a free Savant key (free through Dec 13, 2026): https://console.subq.ai
export SUBQ_API_KEY=...            # never commit this

# 2. Audit any directory — a repo, a docs tree, an exported workspace
python -m guardian /path/to/archive --out report
cat report.md

# No key yet? See exactly what would be sent:
python -m guardian /path/to/archive --dry-run
```

Zero dependencies (Python 3.10+ standard library only).

## Try the planted-defect benchmark

`examples/make_mega_archive.py` generates a synthetic archive with 8 planted
cross-document defects, each pair buried thousands of filler lines apart in
different files, plus `ground_truth.json`. Scale it up to stress the context:

```bash
python examples/make_mega_archive.py /tmp/mega-archive 60000   # ~850k est. tokens
python -m guardian /tmp/mega-archive --out /tmp/report
python examples/score.py /tmp/report.json /tmp/mega-archive-ground-truth.json
# -> pair_recall: fraction of planted defect pairs cited on BOTH sides
```

## Privacy warning

The tool sends the **entire archive** to the SubQ API. Do not point it at
secrets, credentials or other people's private data; review the packed
prompt first with `--dry-run`.

## Design notes

- **Citations or it didn't happen.** Mega-context audits are only useful if
  they're checkable; the verification gate is the trust layer.
- **Honest budget.** Token counts are estimates (~4 chars/token) and labelled
  as such; the packer caps at ~3M estimated tokens by default
  (`--max-chars` to change).
- **Other models:** none. Savant does the core long-context work, as the
  contest requires; everything else is deterministic local code.

## License

MIT. Original work; no third-party code.
