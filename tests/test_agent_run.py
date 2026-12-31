import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts import agent_run


class AgentRunTests(unittest.TestCase):
    def test_next_returns_agent_owner_for_first_open_stage(self):
        with patch.object(agent_run, "snapshot", return_value={
            "videos": [{"id": "video-01", "stages": [
                {"stage": "script", "status": "pending", "raw_status": "pending"},
                {"stage": "render", "status": "blocked", "raw_status": "pass", "blocked_by": "script"},
            ]}]
        }):
            result = agent_run.first_action("batch", None)
        self.assertEqual(result["actions"][0]["owner"], "agent")
        self.assertEqual(result["actions"][0]["stage"], "script")

    def test_decision_requires_runtime_binding_and_required_fields(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            batch = root / "workspace/batches/batch"
            batch.mkdir(parents=True)
            src = root / "decision.json"
            src.write_text(json.dumps({
                "status": "approved", "runtime_bound": True,
                "method_profile": "qinghe-hosted-infographic-v1",
                "shot_bindings": [{"shot": 1}], "host_segments": [],
            }), encoding="utf-8")
            # host_segments is allowed to be empty by the protocol copy layer
            # for no-presenter plans, while shot_bindings is mandatory.
            with patch.object(agent_run, "get_batch", return_value=batch):
                dest = agent_run.copy_agent_artifact("batch", "video-01", "decision", str(src))
            self.assertTrue(dest.is_file())

    def test_retry_without_failure_is_idempotent(self):
        with tempfile.TemporaryDirectory() as temp:
            batch = Path(temp) / "batch"
            batch.mkdir()
            with patch.object(agent_run, "get_batch", return_value=batch), patch.object(agent_run, "latest_failure", return_value=None), patch.object(agent_run, "write_retry_context", return_value=None):
                self.assertEqual(agent_run.cmd_retry("batch", "video-01", "script"), 0)


if __name__ == "__main__":
    unittest.main()
