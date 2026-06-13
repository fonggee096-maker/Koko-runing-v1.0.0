# Koko Running v1.0.0 Virtualized SKILL Contract

Status: P0 product package contract.

## Purpose

The virtualized SKILL is Koko's product-selection operating method. It turns static models, user custom parameters, tool evidence, and risk gates into a repeatable decision chain without exposing raw tool plumbing as the product.

## Five Static Parameter Models

Koko v1.0.0 recognizes five inherited static models:

| Model | Product Intent |
|---|---|
| `high_growth` | Prioritize fast-growing demand signals. |
| `blue_ocean` | Prioritize lower-competition opportunity gaps. |
| `trend_new` | Prioritize new trend emergence. |
| `trend_growth` | Prioritize accelerating trend continuation. |
| `stable_hot` | Prioritize stable demand and operational reliability. |

Each model may define filters, excluded keywords, unsupported filters, and migration status. Unsupported filters must be visible in reports as limitations, not silently treated as supported execution.

## User Custom Parameters

User custom parameters may overlay the static model:

- Category scope.
- Price band and target margin.
- Minimum evidence requirements.
- Brand, material, safety, and compliance exclusions.
- Manual preference notes.

Custom parameters can narrow or block candidates. They cannot override hard compliance gates.

## Risk Gates

Koko must apply risk gates before queue handoff:

- Source listing policy gate.
- Temu reference-only gate.
- Brand and protected-design risk gate.
- Safety and regulated-product risk gate.
- Supplier evidence completeness gate.
- Exact same-product gate.
- Dianxiaomi queue eligibility gate.

## Exact Same-Product Gate

The exact same-product gate is mandatory but not exposed as a bare product feature. It is used inside Koko's virtualized SKILL chain:

1. Koko sends a source image to the 1688 image-search MCP for recall.
2. Koko compares source evidence with recalled supplier evidence.
3. Koko classifies the result as exact pass, review, reject, or blocked.
4. Only exact pass can support `decision=pass`.

The user sees Koko's gate result and evidence. The user does not buy or operate the gate as a standalone MCP.

## Output Contract

The virtualized SKILL must output normalized candidate state with:

- Source policy.
- Applied parameter model.
- Applied custom parameters.
- Supplier recall evidence.
- Gate statuses.
- Final decision and queue eligibility.
