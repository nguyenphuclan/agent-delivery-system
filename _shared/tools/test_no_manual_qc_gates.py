"""Gates for the test-as-if-there-is-no-QC process.

do-ticket/no-manual-qc.md (case sources, blind tester), _shared/po-questions-protocol.md (po_comment,
REQUIRED questions), _shared/bug-ledger-protocol.md (bug-log). Each test pairs a pass with a refuse
that differs in one input, so a gate that always passes or always blocks is caught.
"""
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import check_artifacts as ca  # noqa: E402


def _write(text: str, name: str = "f.md") -> Path:
    d = Path(tempfile.mkdtemp())
    p = d / name
    p.write_text(text, encoding="utf-8")
    return p


def _sources(rows: dict[str, str]) -> str:
    body = "\n".join(f"| {k} | {v} |" for k, v in rows.items())
    return f"# Test cases\n\n## Case sources\n| Source | Verdict |\n|---|---|\n{body}\n\n## Other\n"


ALL_COVERED = {f"CS-{i}": f"covered → TC-{i:02d}" for i in range(1, 13)}


class CaseSourcesTests(unittest.TestCase):
    def test_all_answered_passes(self):
        ok, ev = ca.case_sources_answered(_write(_sources(ALL_COVERED)))
        self.assertTrue(ok, ev)

    def test_one_missing_row_blocks(self):
        rows = dict(ALL_COVERED)
        del rows["CS-8"]
        ok, ev = ca.case_sources_answered(_write(_sources(rows)))
        self.assertFalse(ok)
        self.assertIn("CS-8: no row", ev)

    def test_covered_without_a_case_id_blocks(self):
        rows = dict(ALL_COVERED, **{"CS-4": "covered by the unit tests"})
        ok, ev = ca.case_sources_answered(_write(_sources(rows)))
        self.assertFalse(ok)
        self.assertIn("CS-4", ev)

    def test_na_needs_a_real_reason(self):
        good = dict(ALL_COVERED, **{"CS-8": "n/a — no message queue or retry in this change"})
        bad = dict(ALL_COVERED, **{"CS-8": "n/a — none"})
        self.assertTrue(ca.case_sources_answered(_write(_sources(good)))[0])
        self.assertFalse(ca.case_sources_answered(_write(_sources(bad)))[0])

    def test_no_section_blocks(self):
        ok, ev = ca.case_sources_answered(_write("# Test cases\n\n## Variant matrix\n"))
        self.assertFalse(ok)
        self.assertIn("Case sources", ev)


class BlindCasesTests(unittest.TestCase):
    BOTH = ("## Pass 1 — 2026-12-15\nBlind cases: 20. Missing cases added: 3 (TC-31..33).\n"
            "## Pass 2 — 2026-12-16\nBlind cases: 12. Missing cases added: 0.\n")

    def test_both_passes_pass(self):
        ok, ev = ca.blind_cases_recorded(_write(self.BOTH), "crud-feature")
        self.assertTrue(ok, ev)
        self.assertIn("+3", ev)

    def test_missing_pass_2_blocks(self):
        ok, ev = ca.blind_cases_recorded(_write(self.BOTH.split("## Pass 2")[0]), "crud-feature")
        self.assertFalse(ok)
        self.assertIn("Pass 2", ev)

    def test_pass_without_added_line_blocks(self):
        text = self.BOTH.replace("Missing cases added: 0.", "Looked fine.")
        self.assertFalse(ca.blind_cases_recorded(_write(text), "crud-feature")[0])

    def test_small_fix_needs_only_pass_2(self):
        only2 = "## Pass 2 — 2026-12-16\nMissing cases added: 1 (TC-09).\n"
        self.assertTrue(ca.blind_cases_recorded(_write(only2), "bugfix-small")[0])
        self.assertFalse(ca.blind_cases_recorded(_write(only2), "crud-feature")[0])


