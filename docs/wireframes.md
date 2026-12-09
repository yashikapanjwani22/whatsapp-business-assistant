# Wireframes (low-fi)

Phone-first, 360 px wide (a cheap Android). Large numbers, few words, Hindi labels where they help. Screens map to stories. The **3 key screens** for Figma are ①, ② and ③.

*All names and numbers in these wireframes are illustrative placeholders, not data.*

## ① Owner view: tomorrow's prep list (US-8, US-10, US-11, US-13)
```
┌──────────────────────────────────┐
│ Prepwise · P1 Bakery              │
│ Tue 16 Dec · कल की तैयारी          │
├──────────────────────────────────┤
│ ✅ Today: use Prepwise numbers    │  ← or "Today: prep as usual" (control)
├──────────────────────────────────┤
│ Item              Make   Why      │
│ Pav (tray 12)      48 ↑  Tue +20% │
│ Bun maska          30    usual    │
│ Veg puff           24 ↓  2 left×3 │
│ Cream roll         12 ⚠  sold out │
│                         by 2 pm   │
│ Black forest (1kg)  2    new item │
│ …                                 │
│        [ ✎ Change a number ]      │
├──────────────────────────────────┤
│ This week · इस हफ़्ते              │
│ Waste    ₹1,840  (usual ₹2,600)   │
│ Lost     ₹  620  (usual ₹  900)   │
├──────────────────────────────────┤
│ [ 🖨 Print ]   [ ★ Rate this list ]│
└──────────────────────────────────┘
```
"Change a number" opens: item → new quantity → reason chips [Order] [Weather] [Festival] [Other] → Save (US-11).

## ② Google Sheet: "Daily log" tab (US-4, US-5, US-6)
```
| Date      | Item       | Recommended 🔒 | Made / बनाया | Left / बचा | Sold out at / ख़त्म |
|-----------|------------|---------------|--------------|-----------|--------------------|
| 15-Dec-26 | Pav        | 48            | 48           | 3         |                    |
| 15-Dec-26 | Veg puff   | 24            | 30           | 8         |                    |
| 15-Dec-26 | Cream roll | 12            | 12           | 0         | 14:10              |
```
- Recommended is protected (grey). Made is pre-filled with Recommended, so the owner changes it only if different. Left is a number ≥ 0 and ≤ Made (red if not). Sold-out time is HH:MM within opening hours.
- Row 1 banner: "Today: use Prepwise numbers ✅" or "Today: prep as usual".
- Typical close-down: type ~20 "Left" numbers + 1–2 times ≈ 1–2 minutes.

## ③ Weekly ₹ report (email + PDF) (US-12)
```
┌──────────────────────────────────────────┐
│ P1 Bakery · Week 9–15 Dec                 │
│                                           │
│  ₹ lost this week      ₹2,460             │
│  vs your usual week    ₹3,500   ▼ 30%     │
│   ├ Waste              ₹1,840             │
│   └ Lost sales         ₹  620             │
│  Days logged           6 of 6 ✓           │
│                                           │
│ 3 items to watch                          │
│  1. Veg puff   — 8 left on 4 days         │
│  2. Cream roll — sold out by 2 pm, 3 days │
│  3. Pav        — Sat demand +40%          │
│                                           │
│ Reply to this email with any question.    │
└──────────────────────────────────────────┘
```

## ④ Admin view (US-15 to US-18)
```
┌──────────────────────────────────────────────────────────────┐
│ Businesses  │ P1 Bakery (pilot, day 18 of 42)                  │
│ ● P1 Bakery │ Logging 17/18 days ✓   Follow rate 82%           │
│ ○ P2 Cafe   │ Last run 23:31 ✓ 41 s   DQ warnings: 2 ▸         │
│ ○ DEMO      │ Calendar  M T W T F S S                          │
│             │  wk3      T C T C C T T                          │
│             │ Item        CR    WAPE  ₹lost/day  overrides     │
│             │ Pav         0.70  22%   ₹180       1             │
│             │ Veg puff    0.55  31%   ₹ 95       0             │
└──────────────────────────────────────────────────────────────┘
```

## Recreating ①–③ in Figma (free)
1. figma.com → New design file → Frame tool (F) → **Android Compact** (412×917). Make the frame 360 wide.
2. Set up styles: text sizes 14 / 18 / 28 (numbers) / 32; colours ink #222, green #2F6F4F, amber #B5651D, grey #F5F5F5. Use one font (Inter, with Noto Sans Devanagari for Hindi).
3. Build the list row as a **component** (item name, quantity, arrow, reason) with variants up / down / warning / new. Stack rows with **Auto layout** (vertical, gap 8).
4. Screen ①: header, arm banner (two variants), list, week card, two buttons. Add a second frame for the "Change a number" sheet and prototype the tap.
5. Screen ②: a frame styled like a Sheet (a table built from auto-layout rows), showing the protected column in grey and one validation error in red.
6. Screen ③: an A4 frame (595×842) for the PDF.
7. Export each frame as PNG at 2× into `docs/wireframes/` and link them here.
