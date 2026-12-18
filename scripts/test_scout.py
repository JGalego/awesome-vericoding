"""Offline tests for scout.py. Run with: python3 -m unittest discover scripts"""

import unittest

from datetime import datetime, timezone

from scout import (
    Candidate,
    age_months,
    assess,
    issue_title,
    needs_venue_check,
    known_keys,
    normalize,
    parse_arxiv,
    parse_feed,
    parse_verdicts,
    recheck,
    render,
    venue_from_arxiv,
    watch_ids,
)

ARXIV = """<?xml version="1.0"?>
<feed xmlns="http://www.w3.org/2005/Atom" xmlns:arxiv="http://arxiv.org/schemas/atom">
  <entry>
    <id>http://arxiv.org/abs/2610.01234v2</id>
    <arxiv:comment>Accepted at CPP 2027. 12 pages</arxiv:comment>
    <arxiv:journal_ref>Proc. ACM 1 (2026)</arxiv:journal_ref>
    <published>2026-10-20T10:00:00Z</published>
    <title>A  Verified
      Thing</title>
    <summary>We write  proofs.</summary>
  </entry>
  <entry><id>http://example.com/not-arxiv</id><title>x</title></entry>
</feed>"""

RSS = """<?xml version="1.0"?>
<rss version="2.0"><channel>
  <item><title>Post</title><link>https://blog.example/p</link>
  <pubDate>Mon, 02 Nov 2026 09:00:00 +0000</pubDate>
  <description>&lt;p&gt;Hello &lt;b&gt;proof&lt;/b&gt;&lt;/p&gt;</description></item>
</channel></rss>"""

ATOM_FEED = """<?xml version="1.0"?>
<feed xmlns="http://www.w3.org/2005/Atom">
  <entry><title>Entry</title><link href="https://blog.example/e"/>
  <updated>2026-11-03T08:00:00Z</updated><summary>Body</summary></entry>
</feed>"""


class NormalizeTests(unittest.TestCase):
    def test_arxiv_spellings_match(self):
        keys = {normalize(u) for u in (
            "https://arxiv.org/abs/2605.01660",
            "https://arxiv.org/pdf/2605.01660v3",
            "http://arxiv.org/abs/2605.01660v1",
        )}
        self.assertEqual(keys, {"arxiv:2605.01660"})

    def test_github_and_doi(self):
        self.assertEqual(normalize("https://github.com/Acme/Tool.git"), "github:acme/tool")
        self.assertEqual(normalize("https://github.com/acme/tool/tree/main"), "github:acme/tool")
        self.assertEqual(normalize("https://doi.org/10.1145/ABC"), "doi:10.1145/abc")
        self.assertEqual(normalize("https://www.Example.com/a/"), "example.com/a")

    def test_known_keys_reads_markdown_and_bare_urls(self):
        keys = known_keys("- [P](https://arxiv.org/abs/2601.00001) - x. See https://github.com/a/b.")
        self.assertEqual(keys, {"arxiv:2601.00001", "github:a/b"})


class ParseTests(unittest.TestCase):
    def test_arxiv_entries(self):
        cands = parse_arxiv(ARXIV)
        self.assertEqual(len(cands), 1)
        self.assertEqual(cands[0].id, "arxiv:2610.01234")
        self.assertEqual(cands[0].title, "A Verified Thing")
        self.assertEqual(cands[0].summary, "We write proofs.")
        self.assertEqual(cands[0].url, "https://arxiv.org/abs/2610.01234")
        self.assertEqual(cands[0].date, "2026-10-20")
        self.assertEqual(cands[0].comment, "Accepted at CPP 2027. 12 pages")
        self.assertEqual(cands[0].journal_ref, "Proc. ACM 1 (2026)")

    def test_rss_and_atom(self):
        rss = parse_feed(RSS, "Blog")[0]
        self.assertEqual((rss.url, rss.date, rss.summary), ("https://blog.example/p", "2026-11-02", "Hello proof"))
        atom = parse_feed(ATOM_FEED, "Blog")[0]
        self.assertEqual((atom.url, atom.date), ("https://blog.example/e", "2026-11-03"))

    def test_bad_xml_is_empty(self):
        self.assertEqual(parse_arxiv("<not xml"), [])
        self.assertEqual(parse_feed("<not xml", "x"), [])


class VerdictTests(unittest.TestCase):
    def test_fenced_json(self):
        text = 'Sure!\n```json\n[{"id": "a", "keep": true, "reason": "has code"}, {"id": "b", "keep": false}]\n```'
        self.assertEqual(parse_verdicts(text), {"a": (True, "has code"), "b": (False, "")})

    def test_garbage_and_bad_types(self):
        self.assertEqual(parse_verdicts("no json"), {})
        self.assertEqual(parse_verdicts("[not json]"), {})
        self.assertEqual(parse_verdicts('[{"id": "a", "keep": "yes"}]'), {})


