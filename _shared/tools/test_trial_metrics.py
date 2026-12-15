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
    {"type": "user", "timestamp": "2026-12-15T07:00:00Z", "message": {"content": "/some-dev-cycle X"}},
    {"type": "assistant", "timestamp": "2026-12-15T07:00:05Z", "message": {"id": "m1", "usage": U, "content": [{"type": "thinking"}]}},
    {"type": "assistant", "timestamp": "2026-12-15T07:00:06Z", "message": {"id": "m1", "usage": U, "content": [{"type": "tool_use", "name": "Skill", "input": {"skill": "some-spec-review"}}]}},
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
        self.assertEqual(p, ["/some-dev-cycle X", "note: A0 asked for a submodule"])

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
        self.assertEqual(m["skills"], ["some-spec-review"])
        self.assertEqual(len(m["notes"]), 1)


if __name__ == "__main__":
    unittest.main()
