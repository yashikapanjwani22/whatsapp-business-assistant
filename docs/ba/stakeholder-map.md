# Stakeholder map

> **Basis:** proto-personas and secondary evidence only. No stakeholders were interviewed ([D1](../decision-log.md)). Roles are what a single-outlet bakery or café typically has ([personas.md](../../research/personas.md)). Treat interest and influence as hypotheses.

## Stakeholders
| Stakeholder | Role in the process | What they care about | What Prepwise asks of them | Interest | Influence |
|---|---|---|---|---|---|
| **Owner / manager** (PP1, PP2, PP3) | Decides tomorrow's quantities; pays for anything | ₹ saved, no embarrassing sell-outs, little extra effort | Log daily (≤ 2 min); read the list; give reasons for overrides | High | High |
| **Kitchen staff / baker** | Prepares to the quantities they're told | Clear, stable numbers early enough; no last-minute changes | Prepare to the list on treatment days | Medium | Medium. Can quietly ignore a list they don't trust |
| **Counter staff** | Sells; sees sell-outs first; handles leftovers at close | Not being blamed for empty trays; easy close-down | Note sold-out times; count leftovers at close | Medium | Low–Medium. They're the data source for sold-out times |
| **Product owner (me)** | Builds and runs Prepwise; analyses results | Honest evidence, reliable pipeline, ₹0 cost | Onboarding, support, weekly check-in, fixes | High | High |
| **Customers** (indirect) | Buy the items | Item available, fresh | Nothing | Low | Medium. Their demand is the thing being forecast |
| **Ingredient suppliers** (future channel) | Sell flour, dairy, etc. to bakeries | Loyal customers | Possible GTM partner | Low | Low now, Medium for GTM |
| **POS vendors** (future channel/threat) | Hold sales data for outlets that have a POS | Feature completeness | CSV export; possible integration | Low | Medium (could copy the feature) |

## Interest / influence grid
```mermaid
quadrantChart
    title Interest vs influence (hypothesis)
    x-axis Low interest --> High interest
    y-axis Low influence --> High influence
    quadrant-1 Manage closely
    quadrant-2 Keep satisfied
    quadrant-3 Monitor
    quadrant-4 Keep informed
    Owner: [0.9, 0.9]
    Product owner: [0.85, 0.8]
    Kitchen staff: [0.55, 0.55]
    Counter staff: [0.5, 0.35]
    Customers: [0.15, 0.55]
    POS vendors: [0.2, 0.5]
    Ingredient suppliers: [0.2, 0.2]
```

## Engagement plan
| Quadrant | Who | How |
|---|---|---|
| Manage closely | Owner, product owner | Weekly 10-min check-in; weekly ₹ report; every change logged in the [iteration log](../iteration-log.md) |
| Keep satisfied | Kitchen staff | Printable list with reasons, sent the night before; numbers rounded to their trays |
| Keep informed | Counter staff | A one-line "note the time it ran out" habit; Hindi labels in the Sheet |
| Monitor | Customers, POS vendors, suppliers | Watch sell-out rate (guardrail); revisit POS vendors and suppliers in the GTM plan |

**Key risk:** the kitchen staff are the ones who must act on the list, but the owner is the one Prepwise talks to. If the baker doesn't trust the numbers, follow rate (H4) drops. That's why the list must give reasons, be printable, and arrive the night before.
