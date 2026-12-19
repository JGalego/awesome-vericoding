"""Offline tests for llms_txt.py. Run with: python3 -m unittest discover scripts"""

import re
import tempfile
import unittest
from pathlib import Path

from llms_txt import BLOB, ROOT, SITE, clean, full, gfm_anchor, index, primers, sections

README = """\
# Awesome Example [![Awesome](https://awesome.re/badge.svg)](https://awesome.re)

[![License](https://img.shields.io/badge/license-CC0-lightgrey)](LICENSE) ![Last commit](https://img.shields.io/github/last-commit/x/y)

<a href="https://example.com"><img src="media/logo.svg" align="right" width="130" alt="Logo"></a>

> Proof or it didn't ship.

<img src="media/diagram.svg" width="50%"/>

## Contents

- [🚀 Start Here](#-start-here)
- [📐 Classic](#-classic)
  - [📜 Foundations](#-foundations)
  - [✏️ Cheat Sheets](#-cheat-sheets)
- [Gone](#gone)

## 🚀 Start Here

> *Start with zero assumptions*

1. [First](https://first.example) - Read this first.
2. Then try it yourself.

## 📐 Classic

> *People write the proofs*

### 📜 Foundations

- [Hoare](https://hoare.example) - Triples. *CACM 1969*
- C
  - [Frama-C](https://frama-c.example) - Contracts for C, see [the guide](contributing.md) and [Start Here](#-start-here).

| Benchmark                      | Year | Size        |
| ------------------------------ | ---- | ----------- |
| [Bench](https://bench.example) | 2024 | 750 \\| 800 |

### ✏️ Cheat Sheets

- [Learn Dafny in Y Minutes](https://github.com/JGalego/awesome-vericoding/blob/main/primers/dafny.md) - Ghost lemmas and a frame.

```python
# Not a heading
| not | a | table |
<img src="kept.svg">
```

## Contributing

Read the [guidelines](contributing.md). <!-- a comment -->
"""

PRIMER = """\
---
name: Dafny
filename: learndafny.dfy
contributors:
    - ["JGalego"]
title: Learn Dafny in Y Minutes
---

[Dafny](https://dafny.org) checks every method.

```text
| a | b |
```
"""

# A link line in llms.txt, as https://llmstxt.org describes it.
LINK_LINE = re.compile(r"^- \[[^\]]+\]\(https?://[^)\s]+\)(?:: .+)?$")


class SectionTests(unittest.TestCase):
    def setUp(self):
        self.found, self.missing = sections(README)
        self.by_name = {section.name: section for section in self.found}

    def test_names_come_from_the_table_of_contents_without_emoji(self):
        self.assertEqual(
            [section.name for section in self.found],
            ["Start Here", "Classic", "Classic: Foundations", "Classic: Cheat Sheets", "Gone"],
        )

    def test_a_section_has_its_tagline_and_entry_count(self):
        self.assertEqual(self.by_name["Start Here"].note, "Start with zero assumptions (1 entry)")
        # A parent counts the entries of its subsections.
        self.assertEqual(self.by_name["Classic"].note, "People write the proofs (4 entries)")

    def test_entries_are_linked_list_items_and_table_rows_led_by_a_link(self):
        self.assertEqual(self.by_name["Classic: Foundations"].note, "3 entries")

    def test_anchors_match_the_site_even_when_an_emoji_leaves_a_mark(self):
        self.assertEqual(self.by_name["Start Here"].anchor, "#-start-here")
        self.assertEqual(self.by_name["Classic: Cheat Sheets"].anchor, "#\ufe0f-cheat-sheets")
        self.assertEqual(gfm_anchor("✏️ Cheat Sheets"), "\ufe0f-cheat-sheets")

    def test_an_entry_with_no_heading_is_reported(self):
        self.assertEqual(self.missing, ["Gone"])
        self.assertEqual(self.by_name["Gone"].anchor, "#gone")

    def test_explicit_anchors_win(self):
        found, missing = sections("## Contents\n\n- [Articles](#articles)\n\n## <a id=\"articles\"></a>📝 Articles\n\n"
                                  "* (Smith, 2024) [Paper](https://paper.example)\n")
        self.assertEqual(missing, [])
        self.assertEqual((found[0].anchor, found[0].note), ("#articles", "1 entry"))


