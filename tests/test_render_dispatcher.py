import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts import render_dispatcher


class RenderDispatcherTests(unittest.TestCase):
    def test_new_contract_requires_agent_decision(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            batch = root / "workspace/batches/batch"
            (batch / "docs/film").mkdir(parents=True)
            (batch / "docs/videos/video-01").mkdir(parents=True)
            (batch / "docs/film/pipeline.json").write_text(json.dumps({"production_contract": 3}), encoding="utf-8")
            (batch / "docs/videos/video-01/production_plan.json").write_text(json.dumps({"method_profile": "qinghe-hosted-infographic-v1"}), encoding="utf-8")
            with patch.object(render_dispatcher, "SPACE", root / "workspace"):
                with self.assertRaisesRegex(ValueError, "agent_decision"):
                    render_dispatcher.render("batch", "video-01")


if __name__ == "__main__":
    unittest.main()
