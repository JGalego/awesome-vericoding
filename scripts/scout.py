#!/usr/bin/env python3
"""Find recent resources that may belong in the list and report them for review.

Candidates come from free, keyless sources: the arXiv API, the GitHub search
API, and the RSS or Atom feeds of the blogs already in the list. Anything that
is already linked from the README, or that an earlier scout issue already
reported, is dropped. A model reached through an OpenAI-compatible API (Gemini by default) then reads each candidate's
title and abstract and keeps only those that look substantive and in scope. The
model never browses and never edits the list: it only answers keep or drop for
text this script fetched, and a maintainer decides what to add.

    GITHUB_TOKEN=... SCOUT_API_KEY=... GITHUB_REPOSITORY=owner/repo python3 scripts/scout.py --out scout-report.md

The script always exits 0 when it could run. When $GITHUB_OUTPUT is set it
writes `candidates` there so a workflow can decide whether to open an issue.
If the model is unavailable the report lists the candidates unfiltered and says
so.

Papers are also checked against the Paper row of the Quality Bar in
contributing.md: a recognized venue or at least 25 citations. Venue comes from
arXiv's journal reference and comment fields and from OpenAlex; citations come
from OpenAlex. Preprints that do not meet the bar go in a collapsed Watchlist
section with a hidden marker. Every later run rechecks the marked preprints and
reports any that now qualify under "Now eligible".
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Callable, Iterable, Optional

USER_AGENT = "awesome-vericoding-scout"
# Any OpenAI-compatible chat endpoint works. The defaults are Google's Gemini API,
# which has a free tier; override them with SCOUT_API_URL and SCOUT_MODEL.
API_URL = os.environ.get("SCOUT_API_URL") or "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions"
# A comma-separated list: each model is tried in turn until one answers.
# gemini-flash-latest timed out for this key; these pinned models passed the probe.
DEFAULT_MODEL = "gemini-3.5-flash,gemini-3.1-flash-lite"
# The free tier allows only a handful of requests a minute.
MODEL_PAUSE = 7
SCOUT_LABEL = "scout"

LINK = re.compile(r"\]\((https?://[^)\s]+)\)")
URL_ANYWHERE = re.compile(r"https?://[^\s)>\]\"']+")
ARXIV_ID = re.compile(r"arxiv\.org/(?:abs|pdf|html)/([0-9]{4}\.[0-9]{4,5})(?:v[0-9]+)?", re.I)

ARXIV_QUERIES = [
    "abs:vericoding",
    '(abs:Dafny OR abs:Verus OR abs:"Lean 4" OR abs:Rocq OR abs:Isabelle/HOL OR abs:"Liquid Haskell")'
    ' AND (abs:LLM OR abs:LLMs OR abs:"language model" OR abs:"language models")',
    '(abs:"verified code generation" OR abs:"proof synthesis" OR abs:"proof repair"'
    ' OR abs:"formally verified code" OR abs:"verified program synthesis" OR abs:"automated program verification")'
    ' AND (abs:LLM OR abs:LLMs OR abs:"language model" OR abs:"language models" OR abs:agent OR abs:agents)',
    '(abs:"loop invariant" OR abs:"program specification" OR abs:"formal specification")'
    ' AND (abs:LLM OR abs:"language model")',
]
GITHUB_QUERIES = [
    "vericoding in:name,description,readme",
    '"verified code generation" in:description,readme',
    "dafny llm in:description,readme",
    "verus llm in:description,readme",
    "lean4 agent verification in:description",
]
FEEDS = {
    "Leo de Moura's Blog": "https://leodemoura.github.io/feed.xml",
    "Proofs and Intuitions": "https://proofsandintuitions.net/feed.xml",
    "Marc's Blog": "https://brooker.co.za/blog/rss.xml",
    "Dafny Blog": "https://dafny.org/blog/feed.xml",
    "Can We Secure AI With Formal Methods?": "https://newsletter.for-all.dev/feed",
    "Computer Things": "https://buttondown.com/hillelwayne/rss",
}

# Keep these in step with the Scope section of contributing.md.
RUBRIC = """\
You screen candidate references for an awesome list about vericoding: code that
comes with a machine-checked proof against a formal specification, written by
people or by AI. In scope: verification-aware languages, verifiers, proof
assistants, verified systems, benchmarks, agent tooling, and research on AI that
writes verified code, specifications, or proofs.