class CleanTests(unittest.TestCase):
    def setUp(self):
        self.text = clean(README)

    def test_badges_images_html_and_comments_are_dropped(self):
        self.assertTrue(self.text.startswith("# Awesome Example\n\n> Proof or it didn't ship.\n"))
        for gone in ("shields.io", "awesome.re", "logo.svg", "diagram.svg", "<a ", "<!--"):
            self.assertNotIn(gone, self.text.replace("kept.svg", ""))

    def test_the_table_of_contents_is_dropped(self):
        self.assertNotIn("Contents", self.text)
        self.assertIn("## 🚀 Start Here", self.text)

    def test_relative_links_become_absolute(self):
        self.assertIn(f"[the guide]({BLOB}contributing.md)", self.text)
        self.assertIn(f"[Start Here]({SITE}#-start-here)", self.text)

    def test_tables_lose_their_padding_but_keep_escaped_pipes(self):
        self.assertIn("| Benchmark | Year | Size |\n| --- | --- | --- |\n| [Bench](https://bench.example) | 2024 | 750 \\| 800 |",
                      self.text)

    def test_code_blocks_are_left_alone(self):
        self.assertIn("```python\n# Not a heading\n| not | a | table |\n<img src=\"kept.svg\">\n```", self.text)

    def test_note_references_and_back_to_top_links(self):
        text = clean("## <a id=\"laws\"></a>Laws\n\n<small>[🔼 Back to top](#toc)</small>\n\n"
                     "* [Act](https://act.example): rules <sup>[1](#note-1)</sup>\n\n"
                     "1. <a id=\"note-1\"></a>Framework law.\n\n<div id=\"particles-js\"></div>\n")
        self.assertEqual(text, "## Laws\n\n* [Act](https://act.example): rules (note 1)\n\n1. Framework law.\n")

    def test_a_linked_picture_keeps_its_link(self):
        text = clean("[![Podcast](assets/podcast.png)](https://podcast.example)\n")
        self.assertEqual(text, "[Podcast](https://podcast.example)\n")


class OutputTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        folder = Path(self.tmp.name)
        (folder / "dafny.md").write_text(PRIMER, encoding="utf-8")
        (folder / "lean.md").write_text("[Lean](https://lean.example) proves things.\n", encoding="utf-8")
        self.primers = primers(README, folder)

    def tearDown(self):
        self.tmp.cleanup()

    def test_primers_take_their_title_and_the_readme_description(self):
        dafny, lean = self.primers
        self.assertEqual((dafny.title, dafny.description), ("Learn Dafny in Y Minutes", "Ghost lemmas and a frame."))
        self.assertTrue(dafny.body.startswith("[Dafny](https://dafny.org)"))
        self.assertEqual((lean.title, lean.description), ("lean primer", ""))

    def test_index_follows_the_llms_txt_format(self):
        text = index(sections(README)[0], self.primers)
        lines = text.splitlines()
        self.assertEqual(lines[0], "# Awesome Vericoding")
        self.assertTrue(lines[2].startswith("> "))
        headings = [line for line in lines if line.startswith("#")]
        self.assertEqual(headings[1:], ["## Full list", "## Sections", "## Primers", "## Optional"])
        # Below the first H2, every non-empty line is a heading or a link.
        body = lines[lines.index("## Full list"):]
        for line in body:
            if line and not line.startswith("## "):
                self.assertRegex(line, LINK_LINE)
        self.assertIn("- [Classic: Cheat Sheets](https://jgalego.github.io/awesome-vericoding/#%EF%B8%8F-cheat-sheets)", text)
        self.assertIn("- [Learn Dafny in Y Minutes](https://raw.githubusercontent.com/JGalego/awesome-vericoding/main/"
                      "primers/dafny.md): Ghost lemmas and a frame\n", text)

    def test_full_text_ends_with_each_primer_under_its_own_title(self):
        text = full(README, self.primers)
        self.assertTrue(text.startswith("# Awesome Example\n\nThis is the whole of Awesome Vericoding"))
        self.assertIn(f"# Learn Dafny in Y Minutes\n\nSource: {BLOB}primers/dafny.md\n\n[Dafny]", text)
        # Primers are copied as they are, front matter aside.
        self.assertIn("```text\n| a | b |\n```", text)
        self.assertNotIn("filename:", text)


class ReadmeTests(unittest.TestCase):
    """The real README, so a change that breaks the index fails here rather than on the site."""

    def test_every_table_of_contents_entry_has_a_heading(self):
        found, missing = sections((ROOT / "README.md").read_text(encoding="utf-8"))
        self.assertEqual(missing, [])
        self.assertGreater(len(found), 10)

    def test_every_primer_is_described_in_the_readme(self):
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        for primer in primers(readme, ROOT / "primers"):
            self.assertTrue(primer.description, f"{primer.file} has no entry in the README")


if __name__ == "__main__":
    unittest.main()
