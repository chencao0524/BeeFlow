# Qinghe legacy engine

This is the BeeFlow-owned implementation of the Qinghe legacy direct-render method.

- Method package: `workspace/docs/methods/qinghe-legacy-direct-v1.2/`
- Baseline: `workspace/batches/20261227-qinghe-shorts-09/` (read-only)
- Replica audit: `workspace/batches/20270101-qinghe-legacy-replica-01/`
- Entry: `native_render.py`
- Core: `engine/`
- Runtime topic modules: supplied by each batch under `<runtime>/source/`

The engine does not import BeeMedia, BeeModel, or any other project under
`Developer`. It only reads the runtime directory passed by the caller and the
brand assets kept in BeeFlow. A topic `*look.py` remains a runtime instance.

Use `--mode check` before a pilot. Use `QINGHE_PROBE_IMPORT=1` in the host
rendering environment to verify native dependencies. Then run `--mode review`
and `--mode render` only after the batch receipts and hard gates are ready.

`review` and `render` automatically enable the strict runtime contract. A new
run must bind `agent_decision.json`, `shot_plan.json`, `voice_receipt.json`,
`host_scene_plan.json`, `mix_plan.json` and a valid 24fps timeline before the
renderer is allowed to start. The read-only flow simulation is:

```bash
python3 scripts/qinghe_legacy/simulate_flow.py \
  --runtime <runtime> --story-file <story.json> --k 1 \
  --output <runtime>/qa/qinghe-flow-simulation.json
```

The archived `source/` scripts are reference evidence. The project copies in
this directory are the only scripts changed by v1.1.


Before starting a new legacy run, create a new versioned runtime and bind the
current Agent plan. The historical baseline is audited with:

```bash
python3 scripts/qinghe_legacy/baseline_replica.py \
  --baseline workspace/batches/20261227-qinghe-shorts-09 \
  --output workspace/batches/<new-replica>
python3 scripts/qinghe_legacy/baseline_replay.py \
  --baseline workspace/batches/20261227-qinghe-shorts-09 \
  --output workspace/batches/<new-replica> \
  --category category-02 --k 1
```

`v1.1` remains as an initial project extraction record. It is superseded for
new work because it was not yet backed by the complete 20261227 file inventory.
