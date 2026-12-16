"""trial_metrics: usage is counted once per API message, owner prompts exclude tool results and meta rows."""
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import trial_metrics as tm  # noqa: E402


def _log(rows, sub_rows=None):
    d = Path(tempfile.mkdtemp())
    p = d / "s1.jsonl"
    p.write_text("\n".join(json.dumps(r) for r in rows), encoding="utf-8")
    if sub_rows is not None:
        (d / "s1" / "subagents").mkdir(parents=True)
        (d / "s1" / "subagents" / "a.jsonl").write_text("\n".join(json.dumps(r) for r in sub_rows), encoding="utf-8")
    return p


U = {"input_tokens": 10, "cache_creation_input_tokens": 100, "cache_read_input_tokens": 1000, "output_tokens": 5}
ROWS = [
    {"type": "user", "timestamp": "2026-12-15T07:00:00Z", "message": {"content": "/other-pipeline X"}},
    {"type": "assistant", "timestamp": "2026-12-15T07:00:05Z", "message": {"id": "m1", "usage": U, "content": [{"type": "thinking"}]}},
    {"type": "assistant", "timestamp": "2026-12-15T07:00:06Z", "message": {"id": "m1", "usage": U, "content": [{"type": "tool_use", "name": "Skill", "input": {"skill": "spec-review"}}]}},
    {"type": "user", "timestamp": "2026-12-15T07:00:07Z", "message": {"content": [{"type": "tool_result", "content": "ok"}]}},
    {"type": "user", "isMeta": True, "timestamp": "2026-12-15T07:00:08Z", "message": {"content": "injected"}},
    {"type": "assistant", "timestamp": "2026-12-15T07:30:00Z", "message": {"id": "m2", "usage": U, "content": [{"type": "tool_use", "name": "AskUserQuestion", "input": {}}]}},
    {"type": "user", "timestamp": "2026-12-15T07:31:00Z", "message": {"content": "note: A0 asked for a submodule"}},
]


class TrialMetricsTests(unittest.TestCase):
    def test_usage_counted_once_per_message(self):
        u = tm.usage(ROWS)
        self.assertEqual(u["api_calls"], 2)
        self.assertEqual(u["cache_read_input_tokens"], 2000)

    def test_owner_prompts_skip_tool_results_and_meta(self):
        p = tm.owner_prompts(ROWS)
        self.assertEqual(p, ["/other-pipeline X", "note: A0 asked for a submodule"])

    def test_wait_gap_is_not_active_time(self):
        t = tm.times(ROWS, 10)
        self.assertEqual(t["waits"], 1)
        self.assertLess(t["active_min"], 2)
        self.assertGreater(t["wall_min"], 30)

    def test_measure_reads_subagents_and_notes(self):
        m = tm.measure(_log(ROWS, sub_rows=[{"type": "assistant", "message": {"id": "s1", "usage": U, "content": []}}]))
        self.assertEqual(m["subagent_logs"], 1)
        self.assertEqual(m["tokens_subagents"]["api_calls"], 1)
        self.assertEqual(m["agent_questions"], 1)
        self.assertEqual(m["skills"], ["spec-review"])
        self.assertEqual(len(m["notes"]), 1)

    def test_owner_prompt_after_a_system_reminder_is_counted(self):
        rows = [{"type": "user", "timestamp": "2026-12-15T07:00:00Z", "message": {"content":
                 "<system-reminder>linked sessions</system-reminder>\n\nRun TICKET-1 with pipeline B"}}]
        self.assertEqual(tm.owner_prompts(rows), ["Run TICKET-1 with pipeline B"])

    def test_slash_command_is_an_owner_prompt(self):
        rows = [{"type": "user", "timestamp": "2026-12-15T07:00:00Z", "message": {"content":
                 "<command-message>x</command-message>\n<command-name>/other-pipeline</command-name>\n"
                 "<command-args>TICKET-1</command-args>"}}]
        self.assertEqual(tm.owner_prompts(rows), ["/other-pipeline TICKET-1"])

    def test_human_touches_kinds_and_wait(self):
        rows = [
            {"type": "user", "timestamp": "2026-12-15T07:00:00Z", "message": {"content": "/pipeline-b TICKET-1"}},
            {"type": "assistant", "timestamp": "2026-12-15T07:10:00Z", "message": {"id": "a", "content": [
                {"type": "tool_use", "id": "q1", "name": "AskUserQuestion",
                 "input": {"questions": [{"question": "Post the PO comment?"}]}}]}},
            {"type": "user", "timestamp": "2026-12-15T07:25:00Z", "message": {"content": [
                {"type": "tool_result", "tool_use_id": "q1", "content": "answered"}]}},
            {"type": "user", "timestamp": "2026-12-15T07:26:00Z", "message": {"content": [
                {"type": "tool_result", "tool_use_id": "z", "is_error": True,
                 "content": "The user doesn't want to proceed with this tool use."}]}},
            {"type": "user", "isMeta": True, "timestamp": "2026-12-16T06:00:00Z", "message": {"content":
                "Another Claude session sent a message:\n<cross-session-message from-name=\"root\">resume now"
                "</cross-session-message>"}},
            {"type": "user", "isMeta": True, "timestamp": "2026-12-16T06:10:00Z", "message": {"content":
                "Another Claude session sent a message:\n<agent-message from=\"a1\">[Subagent hand-back] done"}},
            {"type": "user", "timestamp": "2026-12-16T06:20:00Z", "message": {"content": "note: slow"}},
            {"type": "user", "timestamp": "2026-12-16T06:30:00Z", "message": {"content": "use the other key"}},
            {"type": "user", "timestamp": "2026-12-16T06:40:00Z", "message": {"content": "/pipeline-b TICKET-1"}},
        ]
        t = tm.human_touches(rows)
        self.assertEqual([x["kind"] for x in t], ["start", "asked", "denied", "relayed", "steer", "resume"])
        self.assertEqual(t[1]["wait_min"], 15.0)
        self.assertIn("Post the PO comment?", t[1]["text"])

    def test_measure_reports_touch_total_without_notes(self):
        m = tm.measure(_log(ROWS))
        self.assertEqual(m["human_touches"], 2)  # start + asked; the note is not a touch
        self.assertEqual(m["touch_kinds"], {"start": 1, "asked": 1})


if __name__ == "__main__":
    unittest.main()
