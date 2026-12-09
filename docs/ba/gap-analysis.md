# Gap analysis: as-is vs to-be

As-is is inferred from secondary evidence ([process-as-is](process-as-is.md)); to-be is the v1 design ([process-to-be](process-to-be.md)).

| Area | As-is | To-be | Gap | How v1 closes it | Requirement |
|---|---|---|---|---|---|
| Quantity decision | Memory + one flat buffer (E01: 10–20% extra) | Per-item newsvendor quantity from a forecast | No method for per-item trade-offs | AutoETS + critical-ratio quantile + tray rounding | FR-6–FR-8 |
| Records | None; tomorrow starts from memory (E12) | 2-minute daily Sheet log | No data to learn from | Pre-filled Sheet, validation, nightly ingest | FR-3, FR-4 |
| Sell-outs | Invisible; customers leave unrecorded | Sold-out time logged; demand corrected | Lost sales unmeasured | Censored-demand estimate | FR-6 |
| Waste ₹ | Not counted (E07, E10) | Weekly ₹ report vs own baseline | No feedback loop | Report + owner view card | FR-12, FR-15 |
| Hand-off to kitchen | Verbal / WhatsApp, easily lost | Written list the night before, printable, with reasons | Errors and no audit trail | Sheet + email + WhatsApp text | FR-9, FR-11 |
| Owner control | Total, but uninformed | Full control with informed overrides | Overrides leave no trace | Override + reason, stored | FR-12 |
| Busy days / festivals | Gut feel | Calendar features + reasons + override | No systematic signal | Holiday/festival calendar | FR-7, FR-9 |
| Measuring impact | Impossible | Pre-registered switchback | No counterfactual | Experiment calendar, arms | FR-10 |
| Data ownership | N/A | Export and delete on request | Trust | CLI export/delete, hashed links | FR-13, FR-19 |

## Gaps v1 does **not** close (and why)
| Gap | Why not in v1 | When |
|---|---|---|
| Intraday replenishment (sweet shops, E03) | One evening decision fits bakeries; PP2 is secondary | Next |
| Ingredient purchasing | No evidence it's the top pain; large scope | Later |
| Automatic sales capture (POS) | Few targets have a POS (assumption) | Next (CSV import) |
| **Real owner adoption (H2, H4, H5)** | **No pilot business ([D1](../decision-log.md))** | When a real pilot starts |
