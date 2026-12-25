# Contributing

Thanks for helping. This list is a curation, not a catalog. Every entry should be among the best resources on vericoding, with one sentence telling readers why it is worth their time.

## Ground Rules

- One resource per pull request, titled `Add Name of Resource`.
- Search the README, open pull requests, and closed issues first.
- Only suggest things you have used or read.
- AI tools may help you draft, but check every link, number, and claim yourself. Pull requests that look like unreviewed AI output will be closed. Vericoding is about not trusting unchecked output, and that applies here too.
- If you only want to suggest a resource, use the [suggestion form](https://github.com/JGalego/awesome-vericoding/issues/new?template=suggest-resource.yml) instead.

## Scope

In scope is anything about writing code that comes with a machine-checked proof against a formal specification: languages, verifiers, proof assistants, verified systems, learning material, and research on AI that writes code, specifications, or proofs.

Out of scope:

- Testing, fuzzing, and static analysis that do not produce proofs.
- Design-level model checking with no link to code, such as most TLA+ work. Awesome TLA+ covers it.
- Formalized mathematics, unless the technique carries over to program proofs. The Theorem-Proving Models section has a high bar.
- Services that sell audits without public tools or research.
- Companies that only use "formal verification" as a label, with no public tool, model, paper, or repository.

## Quality Bar

| Type              | Requirements                                                                                                                                                                  |
| ----------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Tool              | Public, documented, and installable. Commits or releases within the last 12 months. Not archived.                                                                             |
| Paper             | Peer-reviewed at a recognized venue, or at least 25 citations, or introduces a benchmark or tool others use. Preprints under six months old need a clear reason to be listed. |
| Benchmark         | Public data, a documented size, and an evaluation harness or protocol.                                                                                                        |
| Learning resource | Current with the tool it teaches. Free, or marked 💰.                                                                                                                         |
| Essay             | A widely read argument or story about verified software by a practitioner or researcher. Not a product announcement.                                                          |
| Organization      | Verified software or AI vericoding is a primary focus, with a public description of the work.                                                                                 |
| Company           | Verified software or AI vericoding is the main product or research focus, backed by a public tool, model, paper, or repository, not only a landing page.                      |

Workshop papers count as peer-reviewed only when they appear in the workshop's archival proceedings. Say in your pull request which workshop it is and link the proceedings or the accepted-papers page. A non-archival paper, a poster, an extended abstract, or a bare "accepted at" with nothing to confirm it is treated as a preprint. Scout flags workshop and co-located venues so a maintainer can check.

Subsections are shortlists. Aim for at most 15 entries in a flat subsection and at most 10 in each language group of a nested one, such as Proof and Annotation Synthesis. Cheat sheets are exempt because they cover every language. When your target is full, say which entry yours should replace and why, or why it is worth the extra place. Maintainers prune for quality, not to hit a number: archived, superseded, or never-published entries go first.

## Entry Format

Tools and other resources:

```md
- [Name](https://project.example) - What it does and why it matters, in one sentence.
```

A tool entry may cite its defining paper at the end of the description, for example `([OOPSLA 2023 paper](https://doi.org/10.1145/3586037))`.

Papers:

```md
- [Exact Paper Title](https://arxiv.org/abs/2409.13082) - What it contributes, in one sentence. *OOPSLA 2025* · [Code](https://github.com/org/repo)
```

Essays use the paper format with a short venue tag such as *Blog 2026*.

Benchmarks go in the Benchmarks table. Keep it sorted by year, then by name, and realign the table with `python3 scripts/align_tables.py README.md`. The pre-commit hook does this for you.

Companies:

```md
- [Name](https://company.example) - What they build, in one sentence.
```

Link the company's own site, not a press article. Leave out funding amounts, valuations, and customer claims. Say in your pull request how you checked the description, for example a public repo, paper, or documentation. Companies that are acquired, pivot away from verification, or go quiet for more than a year are removed.

Description rules:

- Start with a capital letter and end with a period. Keep it under 30 words, and do not repeat the entry's name.
- State facts, not marketing. Words like "blazing", "best", or "revolutionary" will be removed. Numbers must come from the source.
- Use the published venue and year as the venue tag, such as *OOPSLA 2025*. Use *arXiv 2026* for preprints, and update the tag when the paper is published.
- Use current names, such as Rocq instead of Coq.

Section headings start with an emoji, followed by an overview in italics: one short sentence with no commas or semicolons that adds something the heading does not. If you add or rename a section, update the table of contents to match; awesome-lint checks it.

Markers:

- ⭐ marks a good place to start. Maintainers assign it, at most two per subsection.
- 🏭 marks production use. Link the public evidence in your pull request.
- 💰 marks a paid resource.

## Ordering

- Tools, books, courses, venues, forums, organizations, and companies are alphabetical.
- Papers, essays, and verified systems are ordered by year of first public release, oldest first, so each subsection reads as a lineage.
- Benchmarks are ordered by year, then by name.

## Links

- Link the canonical home: the project site or repository, the arXiv abstract page (not the PDF) for papers, or the DOI for papers without an arXiv version.
- Use HTTPS and drop tracking parameters.
- When a repository moves, link the new location instead of relying on the redirect.
- A URL may appear only once as a main link in the README, because awesome-lint rejects duplicates. Refer to other entries by name.
- When a page disappears, link a Wayback Machine snapshot with an explicit timestamp, such as `https://web.archive.org/web/20260101000000/https://example.com/page`.

## Before Opening a Pull Request

1. Install the hooks once with `pip install pre-commit && pre-commit install`, or run `pre-commit run --all-files` before pushing. The hooks run awesome-lint, align tables, and fix whitespace.
2. Check the two entries next to yours. If one no longer meets the quality bar, fix it or say so in your pull request.
3. Fill in the pull request template.

## Maintenance

Four automated checks keep the list healthy, a scout looks for new entries, and a last job publishes the list:

- **Lint** runs awesome-lint on every pull request, and fails if a primer uses an escape hatch from the Trust Checklist.
- **Primers** runs each primer through its verifier, at the version pinned in `scripts/primers/<name>.sh`, on pull requests that touch it and once a month. Run one locally with `python3 scripts/primers.py check dafny`. A new primer needs a check script that fails when the proof does not go through.
- **Links** runs lychee on every pull request and once a month, and opens an issue when links break.
- **Currency** checks every GitHub repository in the list once a month and opens an issue for any that are archived, missing, or inactive for over a year.
- **Scout** runs weekly, collects recent papers, repositories, and blog posts, drops filler with a Gemini model, checks papers against the paper bar above, and opens an issue labeled `scout` for maintainers to triage. Preprints with no venue and under 25 citations go in a collapsed watchlist that is rechecked every week, and scout issues older than two weeks are closed. It never edits the list. Check every link, number, and claim before proposing an entry.
- **Draft** runs when a maintainer comments `/draft <url>` on a scout issue. It drafts that one entry with a model, checks it against these rules, and opens a pull request with only that line added, or comments with the reason it declined. `/draft all` does the same for every candidate in the issue, up to 10, one pull request each. A person must still check each one before merging.
- **Review commands** let a maintainer comment `/reject <reason>` on a pull request, where the reason is `out-of-scope`, `duplicate`, `low-quality`, or `not-yet`. It labels the pull request with the reason, closes it, and deletes its branch. Scout never reports a candidate again once its `scout` pull request is closed.
- **Pages** publishes the list as a website on every push to `main`, with search and filters. It first writes `data/list.json` from the README, which the filters read and which anyone can fetch, `badges/sorry.json` for the README badge, `new.html` and `feed.xml`, which list entries by the commit that added them, and `llms.txt` and `llms-full.txt`, an index and a full copy of the list for language models, as [llmstxt.org](https://llmstxt.org) describes. To preview it locally, run `python3 scripts/build_data.py --out data/list.json && python3 scripts/whats_new.py && python3 scripts/llms_txt.py && bundle install && bundle exec jekyll serve --baseurl ""` and open <http://localhost:4000/>. It also builds the [Dafny playground](playground/dafny/README.md) and checks its verdicts against native Dafny, and publishes nothing if they differ.

Tools that are archived or inactive for more than a year are removed. Papers stay unless they are retracted or clearly superseded.

## Mentioned in Awesome Vericoding

If your project is listed, you are welcome to add this badge to its README:

```md
[![Mentioned in Awesome Vericoding](https://awesome.re/mentioned-badge.svg)](https://github.com/JGalego/awesome-vericoding)
```
