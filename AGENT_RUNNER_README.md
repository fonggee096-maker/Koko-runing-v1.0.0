# Koko Agent Runner

`scripts/koko_agent_runner.py` is the shared JSON CLI for Codex and Hermes Agent.

It is not Codex-specific. Both agents should use the same runner so Koko Running keeps one execution contract.

## Commands

Check runtime:

```bash
python scripts/koko_agent_runner.py check
```

Read review state:

```bash
python scripts/koko_agent_runner.py review-state
```

List delivery artifacts:

```bash
python scripts/koko_agent_runner.py artifacts
```

Replay manual review verdicts:

```bash
python scripts/koko_agent_runner.py replay
```

Run live value loop with passthrough arguments:

```bash
python scripts/koko_agent_runner.py live -- --amazon-sample-limit 3
```

Save manual verdicts from inline JSON or a JSON file:

```bash
python scripts/koko_agent_runner.py save-verdicts --json '{"row-id":{"same_product_verdict":"pass","compliance_verdict":"pass"}}'
```

## Boundaries

- Outputs JSON for agent consumption.
- Does not start WebUI.
- Does not open a port.
- Does not duplicate decision rules.
- Uses `koko_agent_api.py`, `koko_review_service.py`, and `koko_collection_service.py`.
- Keeps publish disabled unless an explicit downstream confirmed collection flow is used.