Answer keep=false for anything that is:
- marketing, a product announcement, funding news, or press coverage;
- a listicle, a trend piece, or padded writing with bizspeak and little content;
- a claim with no checkable artifact such as code, proofs, data, or a method;
- a passing mention of formal verification, or formalized mathematics with no
  carry-over to program proofs;
- testing, fuzzing, or static analysis that does not produce proofs.

Answer keep=true only when the text points to substantive, checkable work that
clearly fits. When in doubt, answer keep=false. Judge only the text you are
given and never assume facts beyond it.

Reply with JSON only: a list of {"id": "<id>", "keep": true|false, "reason": "<at most 15 words>"}, one object per candidate.
"""


@dataclass
class Candidate:
    id: str
    title: str
    url: str
    kind: str  # paper, repo, post
    summary: str
    date: str
    source: str
    verdict: Optional[bool] = None
    reason: str = ""
    comment: str = ""  # arXiv's author comment, where "Accepted at ..." usually appears
    journal_ref: str = ""
    venue: str = ""
    citations: Optional[int] = None
    tier: str = ""  # "eligible" or "watch" for papers once checked against the bar


# --------------------------------------------------------------------------
# Known resources


def normalize(url: str) -> str:
    """Reduce a URL to a key that matches its other spellings."""
    url = url.strip().rstrip(".,;")
    match = ARXIV_ID.search(url)
    if match:
        return f"arxiv:{match.group(1)}"
    parsed = urllib.parse.urlparse(url)
    host = parsed.netloc.lower().removeprefix("www.")
    path = parsed.path.rstrip("/")
    if host == "github.com":
        parts = [p for p in path.split("/") if p]
        if len(parts) >= 2:
            name = parts[1].removesuffix(".git")
            return f"github:{parts[0].lower()}/{name.lower()}"
    if host in ("doi.org", "dx.doi.org"):
        return f"doi:{path.lstrip('/').lower()}"
    return f"{host}{path}".lower()


def known_keys(*texts: str) -> set[str]:
    keys: set[str] = set()
    for text in texts:
        for url in URL_ANYWHERE.findall(text):
            keys.add(normalize(url))
    return keys


# --------------------------------------------------------------------------
# HTTP


def fetch(url: str, headers: Optional[dict] = None, data: Optional[bytes] = None,
          timeout: int = 30, retry_on: tuple = (), pauses: tuple = (15, 45, 90)) -> Optional[bytes]:
    """GET or POST a URL. Statuses in retry_on (say 429 and 503) are retried after each pause."""
    request = urllib.request.Request(url, data=data, headers={"User-Agent": USER_AGENT, **(headers or {})})
    waits = list(pauses)
    attempt = 0
    while True:
        attempt += 1
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                return response.read()
        except urllib.error.HTTPError as error:
            detail = " ".join(error.read()[:300].decode("utf-8", "replace").split())
            if error.code in retry_on and waits:
                print(f"warning: {url}: HTTP {error.code}, retrying in {waits[0]}s", file=sys.stderr)
                time.sleep(waits.pop(0))
                continue
            print(f"warning: {url}: HTTP {error.code}: {detail}", file=sys.stderr)
            return None
        except (urllib.error.URLError, TimeoutError, OSError) as error:
            if attempt >= 3:
                print(f"warning: {url}: {error}", file=sys.stderr)
                return None


def github_get(path: str, token: str) -> Optional[object]:
    body = fetch(
        f"https://api.github.com{path}",
        headers={
            "Accept": "application/vnd.github+json",
            "Authorization": f"Bearer {token}",
            "X-GitHub-Api-Version": "2022-11-28",
        },
    )
    return json.loads(body) if body else None


# --------------------------------------------------------------------------
# Sources


ATOM = "{http://www.w3.org/2005/Atom}"
ARXIV_NS = "{http://arxiv.org/schemas/atom}"


def parse_arxiv(xml_text: str) -> list[Candidate]:
    out = []
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError:
        return out
    for entry in root.findall(f"{ATOM}entry"):
        link = (entry.findtext(f"{ATOM}id") or "").strip()
        match = ARXIV_ID.search(link)
        if not match:
            continue
        out.append(
            Candidate(
                id=f"arxiv:{match.group(1)}",
                title=" ".join((entry.findtext(f"{ATOM}title") or "").split()),
                url=f"https://arxiv.org/abs/{match.group(1)}",
                kind="paper",
                summary=" ".join((entry.findtext(f"{ATOM}summary") or "").split()),
                date=(entry.findtext(f"{ATOM}published") or "")[:10],
                source="arXiv",
                comment=" ".join((entry.findtext(f"{ARXIV_NS}comment") or "").split()),
                journal_ref=" ".join((entry.findtext(f"{ARXIV_NS}journal_ref") or "").split()),
            )
        )
    return out


def from_arxiv(days: int, sleep: Callable[[float], None] = time.sleep) -> list[Candidate]:
    since = (datetime.now(timezone.utc) - timedelta(days=days)).strftime("%Y-%m-%d")
    found: dict[str, Candidate] = {}
    for i, query in enumerate(ARXIV_QUERIES):
        if i:
            sleep(3)  # arXiv asks for one request every three seconds
        params = urllib.parse.urlencode(
            {"search_query": query, "sortBy": "submittedDate", "sortOrder": "descending", "max_results": 50}
        )
        body = fetch(f"https://export.arxiv.org/api/query?{params}")
        if not body:
            continue
        for cand in parse_arxiv(body.decode("utf-8", "replace")):
            if cand.date >= since:
                found.setdefault(cand.id, cand)
    return list(found.values())


def from_github(days: int, token: str) -> list[Candidate]:
    # Brand-new repositories with no stars are almost all noise, so ask for a
    # little traction and give projects three months to earn it.
    created = (datetime.now(timezone.utc) - timedelta(days=90)).strftime("%Y-%m-%d")
    pushed = (datetime.now(timezone.utc) - timedelta(days=days)).strftime("%Y-%m-%d")
    found: dict[str, Candidate] = {}
    for query in GITHUB_QUERIES:
        q = urllib.parse.quote(f"{query} pushed:>={pushed} created:>={created} stars:>=10 fork:false")
        data = github_get(f"/search/repositories?q={q}&sort=updated&per_page=20", token)
        for repo in (data or {}).get("items", []):
            if repo.get("archived"):
                continue
            cid = normalize(repo["html_url"])
            found.setdefault(
                cid,
                Candidate(
                    id=cid,
                    title=repo["full_name"],
                    url=repo["html_url"],
                    kind="repo",
                    summary=(repo.get("description") or "")
                    + f" ({repo.get('stargazers_count', 0)} stars, {repo.get('language') or 'no language'})",
                    date=(repo.get("created_at") or "")[:10],
                    source="GitHub",
                ),
            )
        time.sleep(2)  # the search API allows few requests per minute
    return list(found.values())


def parse_feed(xml_text: str, source: str) -> list[Candidate]:
    out = []
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError:
        return out
    items = [(i, "rss") for i in root.iter("item")] + [(e, "atom") for e in root.iter(f"{ATOM}entry")]
    for node, flavor in items:
        if flavor == "rss":
            title = node.findtext("title") or ""
            link = node.findtext("link") or ""
            summary = node.findtext("description") or ""
            date_text = node.findtext("pubDate") or node.findtext("{http://purl.org/dc/elements/1.1/}date") or ""
        else:
            title = node.findtext(f"{ATOM}title") or ""
            link_node = node.find(f"{ATOM}link")
            link = (link_node.get("href") if link_node is not None else "") or ""
            summary = node.findtext(f"{ATOM}summary") or node.findtext(f"{ATOM}content") or ""
            date_text = node.findtext(f"{ATOM}published") or node.findtext(f"{ATOM}updated") or ""
        if not link:
            continue
        summary = re.sub(r"<[^>]+>", " ", summary)
        out.append(
            Candidate(
                id=normalize(link),
                title=" ".join(title.split()),
                url=link.strip(),
                kind="post",
                summary=" ".join(summary.split())[:1200],
                date=parse_date(date_text),
                source=source,
            )
        )
    return out


def parse_date(text: str) -> str:
    text = text.strip()
    for fmt in ("%a, %d %b %Y %H:%M:%S %z", "%a, %d %b %Y %H:%M:%S %Z", "%Y-%m-%dT%H:%M:%S%z", "%Y-%m-%d"):
        try:
            return datetime.strptime(text, fmt).strftime("%Y-%m-%d")
        except ValueError:
            continue
    return text[:10]


def from_feeds(days: int) -> list[Candidate]:
    since = (datetime.now(timezone.utc) - timedelta(days=days)).strftime("%Y-%m-%d")
    out = []
    for name, url in FEEDS.items():
        body = fetch(url)
        if not body:
            continue
        out += [c for c in parse_feed(body.decode("utf-8", "replace"), name) if c.date >= since]
    return out


def scout_texts(repo: str, token: str) -> list[str]:
    """The title and body of every issue and pull request that carries the scout label."""
    texts: list[str] = []
    for page in range(1, 6):
        data = github_get(f"/repos/{repo}/issues?labels={SCOUT_LABEL}&state=all&per_page=100&page={page}", token)
        if not data:
            break
        texts += [f"{issue.get('title') or ''}\n{issue.get('body') or ''}" for issue in data]
        if len(data) < 100:
            break
    return texts


# --------------------------------------------------------------------------
# Bar check: the Paper row of the Quality Bar in contributing.md

CITATION_BAR = 25
MAX_WATCH_MONTHS = 18  # stop rechecking a preprint this long after it appeared
ACCEPTED = re.compile(
    r"\b(accepted (?:at|to|by|for|in)|to appear (?:in|at)|published (?:in|at)|appears in|in proceedings of|camera[- ]ready)\b",
    re.I,
)
# Venues that name a workshop or a side event. They still count as a venue, since only a
# person can decide whether a given workshop is recognized, but the report asks for a check.
WORKSHOP = re.compile(r"\bworkshops?\b|co-?located|in conjunction with|\bposter\b|extended abstract", re.I)
WATCH_MARK = re.compile(r"<!--\s*watch\s+(arxiv:\d{4}\.\d{4,5})\s*-->")
DONE_MARK = re.compile(r"<!--\s*eligible\s+(arxiv:\d{4}\.\d{4,5})\s*-->")


def venue_from_arxiv(journal_ref: str, comment: str) -> str:
    """A venue named by the authors on arXiv, or an empty string."""
    if journal_ref.strip():
        return journal_ref.strip()[:100]
    match = ACCEPTED.search(comment)
    if match:
        return re.split(r"\.\s|;|\n", " ".join(comment[match.start():].split()))[0].rstrip(" .,")[:100]
    return ""


def needs_venue_check(venue: str) -> bool:
    return bool(WORKSHOP.search(venue))


def venue_note(venue: str) -> str:
    note = f"Venue: {venue}."
    if needs_venue_check(venue):
        note += " **Check the venue:** it looks like a workshop or side event, which may not count as recognized."
    return note


def openalex_lookup(arxiv_id: str) -> tuple[Optional[int], str]:
    """Citation count and published venue for an arXiv paper, from OpenAlex (free, no key)."""
    key = arxiv_id.removeprefix("arxiv:")
    body = fetch(f"https://api.openalex.org/works/doi:10.48550/arXiv.{key}?select=cited_by_count,locations")
    if not body:
        return None, ""
    try:
        data = json.loads(body)
    except json.JSONDecodeError:
        return None, ""
    venue = ""
    for location in data.get("locations") or []:
        source = location.get("source") or {}
        if location.get("is_published") and source.get("type") in ("journal", "conference"):
            venue = source.get("display_name") or ""
            break
    return data.get("cited_by_count"), venue


def assess(cand: Candidate, lookup: Callable[[str], tuple[Optional[int], str]] = openalex_lookup) -> None:
    """Fill in venue, citations, and tier. Eligible means a venue or enough citations."""
    cand.citations, found = lookup(cand.id)
    cand.venue = venue_from_arxiv(cand.journal_ref, cand.comment) or found
    cand.tier = "eligible" if cand.venue or (cand.citations or 0) >= CITATION_BAR else "watch"


def age_months(key: str, now: Optional[datetime] = None) -> int:
    """Months since the arXiv month encoded in an id such as arxiv:2611.21084."""
    match = re.match(r"arxiv:(\d{2})(\d{2})\.", key)
    if not match:
        return 0
    now = now or datetime.now(timezone.utc)
    return (now.year - (2000 + int(match.group(1)))) * 12 + now.month - int(match.group(2))


def watch_ids(texts: Iterable[str], listed: set[str], now: Optional[datetime] = None) -> list[str]:
    """Preprints marked as watched in earlier scout issues that are not yet listed or promoted."""
    watched: set[str] = set()
    done: set[str] = set()
    for text in texts:
        watched |= set(WATCH_MARK.findall(text))
        done |= set(DONE_MARK.findall(text))
    return sorted(k for k in watched - done - listed if age_months(k, now) <= MAX_WATCH_MONTHS)


def recheck(ids: list[str], sleep: Callable[[float], None] = time.sleep,
            lookup: Callable[[str], tuple[Optional[int], str]] = openalex_lookup) -> list[Candidate]:
    """Look up watched preprints again and return those that now meet the bar."""
    promoted = []
    for i in range(0, len(ids), 25):
        if i:
            sleep(3)  # arXiv asks for one request every three seconds
        chunk = ids[i : i + 25]
        params = urllib.parse.urlencode(
            {"id_list": ",".join(k.removeprefix("arxiv:") for k in chunk), "max_results": len(chunk)}
        )
        body = fetch(f"https://export.arxiv.org/api/query?{params}")
        if not body:
            continue
        for cand in parse_arxiv(body.decode("utf-8", "replace")):
            assess(cand, lookup)
            if cand.tier == "eligible":
                promoted.append(cand)
    return promoted


# --------------------------------------------------------------------------
# Model filter


def build_messages(batch: list[Candidate]) -> list[dict]:
    lines = []
    for cand in batch:
        lines.append(
            f'id: {cand.id}\nkind: {cand.kind}\nsource: {cand.source}\ntitle: {cand.title}\n'
            f'text: {cand.summary[:1200]}\n'
        )
    return [
        {"role": "system", "content": RUBRIC},
        {"role": "user", "content": "Candidates:\n\n" + "\n".join(lines)},
    ]


def parse_verdicts(text: str) -> dict[str, tuple[bool, str]]:
    """Read the model's JSON, tolerating a code fence or chatter around it."""
    start, end = text.find("["), text.rfind("]")
    if start == -1 or end <= start:
        return {}
    try:
        items = json.loads(text[start : end + 1])
    except json.JSONDecodeError:
        return {}
    out = {}
    for item in items:
        if isinstance(item, dict) and "id" in item and isinstance(item.get("keep"), bool):
            out[str(item["id"])] = (item["keep"], str(item.get("reason", ""))[:200])
    return out


