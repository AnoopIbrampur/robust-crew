# Second-hub test: rules fixed before the run

Written and pushed on 2026-12-23, before any plan was built or replayed for Dallas/Fort Worth (DFW).

## Question

Every design choice in this project was made on American Airlines at Charlotte (CLT). Does the method, with nothing retuned, still cut crew-caused delay at another American hub?

## Why DFW

The other hubs were sized on three training-period days (2022-07-14, 2022-11-16, 2023-03-08), using schedules only. Legal one-day pairings per day:

| Hub | Legs per day | Pairings per day |
|---|---|---|
| CLT | 646-676 | 2,695-3,550 |
| **DFW** | 791-847 | 1,690-2,154 |
| PHX | 252-296 | 137-294 |
| ORD | 266-318 | 110-237 |
| PHL | 202-208 | 176-207 |
| MIA | 269-300 | 129-143 |

Only DFW leaves a planner a real choice. It is also in another region and time zone. No other hub will be run and dropped.

Known beforehand about DFW: average delay in the training period (17.6 min mean departure delay, against 13.4 at CLT). Nothing about its calibration or test windows was looked at.

## Frozen (taken from CLT, not re-chosen)

- Robustness weight λ = 4 and hard threshold θ = 0.5, from `reports/phase8_results.json`
- Features, LightGBM settings, date splits, crew rules, cost convention, solver settings
- Repair: 15-minute trigger, 4 reserves, same reserve hours (local time)

## Refitted, by the same recipe

- The break-risk model, on DFW's own training window, calibrated on DFW's own May-June 2023. The CLT model only knows CLT's spokes. So the claim under test is that the *method* transfers, not that the CLT model does.
- Crew duty limits use Central time, the time zone of a crew based at DFW.

## Primary outcome

Change in crew-caused delay per day, robust plan (λ = 4) minus cheapest plan, same days, no day-of repair, in each test window (Jul-Aug 2023, Nov-Dec 2023), with the 95% bootstrap interval over days used everywhere else.

- **Holds**: the interval is entirely below zero in both windows.
- **Partly holds**: in one window only.
- **Does not hold**: in neither.

## Also reported, whatever it shows

- Whether the extra cost stays within the +2% cap that λ was chosen under at CLT
- The same comparison with day-of repair on both plans
- Broken connections, crews used, crews replaced at the duty limit
- Whether the robust plan beats all 5 alternative tie-breaks of the cheapest plan
- Break-model AUC at DFW against CLT
- The λ that DFW's own calibration days would have picked (information only)

The result is published here and in the README either way.

## Limits known in advance

Same airline and same dates as CLT, and flights between DFW and CLT appear in both studies, so this is a second hub, not a fully independent replication.
