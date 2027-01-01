import json
import os
import subprocess
import sys
import tempfile
import unittest
import wave
import hashlib
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class QingheLegacyEngineTests(unittest.TestCase):
    def test_project_engine_is_present_and_syntax_clean(self):
        engine = ROOT / "scripts/qinghe_legacy/engine"
        expected = {"paths.py", "studio.py", "live.py", "theater.py", "eva.py", "spectrum.py", "house.py", "screen.py", "tools9.py", "before.py", "continuity.py", "master.py", "mix_new.py"}
        self.assertTrue(expected <= {p.name for p in engine.glob("*.py")})
        result = subprocess.run([sys.executable, "-m", "py_compile", *map(str, sorted(engine.glob("*.py")))], cwd=ROOT, text=True, capture_output=True)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_runtime_contract_is_independent_of_historical_batch(self):
        wrapper = ROOT / "scripts/qinghe_legacy/native_render.py"
        with tempfile.TemporaryDirectory() as tmp:
            runtime = Path(tmp) / "run"
            source = runtime / "source"
            (runtime / "work/live").mkdir(parents=True)
            source.mkdir()
            (source / "scripts.json").write_text(json.dumps([{"key": "sample"}], ensure_ascii=False), encoding="utf-8")
            (source / "samplelook.py").write_text("class Film: pass\n", encoding="utf-8")
            (source / "plan.json").write_text("[]", encoding="utf-8")
            (source / "en1.json").write_text("[]", encoding="utf-8")
            (runtime / "work/live/timeline1.json").write_text(json.dumps({"fps": 24, "n": 1, "cues": [], "groups": []}), encoding="utf-8")
            result = subprocess.run([
                sys.executable, str(wrapper), "--runtime", str(runtime), "--k", "1", "--mode", "check"
            ], cwd=ROOT, text=True, capture_output=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            report = json.loads(result.stdout)
            self.assertTrue(report["ok"])
            self.assertFalse(report["historical_batch_import"])
            self.assertEqual(Path(report["runtime"]), runtime.resolve())

    def test_method_catalog_points_new_profile_to_project_entrypoint(self):
        catalog = json.loads((ROOT / "workspace/docs/methods/catalog.json").read_text())
        methods = {row["method_id"]: row for row in catalog["methods"]}
        self.assertEqual(methods["qinghe-legacy-direct-v1"]["status"], "historical")
        self.assertEqual(methods["qinghe-legacy-direct-v1.1"]["status"], "superseded")
        self.assertEqual(methods["qinghe-legacy-direct-v1.2"]["status"], "ready")
        method = json.loads((ROOT / "workspace/docs/methods/qinghe-legacy-direct-v1.2/method.json").read_text())
        profile = json.loads((ROOT / "workspace/docs/methods/profiles/qinghe-legacy-direct-v1.2.json").read_text())
        self.assertEqual(method["entrypoint"], "scripts/qinghe_legacy/native_render.py")
        self.assertEqual(profile["entrypoint"], method["entrypoint"])
        self.assertFalse(method["runtime_contract"]["historical_batch_fallback"])
        self.assertEqual(method["baseline"]["batch"], "workspace/batches/20261227-qinghe-shorts-09")

    def test_baseline_replica_and_replay_are_hash_bound(self):
        inventory = json.loads((ROOT / "workspace/batches/20270101-qinghe-legacy-replica-01/file-inventory.json").read_text())
        self.assertTrue(inventory["baseline_is_read_only"])
        self.assertEqual(inventory["counts"]["total"], 6916)
        self.assertGreater(inventory["counts"]["copied"], 0)
        self.assertGreater(inventory["counts"]["referenced"], 0)
        replay = json.loads((ROOT / "workspace/batches/20270101-qinghe-legacy-replica-01/baseline-replay-category-02-k1.json").read_text())
        self.assertEqual(replay["replay_status"], "evidence_complete")
        self.assertTrue(replay["historical_batch_unchanged"])
        self.assertEqual(replay["master_ffprobe"]["streams"][0]["width"], 1080)
        self.assertEqual(replay["cover_snapshot"]["width"], 1254)

    def test_engine_has_no_external_bee_project_fallback(self):
        engine_text = "\n".join(p.read_text(errors="ignore") for p in (ROOT / "scripts/qinghe_legacy/engine").glob("*.py"))
        self.assertNotIn("BeeMedia", engine_text)
        self.assertNotIn("20261226-multi-science-01", engine_text)
        self.assertNotIn("../../../docs/category02", engine_text)

    def test_strict_runtime_contract_walks_the_new_receipts(self):
        from scripts.qinghe_legacy.contract_check import sha256, validate_runtime

        with tempfile.TemporaryDirectory() as tmp:
            runtime = Path(tmp) / "run"
            source = runtime / "source"
            live = runtime / "work/live"
            source.mkdir(parents=True)
            live.mkdir(parents=True)
            story = Path(tmp) / "scripts.json"
            story.write_text(json.dumps([{"key": "sample", "groups": ["one"]}], ensure_ascii=False), encoding="utf-8")
            (source / "samplelook.py").write_text("class Film: pass\n", encoding="utf-8")
            (source / "plan.json").write_text("[]", encoding="utf-8")
            (source / "en1.json").write_text("[]", encoding="utf-8")
            shot = {field: (1 if field == "shot" else 0 if field == "start" else 1 if field == "end" else "") for field in ("shot", "spoken", "onscreen", "visual", "layout", "animation", "transition", "host", "music", "sfx", "start", "end")}
            (source / "agent_decision.json").write_text(json.dumps({"status": "approved", "runtime_bound": True, "method_profile": "qinghe-legacy-direct-v1.2", "shot_bindings": [shot]}), encoding="utf-8")
            (source / "shot_plan.json").write_text(json.dumps({"shots": [shot]}), encoding="utf-8")
            (source / "host_scene_plan.json").write_text(json.dumps({"enabled": False, "reason": "本片由画外音完成解释", "segments": []}), encoding="utf-8")
            audio = live / "s1.wav"
            with wave.open(str(audio), "wb") as wav:
                wav.setnchannels(1); wav.setsampwidth(2); wav.setframerate(24000); wav.writeframes(b"\0\0" * 240)
            (source / "voice_receipt.json").write_text(json.dumps({"status": "ready", "audio": str(audio), "audio_sha256": sha256(audio), "voice_label": "qinghe-K", "provider": "external-tts-mlx", "segments": [{"text": "one"}]}), encoding="utf-8")
            (live / "timeline1.json").write_text(json.dumps({"fps": 24, "n": 24, "duration": 1, "groups": [[0, 23]], "cues": [{"i": 0, "f": 0, "t": 23}], "source": str(audio), "sampleRate": 24000, "audio_sha256": sha256(audio)}), encoding="utf-8")
            (source / "mix_plan.json").write_text(json.dumps({"status": "ready", "music": {"cue": 1}, "foley_events": [{"source": 1, "start": 0, "end": 0.1, "at": 0, "level": 0.02}], "reason": "轻微开场纸张声承接主题"}), encoding="utf-8")
            result = validate_runtime(runtime, story, 1, strict=True)
            self.assertTrue(result["ok"], result["errors"])

    def test_flow_simulation_does_not_promote_historical_runtime(self):
        script = ROOT / "scripts/qinghe_legacy/simulate_flow.py"
        runtime = ROOT / "workspace/batches/20261231-douyin-yongle-bell-01/artifacts/runs/qinghe-legacy-bell-01"
        story = ROOT / "workspace/batches/20261231-douyin-yongle-bell-01/docs/category02/scripts.json"
        result = subprocess.run([sys.executable, str(script), "--runtime", str(runtime), "--story-file", str(story), "--k", "1"], cwd=ROOT, text=True, capture_output=True)
        self.assertEqual(result.returncode, 2)
        report = json.loads(result.stdout)
        self.assertFalse(report["ok"])
        self.assertIn("选题与 Agent 决策", report["blocked_stages"])
        self.assertIn("完整旁白与 TTS", report["blocked_stages"])

    def test_flow_simulation_can_complete_a_contract_fixture(self):
        script = ROOT / "scripts/qinghe_legacy/simulate_flow.py"
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            runtime = base / "run"
            source = runtime / "source"
            live = runtime / "work/live"
            sound = runtime / "work/sound1/1"
            art = runtime / "work/art02"
            qa = runtime / "qa"
            for path in (source, live, sound, art, qa, runtime / "output/master1"):
                path.mkdir(parents=True, exist_ok=True)
            story = base / "scripts.json"
            story.write_text(json.dumps([{"key": "sample", "groups": ["one"]}], ensure_ascii=False), encoding="utf-8")
            (source / "samplelook.py").write_text("class Film: pass\n", encoding="utf-8")
            (source / "plan.json").write_text("[]", encoding="utf-8")
            (source / "en1.json").write_text("[]", encoding="utf-8")
            shot = {field: (1 if field == "shot" else 0 if field == "start" else 1 if field == "end" else "") for field in ("shot", "spoken", "onscreen", "visual", "layout", "animation", "transition", "host", "music", "sfx", "start", "end")}
            (source / "agent_decision.json").write_text(json.dumps({"status": "approved", "runtime_bound": True, "method_profile": "qinghe-legacy-direct-v1.2", "shot_bindings": [shot]}), encoding="utf-8")
            (source / "shot_plan.json").write_text(json.dumps({"shots": [shot]}), encoding="utf-8")
            (source / "host_scene_plan.json").write_text(json.dumps({"enabled": False, "reason": "画外音信息图", "segments": []}), encoding="utf-8")
            audio = live / "s1.wav"
            with wave.open(str(audio), "wb") as wav:
                wav.setnchannels(1); wav.setsampwidth(2); wav.setframerate(24000); wav.writeframes(b"\0\0" * 240)
            digest = hashlib.sha256(audio.read_bytes()).hexdigest()
            (source / "voice_receipt.json").write_text(json.dumps({"status": "ready", "audio": str(audio), "audio_sha256": digest, "voice_label": "qinghe-K", "provider": "external-tts-mlx", "segments": [{"text": "one"}]}), encoding="utf-8")
            (live / "timeline1.json").write_text(json.dumps({"fps": 24, "n": 24, "duration": 1, "groups": [[0, 23]], "cues": [{"i": 0, "f": 0, "t": 23}], "source": str(audio), "sampleRate": 24000, "audio_sha256": digest}), encoding="utf-8")
            (source / "mix_plan.json").write_text(json.dumps({"status": "ready", "music": {"cue": 1}, "foley_events": [{"source": 1, "start": 0, "end": 0.1, "at": 0, "level": 0.02}], "reason": "轻微开场声"}), encoding="utf-8")
            for name in ("voice.wav", "music.wav", "foley.wav", "mix.wav", "report.json"):
                (sound / name).write_bytes(b"ok")
            video = runtime / "output/master1/master.mp4"
            ffmpeg = shutil.which("ffmpeg")
            if ffmpeg:
                subprocess.run([ffmpeg, "-y", "-f", "lavfi", "-i", "color=c=black:s=1080x1920:r=24:d=1",
                                "-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo", "-t", "1",
                                "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-ar", "48000", "-ac", "2",
                                str(video)], cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)
            else:
                self.skipTest("ffmpeg unavailable")
            video_sha = hashlib.sha256(video.read_bytes()).hexdigest()
            for ratio in ("9x16", "3x4", "4x3"):
                (art / f"cover-{ratio}.jpg").write_bytes(b"jpg")
            cover_items = {ratio: {"path": str(art / f"cover-{ratio}.jpg"), "sha256": hashlib.sha256((art / f"cover-{ratio}.jpg").read_bytes()).hexdigest()} for ratio in ("9x16", "3x4", "4x3")}
            (source / "cover_plan.json").write_text(json.dumps({"status": "ready", "ratios": cover_items}), encoding="utf-8")
            pilot_frame = qa / "final-contact.jpg"
            pilot_frame.write_bytes(b"jpg")
            pilot_item = {"path": str(pilot_frame), "sha256": hashlib.sha256(pilot_frame.read_bytes()).hexdigest()}
            (source / "pilot.json").write_text(json.dumps({"rows": [{"first": pilot_item, "one": pilot_item, "two": pilot_item, "fifth": pilot_item}], "by": "Agent"}), encoding="utf-8")
            (source / "first_frame_vs_cover.json").write_text(json.dumps({"same_file": False, "first_frame": pilot_item, "cover_plan": cover_items, "reason": "独立海报"}), encoding="utf-8")
            (source / "editorial.json").write_text(json.dumps({"status": "approved", "audience": "大众", "value": "看懂"}), encoding="utf-8")
            (source / "cast_sheet.json").write_text(json.dumps({"status": "approved", "host": "qinghe"}), encoding="utf-8")
            (source / "performance_receipt.json").write_text(json.dumps({"status": "not_applicable", "segments": []}), encoding="utf-8")
            (source / "mix_report.json").write_text(json.dumps({"status": "approved", "mix_sha256": "test"}), encoding="utf-8")
            decision_sha = hashlib.sha256((source / "agent_decision.json").read_bytes()).hexdigest()
            (source / "render_manifest.json").write_text(json.dumps({"status": "rendered", "runtime": str(runtime), "agent_decision_sha256": decision_sha, "output": str(video)}), encoding="utf-8")
            (source / "release_manifest.json").write_text(json.dumps({"outputs": [{"path": str(video), "sha256": video_sha, "kind": "video"}, *cover_items.values()]}), encoding="utf-8")
            (source / "来源与署名.md").write_text("自制\n", encoding="utf-8")
            (source / "封面与发布.md").write_text("标题\n", encoding="utf-8")
            result = subprocess.run([sys.executable, str(script), "--runtime", str(runtime), "--story-file", str(story), "--k", "1"], cwd=ROOT, text=True, capture_output=True)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            report = json.loads(result.stdout)
            self.assertTrue(report["ok"])


if __name__ == "__main__":
    unittest.main()
