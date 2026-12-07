# SPDX-License-Identifier: MIT
"""The proposals job posted on 2026-12-07 that every proposal.md was empty. The
context took the line after `## Why`, which is blank in every proposal, listed
parked repos, and listed ratatoskr twice. These tests pin the replacement."""
import os
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import proposals_context as pc  # noqa: E402


def proposal(why_body, title="# Change: x"):
    return f"{title}\n\n## Why\n\n{why_body}\n\n## What Changes\n\n- iets\n"


class TestWhy(unittest.TestCase):
    def test_blank_line_after_heading_is_not_the_why(self):
        # Exactly the 2026-12-07 shape: heading, blank line, text.
        self.assertEqual(pc.why(proposal("Mark wil X.\nOok Y.")), "Mark wil X. Ook Y.")

    def test_stops_at_next_heading(self):
        self.assertNotIn("iets", pc.why(proposal("Reden genoeg hier.")))

    def test_html_comment_dropped(self):
        self.assertEqual(pc.why(proposal("<!-- template -->")), "")

    def test_no_why_heading(self):
        self.assertEqual(pc.why("# Change\n\n## What\n\ntekst\n"), "")

    def test_heading_case_and_level(self):
        self.assertEqual(pc.why("### WHY\nEen echte reden, lang genoeg.\n"),
                         "Een echte reden, lang genoeg.")


class TestSoort(unittest.TestCase):
    def test_placeholders_are_empty(self):
        for w in ("", "TODO", "TBD.", "...", "<describe the problem>",
                  "[1-2 sentences on the problem or opportunity]", "kort"):
            self.assertEqual(pc.soort(w), "leeg", w)

    def test_withdrawn(self):
        self.assertEqual(pc.soort("This change is withdrawn. Nothing is built."),
                         "ingetrokken")

    def test_real_why_is_open(self):
        self.assertEqual(pc.soort("Mark, 2026-11-15: jarvis moet notificaties sturen."),
                         "open")


def git(*a):
    subprocess.run(["git", *a], check=True, capture_output=True)


class TestVerzamel(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = self.tmp.name

    def tearDown(self):
        self.tmp.cleanup()

    def zet(self, repo, change, why_body):
        d = os.path.join(self.root, repo, "openspec", "changes", change)
        os.makedirs(d)
        with open(os.path.join(d, "proposal.md"), "w") as f:
            f.write(proposal(why_body))

    def test_parked_and_archived_skipped(self):
        self.zet("crible", "a", "Een echte reden voor crible.")
        self.zet("oudje", "b", "Een echte reden voor oudje.")
        self.zet("jarvis", "c", "Een echte reden voor jarvis.")
        repos, over = pc.verzamel(self.root, {"oudje"})
        self.assertEqual(list(repos), ["jarvis"])
        self.assertEqual(over, ["crible", "oudje"])

    def test_gh_unreachable_still_skips_fixed_list(self):
        self.zet("Ops_to_Biz", "a", "Een echte reden, lang genoeg.")
        repos, over = pc.verzamel(self.root, None)
        self.assertEqual(repos, {})
        self.assertEqual(over, ["Ops_to_Biz"])

    def test_archive_folder_not_open(self):
        self.zet("jarvis", "archive", "Geen change maar de archiefmap.")
        d = os.path.join(self.root, "jarvis", "openspec", "changes", "archive", "2026-x")
        os.makedirs(d)
        with open(os.path.join(d, "proposal.md"), "w") as f:
            f.write(proposal("Gearchiveerd, hoort niet in de lijst."))
        repos, _ = pc.verzamel(self.root, set())
        self.assertEqual([c for c, _, _ in repos["jarvis"]], ["archive"])

    def test_worktree_of_same_repo_counted_once(self):
        main = os.path.join(self.root, "ratatoskr")
        self.zet("ratatoskr", "odin-mails-mark", "Mark wil dat odin kan mailen.")
        git("-C", main, "init", "-q", "-b", "main")
        git("-C", main, "-c", "user.name=t", "-c", "user.email=t@t", "add", ".")
        git("-C", main, "-c", "user.name=t", "-c", "user.email=t@t",
            "commit", "-qm", "x")
        git("-C", main, "worktree", "add", "-q", "--detach",
            os.path.join(self.root, "ratatoskr-listener"))
        repos, _ = pc.verzamel(self.root, set())
        self.assertEqual(list(repos), ["ratatoskr"])
        self.assertEqual(len(repos["ratatoskr"]), 1)


class TestRender(unittest.TestCase):
    def test_notes_before_list_and_exclusions_named(self):
        repos = {"jarvis": [("a", "Echte reden " * 30, "open"),
                            ("b", "", "leeg")],
                 "wordsworth": [("c", "This change is withdrawn.", "ingetrokken")]}
        uit = pc.render(repos, ["crible"])
        kop, _, lijst = uit.partition("\n\n")
        self.assertIn("1 open proposals", kop)
        self.assertIn("crible", kop)
        self.assertIn("jarvis/b", kop)
        self.assertIn("wordsworth/c", kop)
        self.assertIn("== jarvis ==", lijst)
        self.assertNotIn("wordsworth", lijst)
        self.assertTrue(all(len(r) <= pc.WHY_MAX + 10 for r in lijst.splitlines()))

    def test_nothing_open_says_so(self):
        self.assertIn("(geen open proposals)", pc.render({}, []))

    def test_gh_down_is_visible(self):
        self.assertIn("gh onbereikbaar", pc.render({}, [], archief_bekend=False))


if __name__ == "__main__":
    unittest.main()
