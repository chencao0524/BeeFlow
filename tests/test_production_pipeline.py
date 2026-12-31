import tempfile
import unittest
import json
from pathlib import Path
from unittest.mock import patch

from scripts import production_pipeline as pipeline


class ProductionPipelineRetryTests(unittest.TestCase):
    def test_v2_shot_binding_requires_one_shot_per_narration_group(self):
        with tempfile.TemporaryDirectory() as temp:
            batch = Path(temp) / "batch"
            (batch / "docs/film").mkdir(parents=True)
            (batch / "docs/film/scripts.json").write_text(json.dumps([{
                "id": "video-01",
                "groups": ["第一句", "第二句"],
                "shots": [
                    {"shot": 1, "spoken": "第一句", "visual": "画面一", "onscreen": "要点一"},
                    {"shot": 2, "spoken": "第二句", "visual": "画面二", "onscreen": "要点二"},
                ],
            }], ensure_ascii=False), encoding="utf-8")
            _path, row, shots = pipeline.validate_shot_bindings(batch, "video-01")
            self.assertEqual(row["id"], "video-01")
            self.assertEqual(len(shots), 2)

            data = json.loads((batch / "docs/film/scripts.json").read_text(encoding="utf-8"))
            data[0]["shots"].pop()
            (batch / "docs/film/scripts.json").write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "旁白段数 2 与逐镜数 1 不一致"):
                pipeline.validate_shot_bindings(batch, "video-01")

    def test_v2_shot_binding_rejects_spoken_text_drift(self):
        with tempfile.TemporaryDirectory() as temp:
            batch = Path(temp) / "batch"
            (batch / "docs/film").mkdir(parents=True)
            (batch / "docs/film/scripts.json").write_text(json.dumps([{
                "id": "video-01",
                "groups": ["原始旁白"],
                "shots": [{"shot": 1, "spoken": "被模型改写", "visual": "画面", "onscreen": "文字"}],
            }], ensure_ascii=False), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "spoken 与旁白 group 不一致"):
                pipeline.validate_shot_bindings(batch, "video-01")

    def test_review_pending_is_not_retryable_failure(self):
        self.assertTrue(pipeline.is_review_pending("audio_review", "配音人耳复核未通过"))
        self.assertTrue(pipeline.is_review_pending("audio_review", "缺 listening_evidence"))
        self.assertTrue(pipeline.is_review_pending("pilot", "试拍待人工复核"))
        self.assertFalse(pipeline.is_review_pending("audio_review", "音频文件不存在"))

        with tempfile.TemporaryDirectory() as temp:
            batch = Path(temp) / "batch"
            batch.mkdir()
            receipt = pipeline.write_receipt(batch, "video-01", "audio_review", "pending", details={"error": "配音人耳复核未通过"})
            self.assertIsNone(pipeline.latest_failure(batch, "video-01", "audio_review"))

    def test_audio_review_record_requires_evidence_and_writes_human_contract(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            batch = root / "batch"
            (batch / "docs/videos/video-01").mkdir(parents=True)
            (batch / "artifacts/pipeline/video-01/audio_review").mkdir(parents=True)
            (batch / "docs/videos/video-01/audio_review.json").write_text(json.dumps({"id": "video-01", "status": "pending"}), encoding="utf-8")
            evidence = batch / "docs/videos/video-01/listening.md"
            evidence.write_text("实际独听记录", encoding="utf-8")
            with patch.object(pipeline, "SPACE", root / "workspace"):
                (root / "workspace/batches").mkdir(parents=True)
                (root / "workspace/batches/batch").symlink_to(batch, target_is_directory=True)
                result = pipeline.audio_review_record("batch", "video-01", "pass", "原速独听通过", ["docs/videos/video-01/listening.md"])
            self.assertEqual(result, 1)  # missing prior-stage receipts keeps the gate closed
            data = pipeline.safe_json(batch / "docs/videos/video-01/audio_review.json")
            self.assertEqual(data["review_type"], "human_listening")
            self.assertEqual(data["listening_evidence"], ["docs/videos/video-01/listening.md"])

    def test_machine_creative_precheck_never_auto_passes(self):
        with tempfile.TemporaryDirectory() as temp:
            batch = Path(temp) / "batch"
            (batch / "docs/videos/video-01").mkdir(parents=True)
            (batch / "docs/videos/video-01/script.md").write_text("脚本", encoding="utf-8")
            run = batch / "artifacts/runs/video-01/render-01"
            run.mkdir(parents=True)
            (run / "正式成片.mp4").write_bytes(b"placeholder")
            result = pipeline.auto_creative_review(batch, "video-01")
            self.assertTrue(result.is_file())
            data = pipeline.safe_json(result)
            self.assertEqual(data["status"], "pending_agent_review")
            self.assertEqual(data["review_type"], "machine_precheck")
            self.assertEqual(data["listen"], "pending")

    def test_failed_receipt_keeps_feedback_and_retry_context(self):
        with tempfile.TemporaryDirectory() as temp:
            batch = Path(temp) / "batch"
            batch.mkdir()
            receipt = pipeline.write_receipt(batch, "video-01", "audio_review", "fail", details={"error": "语速过快"})
            data = pipeline.safe_json(receipt)
            self.assertEqual(data["feedback"]["message"], "语速过快")
            failure = pipeline.latest_failure(batch, "video-01", "audio_review")
            self.assertIsNotNone(failure)
            plan = pipeline.write_retry_context(batch, "video-01", "audio_review")
            self.assertTrue(plan.is_file())
            self.assertEqual(pipeline.safe_json(plan)["feedback"]["message"], "语速过快")
            passed = pipeline.write_receipt(batch, "video-01", "audio_review", "pass", details={"fixed": True})
            self.assertEqual(pipeline.safe_json(passed)["retry_context"]["feedback"]["message"], "语速过快")

    def test_pass_receipt_cannot_reuse_another_batch_output(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            batch = root / "current"
            other = root / "old"
            batch.mkdir()
            other.mkdir()
            output = other / "course.wav"
            output.write_bytes(b"old batch")
            receipt = pipeline.write_receipt(batch, "video-01", "audio_generate", "pass", outputs=[output])
            self.assertFalse(pipeline.inside_batch_path(batch, output))
            self.assertIsNone(pipeline.latest_pass(batch, "video-01", "audio_generate"))

    def test_latest_pass_accepts_current_contract_three_receipt(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            batch = root / "workspace/batches/batch"
            (batch / "docs/film").mkdir(parents=True)
            (batch / "docs/film/pipeline.json").write_text(json.dumps({"production_contract": 3}), encoding="utf-8")
            receipt = pipeline.write_receipt(batch, "video-01", "script", "pass", details={"marker": "current"})
            self.assertEqual(pipeline.safe_json(receipt)["details"]["production_contract"], 3)
            self.assertIsNotNone(pipeline.latest_pass(batch, "video-01", "script"))

    def test_agent_review_files_are_validated_as_stage_inputs(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            batch = root / "workspace/batches/batch"
            video = batch / "docs/videos/video-01"
            (video / "agent_reviews").mkdir(parents=True)
            (video / "agent_reviews/audio_review.json").write_text(json.dumps({
                "id": "video-01", "status": "pass", "natural_pace": True,
                "segments_aligned": True, "ending_complete": True,
                "review_type": "agent_review", "listening_evidence": ["docs/videos/video-01/listening.md"]
            }), encoding="utf-8")
            (video / "listening.md").write_text("Agent 原速独听记录", encoding="utf-8")
            (batch / "docs/film/pipeline.json").parent.mkdir(parents=True, exist_ok=True)
            (batch / "docs/film/pipeline.json").write_text(json.dumps({"audio_review_contract": 2}), encoding="utf-8")
            inputs, _outputs, details = pipeline.validate_stage(batch, "video-01", "audio_review")
            self.assertTrue(any(str(path).endswith("agent_reviews/audio_review.json") for path in inputs))
            self.assertEqual(details["review_type"], "agent_review")
