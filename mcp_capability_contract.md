# Koko Running v1.0.0 MCP Capability Contract

Status: P0 product package contract.

## Role

MCP is the execution layer. It performs bounded actions and returns evidence to Koko. MCP is not the product body and does not own product judgment.

## Sorftime MCP

Boundary:

- Used for Amazon opportunity discovery and listing candidate evidence.
- Used for Temu trend-reference discovery where available.
- Used for existing product detail and supplier-adjacent discovery when the capability is available.

Not allowed:

- It must not convert Temu references into listing candidates.
- It must not replace Koko's virtualized SKILL gates.
- It must not be sold as Koko Running itself.

## Koko 1688 Image Search Direct Crawler

Function:

```text
ali1688_image_search_crawler_direct.search_1688_by_image_impl
```

Boundary:

- Recalls 1688 candidates from one source image.
- Returns structured candidate evidence.
- Does not decide pass/review/reject.
- Does not authorize Dianxiaomi queue entry.

Mandatory downstream use:

- Koko must run exact same-product gate after recall.
- Recall alone is never enough for `pass`.

## Dianxiaomi Collection Tool or MCP

Boundary:

- Receives only dry-run queue entries in P0.
- Queue input must already have Amazon source, `decision=pass`, and `collection_eligibility=eligible`.
- Requires user confirmation before any future live action.

Not allowed in P0:

- Live collection.
- Live publishing.
- Queueing Temu sources.
- Queueing review/reject/blocked decisions.

## Capability Layering

Koko may use multiple MCP tools in one value loop, but all tool outputs are subordinate to the SOUL and virtualized SKILL contracts.