class RenderTests(unittest.TestCase):
    def test_groups_and_drops(self):
        cands = [
            Candidate("p", "Paper", "https://arxiv.org/abs/1", "paper", "s", "2026-11-01", "arXiv", True, "has code"),
            Candidate("q", "Slop", "https://x.example/q", "post", "s", "2026-11-02", "Blog", False, "filler"),
        ]
        out = render(cands, True, 1, 10, "m")
        self.assertIn("### Papers", out)
        self.assertIn("[Paper](https://arxiv.org/abs/1)", out)
        self.assertNotIn("Slop", out)
        self.assertNotIn("unfiltered", out)

    def test_unfiltered_warning(self):
        cands = [Candidate("p", "Paper", "https://arxiv.org/abs/1", "paper", "s", "2026-11-01", "arXiv")]
        self.assertIn("unfiltered", render(cands, False, 0, 10, "m"))



def lookup_with(citations, venue=""):
    return lambda _id: (citations, venue)


class BarTests(unittest.TestCase):
    def paper(self, **kw):
        return Candidate("arxiv:2611.00001", "P", "https://arxiv.org/abs/2611.00001", "paper", "s", "2026-11-01", "arXiv", **kw)

    def test_venue_from_the_comment_or_journal_ref(self):
        self.assertEqual(venue_from_arxiv("", "Accepted at NeurIPS 2026. 24 pages, 9 figures"), "Accepted at NeurIPS 2026")
        self.assertEqual(venue_from_arxiv("", "Technical report; to appear in POPL 2027; 30 pages"), "to appear in POPL 2027")
        self.assertEqual(venue_from_arxiv("OOPSLA 2025", "x"), "OOPSLA 2025")
        self.assertEqual(venue_from_arxiv("", "Under review, 14 pages"), "")
        self.assertEqual(venue_from_arxiv("", ""), "")

    def test_assess_tiers(self):
        cand = self.paper(comment="Accepted at CPP 2027")
        assess(cand, lookup_with(0))
        self.assertEqual((cand.tier, cand.venue), ("eligible", "Accepted at CPP 2027"))
        cand = self.paper()
        assess(cand, lookup_with(2))
        self.assertEqual(cand.tier, "watch")
        cand = self.paper()
        assess(cand, lookup_with(25))
        self.assertEqual(cand.tier, "eligible")
        cand = self.paper()
        assess(cand, lookup_with(0, "Proceedings of the ACM on Programming Languages"))
        self.assertEqual(cand.tier, "eligible")
        cand = self.paper()
        assess(cand, lookup_with(None))  # OpenAlex unreachable or unknown
        self.assertEqual(cand.tier, "watch")

    def test_age_months(self):
        now = datetime(2026, 12, 18, tzinfo=timezone.utc)
        self.assertEqual(age_months("arxiv:2611.21084", now), 1)
        self.assertEqual(age_months("arxiv:2506.00001", now), 18)
        self.assertEqual(age_months("github:a/b", now), 0)

    def test_watch_ids(self):
        now = datetime(2026, 12, 18, tzinfo=timezone.utc)
        texts = [
            "- [A](https://arxiv.org/abs/2611.00001) <!-- watch arxiv:2611.00001 -->\n"
            "<!-- watch arxiv:2611.00002 --> <!--watch arxiv:2611.00003-->\n<!-- watch arxiv:2401.00004 -->",
            "<!-- eligible arxiv:2611.00002 -->",
        ]
        self.assertEqual(watch_ids(texts, {"arxiv:2611.00003"}, now), ["arxiv:2611.00001"])

    def test_recheck_returns_only_papers_that_now_qualify(self):
        from unittest import mock
        import scout
        feed = ARXIV.replace("2610.01234v2", "2611.00001v1").replace("A  Verified", "A Verified")
        with mock.patch.object(scout, "fetch", return_value=feed.encode()):
            promoted = recheck(["arxiv:2611.00001"], sleep=lambda _s: None, lookup=lookup_with(0))
        self.assertEqual([c.id for c in promoted], ["arxiv:2611.00001"])  # the comment says accepted
        plain = feed.replace("Accepted at CPP 2027", "Under review").replace("Proc. ACM 1 (2026)", "")
        with mock.patch.object(scout, "fetch", return_value=plain.encode()):
            self.assertEqual(recheck(["arxiv:2611.00001"], sleep=lambda _s: None, lookup=lookup_with(3)), [])

    def test_render_watchlist_and_promoted(self):
        watch = self.paper(verdict=True, reason="in scope", tier="watch")
        ok = Candidate("arxiv:2611.00002", "Listed", "https://arxiv.org/abs/2611.00002", "paper", "s", "2026-11-02",
                       "arXiv", True, "in scope", venue="NeurIPS 2026", tier="eligible")
        promoted = Candidate("arxiv:2601.00003", "Later", "https://arxiv.org/abs/2601.00003", "paper", "s", "2026-01-02",
                             "arXiv", venue="CPP 2027", tier="eligible")
        out = render([watch, ok], True, 0, 10, "m", [promoted])
        self.assertIn("### Now eligible", out)
        self.assertIn("<!-- eligible arxiv:2601.00003 -->", out)
        self.assertIn("Venue: NeurIPS 2026.", out)
        details = out[out.index("<details>"):]
        self.assertIn("<!-- watch arxiv:2611.00001 -->", details)
        self.assertNotIn("Listed", details)
        self.assertIn("Watchlist: 1 preprints below the bar", details)
        self.assertNotIn("<details>", render([ok], True, 0, 10, "m"))

    def test_workshop_venues_are_flagged_for_review(self):
        for venue in ("Accepted at LLM4Code 2027 (co-located with ICSE 2027)", "FMAS Workshop 2026",
                      "to appear in the Poster Track", "Proceedings in conjunction with CAV"):
            self.assertTrue(needs_venue_check(venue), venue)
        for venue in ("Accepted at NeurIPS 2026", "OOPSLA 2025", "Proceedings of the ACM on Programming Languages"):
            self.assertFalse(needs_venue_check(venue), venue)
        flagged = Candidate("arxiv:2612.29125", "W", "https://arxiv.org/abs/2612.29125", "paper", "s", "2026-12-17",
                            "arXiv", venue="Accepted at LLM4Code 2027 (co-located with ICSE 2027)", tier="eligible")
        plain = Candidate("arxiv:2611.00002", "N", "https://arxiv.org/abs/2611.00002", "paper", "s", "2026-11-02",
                          "arXiv", venue="NeurIPS 2026", tier="eligible")
        out = render([flagged, plain], True, 0, 10, "m", [flagged])
        self.assertEqual(out.count("Check the venue"), 2)  # once under Papers, once under Now eligible
        self.assertEqual(sum("Check the venue" in line and "NeurIPS" in line for line in out.splitlines()), 0)

    def test_issue_title(self):
        self.assertEqual(issue_title(3, 0, "2026-12-21"), "Scout: 3 candidates (2026-12-21)")
        self.assertEqual(issue_title(0, 4, "2026-12-21"), "Scout: 4 on the watchlist (2026-12-21)")
        self.assertEqual(issue_title(2, 4, "2026-12-21"), "Scout: 2 candidates, 4 on the watchlist (2026-12-21)")


