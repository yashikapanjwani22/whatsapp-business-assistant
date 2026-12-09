# To-be process: log → nightly recommendation → prep → weekly ₹

> Design for v1. Diagram source: [process-to-be.drawio](process-to-be.drawio) (generated). PNG export: `img/process-to-be.png` (same steps as in [process-as-is.md](process-as-is.md#exporting-the-png)).

```mermaid
flowchart LR
    subgraph Owner
        log[Log made, left over, sold-out time in Sheet ≤ 2 min]
        review[Review list; override with a reason if needed]
        endnode([Sees ₹ impact; next night repeats])
    end
    subgraph Kitchen["Kitchen / baker"]
        prep[Prepare to agreed quantities]
    end
    subgraph Counter["Counter staff"]
        start([Shop closing])
        sell[Sell; note sold-out time]
    end
    subgraph System["Prepwise (system)"]
        run[Nightly run: ingest → checks → demand → forecast → newsvendor]:::sys
        g1{Today's arm?}
        list[Prep list + reasons → Sheet, email, WhatsApp link]:::sys
        usual[Prep as usual notice, list kept silently]:::sys
        weekly[Weekly ₹ report]:::sys
    end
    start --> log --> run --> g1
    g1 -- treatment --> list --> review
    g1 -- control --> usual --> review
    review --> prep --> sell --> weekly --> endnode
    classDef sys fill:#e3f1e8,stroke:#2f6f4f
```

## Steps and what changes
| # | Step | Who | Requirement | Change vs as-is |
|---|---|---|---|---|
| 1 | At close, fill today's rows: made (pre-filled with the recommendation), left over, sold-out time | Owner / counter | FR-3, FR-4 | **New**: a record exists (2 min) |
| 2 | Nightly run (23:30 IST, catch-up 05:00): ingest → data checks → censored demand → AutoETS forecast → newsvendor quantity → rounding | System | FR-4 to FR-8 | **Replaces** memory + flat buffer |
| 3 | Experiment arm for tomorrow, fixed in advance | System | FR-10 | **New**: needed for a fair test |
| 4a | Treatment: tomorrow's rows in the Sheet + reasons; email + WhatsApp click-to-send text | System | FR-9, FR-11 | **Replaces** verbal hand-off |
| 4b | Control: "Prep as usual" shown; the recommendation is stored but hidden | System | FR-10 | — |
| 5 | Owner reviews, prints, and can override with a reason | Owner | FR-12 | **New**: overrides become data |
| 6 | Kitchen prepares | Kitchen | — | Same, but from a written list |
| 7 | Sell; note the time an item ran out | Counter | FR-4 | **New**: lost sales become visible |
| 8 | Weekly report: waste ₹, lost-sales ₹, vs own baseline, 3 items to watch | System | FR-15 | **New**: feedback loop |

## Rules the to-be process must respect
- An owner's override always wins. Prepwise never sets an item to 0 without the owner's OK (FR-8).
- Logging takes ≤ 2 minutes on a phone, with no login (BR-3).
- A failed nightly run never sends an empty list. The owner gets yesterday's list marked "not updated", and the product owner gets an alert (FR-20).