class BugLogTests(unittest.TestCase):
    HEAD = ("| Id | Date | Ticket | Found by | Env | What went wrong (one line, product words) | Caught by our tests? "
            "| Why missed | Lesson |\n|---|---|---|---|---|---|---|---|---|\n")

    def test_no_bugs_line_passes(self):
        self.assertTrue(ca.bug_log_filled(_write("No bugs found by tests on 2026-12-15.\n"))[0])

    def test_empty_file_text_blocks(self):
        self.assertFalse(ca.bug_log_filled(_write("Nothing to say.\n"))[0])

    def test_rows_with_ledger_ids_pass(self):
        text = self.HEAD + ("| BUG-20261215-1 | 2026-12-15 | PROJ-1 | agent-local | local | x | yes — TC-12 | — | — |\n"
                            "| BUG-20261216-1 | 2026-12-16 | PROJ-1 | owner-test | TEST | y | no — escaped | no-case | pending |\n")
        ok, ev = ca.bug_log_filled(_write(text))
        self.assertTrue(ok, ev)
        self.assertIn("1 escaped", ev)

    def test_row_without_ledger_id_blocks(self):
        text = self.HEAD + "| bug 1 | 2026-12-15 | PROJ-1 | agent-local | local | x | yes — TC-12 | — | — |\n"
        self.assertFalse(ca.bug_log_filled(_write(text))[0])


def _ctx(yaml_text: str) -> Path:
    return _write(yaml_text, "ticket-context.yaml")


class PoCommentTests(unittest.TestCase):
    POSTED = ("po_comment:\n  id: '501234'\n  status: posted\n  items:\n"
              "    - {id: Q4, group: Q, required: true, status: open}\n"
              "    - {id: P1, group: P, status: open}\n")

    def test_posted_passes(self):
        ok, ev = ca.po_comment_recorded(_ctx(self.POSTED))
        self.assertTrue(ok, ev)
        self.assertIn("1 Q", ev)

    def test_missing_po_comment_blocks(self):
        self.assertFalse(ca.po_comment_recorded(_ctx("ticket_id: PROJ-1\n"))[0])

    def test_posted_without_id_blocks(self):
        self.assertFalse(ca.po_comment_recorded(_ctx(self.POSTED.replace("  id: '501234'\n", "")))[0])

    def test_none_needed_needs_a_reason(self):
        good = "po_comment: {status: none-needed, reason: code and ticket answer every point}\n"
        bad = "po_comment: {status: none-needed, reason: ok}\n"
        self.assertTrue(ca.po_comment_recorded(_ctx(good))[0])
        self.assertFalse(ca.po_comment_recorded(_ctx(bad))[0])

    def test_in_spec_with_proposals_passes(self):
        ok, ev = ca.po_comment_recorded(_ctx("po_comment:\n  status: in-spec\n  items:\n"
                                             "    - {id: P1, group: P, status: open}\n"))
        self.assertTrue(ok, ev)

    def test_in_spec_with_a_question_blocks(self):
        ok, ev = ca.po_comment_recorded(_ctx("po_comment:\n  status: in-spec\n  items:\n"
                                             "    - {id: Q4, group: Q, status: open}\n"))
        self.assertFalse(ok)
        self.assertIn("own tagged comment", ev)

    def test_in_spec_with_no_items_blocks(self):
        self.assertFalse(ca.po_comment_recorded(_ctx("po_comment: {status: in-spec, items: []}\n"))[0])

    def test_open_required_question_blocks(self):
        ok, ev = ca.po_required_closed(_ctx(self.POSTED))
        self.assertFalse(ok)
        self.assertIn("Q4", ev)

    def test_answered_required_question_passes(self):
        answered = self.POSTED.replace("required: true, status: open", "required: true, status: answered")
        self.assertTrue(ca.po_required_closed(_ctx(answered))[0])

    def test_open_normal_question_does_not_block(self):
        normal = self.POSTED.replace("required: true, ", "")
        self.assertTrue(ca.po_required_closed(_ctx(normal))[0])


class ConfigSwitchTests(unittest.TestCase):
    """The gates follow projects.<active>.manual_qc and .po; a project with QC is not blocked."""

    def setUp(self):
        self._orig = ca.PROJECTS_YAML

    def tearDown(self):
        ca.PROJECTS_YAML = self._orig

    def _cfg(self, body: str):
        ca.PROJECTS_YAML = _write("active: p\nprojects:\n  p:\n" + body, "projects.yaml")

    def test_manual_qc_none_turns_gates_on(self):
        self._cfg("    manual_qc: none\n")
        self.assertTrue(ca.manual_qc_none())

    def test_project_with_qc_waives(self):
        self._cfg("    jira_prefix: P\n")
        self.assertFalse(ca.manual_qc_none())

    def test_po_configured(self):
        self._cfg("    po:\n      default:\n        - {name: Product Owner, account_id: x}\n")
        self.assertTrue(ca.po_configured())
        self._cfg("    jira_prefix: P\n")
        self.assertFalse(ca.po_configured())


if __name__ == "__main__":
    unittest.main()