class ChatFallbackTests(unittest.TestCase):
    def setUp(self):
        import scout
        self.scout = scout
        self.calls = []

    def _fake(self, answers):
        def fake(url, headers=None, data=None, timeout=30, retry_on=(), pauses=()):
            import json as _json
            model = _json.loads(data)["model"]
            self.calls.append((model, pauses))
            answer = answers[model]
            if answer is None:
                return None
            return _json.dumps({"choices": [{"message": {"content": answer}}]}).encode()
        return fake

    def test_falls_back_when_the_first_model_is_busy(self):
        from unittest import mock
        with mock.patch.object(self.scout, "fetch", self._fake({"a": None, "b": "hello"})):
            self.assertEqual(self.scout.chat([], "k", "a, b"), "hello")
        self.assertEqual([m for m, _ in self.calls], ["a", "b"])
        # The first model gets a short wait because a fallback is available.
        self.assertEqual(self.calls[0][1], (15,))
        self.assertEqual(self.calls[1][1], (15, 45, 90))

    def test_stops_at_the_first_answer(self):
        from unittest import mock
        with mock.patch.object(self.scout, "fetch", self._fake({"a": "hi", "b": "no"})):
            self.assertEqual(self.scout.chat([], "k", "a,b"), "hi")
        self.assertEqual([m for m, _ in self.calls], ["a"])

    def test_none_when_every_model_fails(self):
        from unittest import mock
        with mock.patch.object(self.scout, "fetch", self._fake({"a": None, "b": None})):
            self.assertIsNone(self.scout.chat([], "k", "a,b"))
        with mock.patch.object(self.scout, "fetch", self._fake({"a": None})):
            self.assertIsNone(self.scout.chat([], "k", "a"))
        self.assertEqual(self.calls[-1][1], (15, 45, 90))

if __name__ == "__main__":
    unittest.main()
