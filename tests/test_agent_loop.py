"""Exercise the packaged skill without models, external services or scientific software."""
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import Mock

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / ".agents/skills/bio-research-workflow"
sys.path.insert(0, str(SKILL / "scripts"))
from agent_loop import compact, protocol_sha256, run_turn, system_prompt


class WorkflowTest(unittest.TestCase):
    def setUp(self):
        self.turn = [{"role": "user", "content": compact({"request": "Find the density at peak temperature."})}]
        self.calls = []

    def run_actions(self, actions, **options):
        responses = iter(actions)
        defaults = {"decide": lambda _: next(responses), "execute": Mock(side_effect=AssertionError)}
        return run_turn(self.turn, self.calls, **{**defaults, **options})

    def test_default_skill_c_protocol(self):
        self.assertEqual(protocol_sha256(), "1e070990e33b83c9db7b61a0b0ea677cce80718ecc16850201aee9347c0ccffd")
        menu = "namd=log | gromacs=time series"
        self.assertTrue(system_prompt(menu).endswith(menu))
        self.assertNotIn("inspect_scene", system_prompt(menu))

    def test_route_by_receipt(self):
        # Shift the peak between runs so a hard-coded lookup cannot pass.
        for step, expected in [(250, 990), (1000, 1020)]:
            with self.subTest(step=step):
                turn, trace = self.turn.copy(), []
                interfaces = {"namd": ["peak_step"], "gromacs": ["at_time"]}
                densities = {0.5: 990, 2.0: 1020}
                timestep_ps = 0.002

                def dispatch(name):
                    return {"dispatch": name, "interfaces": interfaces[name]}

                def execute(name, call):
                    self.assertIn(call["tool"], interfaces[name])
                    if name == "namd":
                        self.assertEqual(call["args"], ["run.log"])
                        value = step
                    else:
                        file, time_ps = call["args"]
                        self.assertEqual(file, "density.xvg")
                        value = densities[time_ps]
                    return {"ok": True, "result": value}

                def decide(messages):
                    last = json.loads(messages[-1]["content"])
                    if "request" in last:
                        return {"use": "namd"}
                    if last.get("dispatch") == "namd":
                        return {"call": {"tool": "peak_step", "args": ["run.log"]}}
                    if last.get("dispatch") == "gromacs":
                        previous = json.loads(messages[-3]["content"])["receipt"]
                        time_ps = previous["result"] * timestep_ps
                        return {"call": {"tool": "at_time", "args": ["density.xvg", time_ps]}}
                    if len(trace) == 2:
                        return {"use": "gromacs"}
                    return {"answer": last["receipt"]["result"]}

                result = run_turn(turn, trace, decide=decide, dispatch=dispatch, execute=execute)
                self.assertEqual(result, str(expected))
                self.assertEqual([c["backend"] for c in trace], ["namd", "namd", "gromacs", "gromacs"])
                self.assertEqual(trace[-1]["receipt"]["result"], expected)

    def test_ask_stops_without_execution(self):
        self.assertEqual(self.run_actions([{"ask": "Which file?", "fields": ["file"]}]), "Which file?")
        self.assertEqual(self.calls, [])

    def test_summary_and_archive(self):
        archive = Mock(return_value={"text": "original", "next_offset": None})
        summary = dict(backend="log", file="sample", metric="count", result=0, pending=[])
        result = self.run_actions([{"recall_turn": 2, "offset": 10}, summary],
                                  recall=archive, dispatch=Mock(side_effect=AssertionError))
        self.assertEqual(json.loads(result), summary)
        archive.assert_called_once_with(2, 10)
        self.assertEqual(json.loads(self.turn[2]["content"])["archive_page"]["text"], "original")

    def test_failed_call_can_be_corrected(self):
        execute = Mock(side_effect=[ValueError("Bad file"), {"ok": True, "result": 0}])
        actions = [{"call": {"tool": "read", "args": [path]}} for path in ("bad", "good")]
        result = self.run_actions(actions + [{"answer": 0}], active="reader", execute=execute, dispatch=Mock())
        self.assertEqual(result, "0")
        self.assertEqual(execute.call_count, 2)
        self.assertEqual(self.calls[0]["receipt"], {"ok": False, "error": "Bad file"})

    def test_preselected_backend_also_stops_duplicate_failure(self):
        execute = Mock(return_value={"ok": False})
        action = {"call": {"tool": "read", "args": []}}
        with self.assertRaises(ValueError):
            self.run_actions([action, action], active="reader", execute=execute)
        execute.assert_called_once()

    def test_duplicate_failure_stops_before_a_second_execution(self):
        execute = Mock(return_value={"ok": False, "error": "Unavailable"})
        action = {"call": {"tool": "read", "args": ["file"]}}
        with self.assertRaises(ValueError):
            self.run_actions([action, action], active="reader", execute=execute, dispatch=Mock())
        execute.assert_called_once()
        self.assertEqual(len(self.calls), 1)

    def test_no_execution_for_missing_or_rejected_backend(self):
        call = {"call": {"tool": "read", "args": []}}
        with self.assertRaises(ValueError):
            self.run_actions([call, {"use": "unknown"}], dispatch=Mock(side_effect=ValueError("Unavailable")))
        self.assertFalse(self.calls[0]["receipt"]["ok"])
        self.assertEqual(len(self.calls), 1)

    def test_conflicting_action_and_step_limit(self):
        with self.assertRaises(ValueError):
            self.run_actions([{"answer": "Wait", "call": {"tool": "change"}}], active="viewer")
        dispatch = Mock(return_value={"dispatch": "reader"})
        with self.assertRaises(ValueError):
            self.run_actions([{"use": "reader"}] * 3, dispatch=dispatch, max_steps=2)
        self.assertEqual(dispatch.call_count, 2)


if __name__ == "__main__":
    unittest.main()