def chat(messages: list[dict], api_key: str, models: str) -> Optional[str]:
    """Return the text of the first answer from the comma-separated models, trying each in order."""
    names = [m.strip() for m in models.split(",") if m.strip()]
    for position, model in enumerate(names):
        payload = json.dumps({"model": model, "messages": messages, "temperature": 0}).encode()
        # With a fallback waiting, give up on a busy model sooner.
        pauses = (15, 45, 90) if len(names) == 1 or position == len(names) - 1 else (15,)
        body = fetch(
            API_URL,
            headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
            data=payload,
            timeout=120,
            retry_on=(429, 500, 502, 503, 504),
            pauses=pauses,
        )
        if not body:
            print(f"warning: {model} did not answer; {'trying the next model' if position < len(names) - 1 else 'no models left'}", file=sys.stderr)
            continue
        try:
            content = json.loads(body)["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError, json.JSONDecodeError):
            print(f"warning: unexpected response from {model}: {body[:300]!r}", file=sys.stderr)
            continue
        if position:
            print(f"note: answered by the fallback model {model}", file=sys.stderr)
        return content
    return None


def ask_model(batch: list[Candidate], token: str, model: str) -> Optional[dict[str, tuple[bool, str]]]:
    content = chat(build_messages(batch), token, model)
    if content is None:
        return None
    verdicts = parse_verdicts(content)
    if not verdicts:
        print(f"warning: no verdicts in the model's answer: {content[:300]!r}", file=sys.stderr)
    return verdicts


def filter_with_model(cands: list[Candidate], token: str, model: str, batch_size: int = 8) -> bool:
    """Set verdicts in place. Returns False if the model could not judge everything."""
    complete = True
    for i in range(0, len(cands), batch_size):
        batch = cands[i : i + batch_size]
        verdicts = ask_model(batch, token, model)
        if verdicts is None:
            complete = False
            continue
        by_key = {k.strip().lower(): v for k, v in verdicts.items()}
        for cand in batch:
            found = by_key.get(cand.id.strip().lower())
            if found is not None:
                cand.verdict, cand.reason = found
            else:
                print(f"warning: the model gave no verdict for {cand.id}", file=sys.stderr)
                complete = False
        time.sleep(MODEL_PAUSE)
    return complete


# --------------------------------------------------------------------------
# Report


def note_for(cand: Candidate) -> str:
    bits = []
    if cand.kind == "paper" and cand.tier == "eligible":
        if cand.venue:
            bits.append(venue_note(cand.venue))
        elif cand.citations:
            bits.append(f"{cand.citations} citations.")
    if cand.verdict and cand.reason:
        bits.append(f"Filter: {cand.reason}")
    return (" " + " ".join(bits)) if bits else ""


def render(cands: list[Candidate], filtered: bool, dropped: int, days: int, model: str,
           promoted: Optional[list[Candidate]] = None) -> str:
    keep = [c for c in cands if c.verdict is not False]
    watch = sorted((c for c in keep if c.kind == "paper" and c.tier == "watch"), key=lambda c: c.date, reverse=True)
    keep = [c for c in keep if c not in watch]
    lines = [
        f"Candidates from the last {days} days that are not already in the list, "
        f"reported by an earlier scout issue, or dropped by the filter.",
        "",
    ]
    if not filtered:
        lines += [
            "> The model filter was unavailable or incomplete, so some entries below are **unfiltered**. "
            "Expect noise.",
            "",
        ]
    else:
        lines += [f"Screened by `{model}`; {dropped} candidates were dropped.", ""]
    lines += [
        "Nothing here is verified. Open each link, check the claims against the source, and read "
        "`contributing.md` before proposing an entry. One resource per pull request.",
        "",
    ]
    if promoted:
        lines += [
            "### Now eligible",
            "",
            "Preprints from earlier scout issues that have since met the paper bar.",
            "",
        ]
        for cand in sorted(promoted, key=lambda c: c.date, reverse=True):
            detail = venue_note(cand.venue) if cand.venue else f"{cand.citations} citations."
            lines.append(f"- [{cand.title}]({cand.url}) - {cand.source}, {cand.date}. Now eligible. {detail} "
                         f"<!-- eligible {cand.id} -->")
        lines.append("")
    for kind, heading in (("paper", "Papers"), ("repo", "Repositories"), ("post", "Posts")):
        group = sorted((c for c in keep if c.kind == kind), key=lambda c: c.date, reverse=True)
        if not group:
            continue
        lines += [f"### {heading}", ""]
        for cand in group:
            lines.append(f"- [{cand.title}]({cand.url}) - {cand.source}, {cand.date}.{note_for(cand)}")
        lines.append("")
    if watch:
        lines += [
            "<details>",
            f"<summary>Watchlist: {len(watch)} preprints below the bar</summary>",
            "",
            f"In scope according to the filter, but with no venue and under {CITATION_BAR} citations. "
            "contributing.md asks for a clear reason to list preprints this young. Scout rechecks these "
            "every week and reports them again under \"Now eligible\" once one qualifies. `/draft all` skips them.",
            "",
        ]
        for cand in watch:
            note = f" Filter: {cand.reason}" if cand.verdict and cand.reason else ""
            lines.append(f"- [{cand.title}]({cand.url}) - {cand.source}, {cand.date}.{note} <!-- watch {cand.id} -->")
        lines += ["", "</details>", ""]
    return "\n".join(lines).rstrip() + "\n"


def issue_title(candidates: int, watchlist: int, today: str) -> str:
    parts = []
    if candidates or not watchlist:
        parts.append(f"{candidates} candidates")
    if watchlist:
        parts.append(f"{watchlist} on the watchlist")
    return f"Scout: {', '.join(parts)} ({today})"


def gather(days: int, token: str, known: set[str]) -> list[Candidate]:
    everything = from_arxiv(days) + from_github(days, token) + from_feeds(days)
    seen: set[str] = set()
    out = []
    for cand in everything:
        key = normalize(cand.url)
        if key in known or cand.id in known or key in seen:
            continue
        seen.add(key)
        out.append(cand)
    return out


def main(argv: Optional[Iterable[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--readme", default="README.md")
    parser.add_argument("--contributing", default="contributing.md")
    parser.add_argument("--out", default="scout-report.md")
    parser.add_argument("--days", type=int, default=10, help="how far back to look")
    parser.add_argument("--model", default=os.environ.get("SCOUT_MODEL") or DEFAULT_MODEL)
    parser.add_argument("--max-candidates", type=int, default=60, help="cap on candidates sent to the model")
    parser.add_argument("--no-model", action="store_true", help="skip the model filter")
    args = parser.parse_args(argv)

    token = os.environ.get("GITHUB_TOKEN", "")
    repo = os.environ.get("GITHUB_REPOSITORY", "")
    if not token:
        print("error: GITHUB_TOKEN is not set", file=sys.stderr)
        return 2

    with open(args.readme, encoding="utf-8") as f:
        readme = f.read()
    with open(args.contributing, encoding="utf-8") as f:
        contributing = f.read()
    listed = known_keys(readme, contributing)
    texts = scout_texts(repo, token) if repo else []
    known = listed | known_keys(*texts)

    cands = gather(args.days, token, known)
    cands.sort(key=lambda c: c.date, reverse=True)
    cands = cands[: args.max_candidates]

    filtered = False
    api_key = os.environ.get("SCOUT_API_KEY", "")
    if cands and not args.no_model:
        if api_key:
            filtered = filter_with_model(cands, api_key, args.model)
        else:
            print("warning: SCOUT_API_KEY is not set, so the model filter was skipped", file=sys.stderr)
    dropped = sum(1 for c in cands if c.verdict is False)
    kept = [c for c in cands if c.verdict is not False]

    for cand in kept:
        if cand.kind == "paper":
            assess(cand)
            time.sleep(0.2)
    promoted = recheck(watch_ids(texts, listed))
    watch = [c for c in kept if c.kind == "paper" and c.tier == "watch"]
    candidates = len(kept) - len(watch) + len(promoted)

    report = render(cands, filtered, dropped, args.days, args.model, promoted)
    with open(args.out, "w", encoding="utf-8") as f:
        f.write(report)
    print(f"{candidates} candidates, {len(watch)} on the watchlist, {len(promoted)} newly eligible, "
          f"{dropped} dropped, {len(cands)} considered")

    out = os.environ.get("GITHUB_OUTPUT")
    if out:
        today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        with open(out, "a", encoding="utf-8") as f:
            f.write(f"candidates={candidates}\nwatchlist={len(watch)}\n")
            f.write(f"open={'true' if candidates or watch else 'false'}\n")
            f.write(f"title={issue_title(candidates, len(watch), today)}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
