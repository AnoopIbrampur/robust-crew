- **test summer** (62 days): with no repair, the selected soft-robust plan cuts crew-caused delay from 733 to 449 min/day (-39%; paired Δ -285 [-364, -213]) and broken connections from 54.4 to 45.2 for +9.0 crews/day. Reactive repair alone takes the baseline to 358 min/day; robust planning plus repair reaches 279 (paired Δ vs repair alone -79 [-132, -37] min/day).
- **test winter** (61 days): with no repair, the selected soft-robust plan cuts crew-caused delay from 331 to 175 min/day (-47%; paired Δ -156 [-204, -112]) and broken connections from 26.7 to 20.3 for +7.4 crews/day. Reactive repair alone takes the baseline to 134 min/day; robust planning plus repair reaches 107 (paired Δ vs repair alone -27 [-45, -10] min/day).

- **Operations features barely help.** The morning-of model's AUC gain over the planning model: test summer +0.031, test winter +0.005.
- **Morning re-solve (test summer)**, the one repair step that uses operations probabilities: Δ crew-caused delay vs no re-solve -66.1 [-115.7, -21.0] min/day on the baseline plan and -15.2 [-33.3, +2.8] on the selected soft plan (each without reactive repair). Reactive repair, which drives the headline effect, does not use the model's probabilities.
- **Morning re-solve (test winter)**, the one repair step that uses operations probabilities: Δ crew-caused delay vs no re-solve -44.1 [-75.5, -19.0] min/day on the baseline plan and +10.2 [-1.3, +29.9] on the selected soft plan (each without reactive repair). Reactive repair, which drives the headline effect, does not use the model's probabilities.
- **Excluding Thanksgiving (test winter, 60 days):** soft vs baseline Δ delay -158.1 [-206.8, -113.6]; soft + repair vs baseline + repair -27.1 [-46.1, -10.3] min/day.
- **Baseline tie-breaking (test summer):** re-solving the baseline with 5 different choices among cost-tied optima gives mean crew-caused delay between 725 and 762 min/day (largest cost difference 0.00 pay hours, i.e. equally cheap). The selected soft plan's 449 beats every one of them, so its gain is more than lucky tie-breaking; but part of the cheap low-λ gain is simply choosing well among schedules that cost the same.
- **Baseline tie-breaking (test winter):** re-solving the baseline with 5 different choices among cost-tied optima gives mean crew-caused delay between 311 and 340 min/day (largest cost difference 0.00 pay hours, i.e. equally cheap). The selected soft plan's 175 beats every one of them, so its gain is more than lucky tie-breaking; but part of the cheap low-λ gain is simply choosing well among schedules that cost the same.

![Trade-off curve](figures/tradeoff.png)

![Worst-weather days](figures/worst_days.png)

<details><summary>Full tables with confidence intervals</summary>

Carried over unchanged from CLT: soft λ = 4 (largest delay reduction with cost ≤ +2%); hard θ = 0.5.

Means per day with 95% bootstrap intervals over days in brackets; (Δ ...) is the paired difference vs the no-repair baseline on the same days, with its 95% interval. Hard robust is evaluated only on days it was feasible (its mean is over those days). Repair = reactive repair (idle-crew swaps + up to 4 reserves); reserves called count as crews used, but the cost column excludes reserve pay (reserves are on standby payroll either way). Intervals over very few days are unreliable.

**All test days, test summer**

| Metric | Baseline | Best soft (Δ) | Best hard, paired days (Δ) | Baseline + repair (Δ) | Best soft + repair (Δ) |
|---|---|---|---|---|---|
| Crews used | 216.8 [214.6, 218.6] | 225.8 (+9.0 [+8.4, +9.5]) | 175.0 (+0.0 [+nan, +nan]) | 219.5 (+2.7 [+2.4, +3.1]) | 227.1 (+10.3 [+9.6, +10.9]) |
| Cost (pay hours) | 2342.2 [2313.8, 2365.7] | 2382.1 (+40.0 [+37.5, +42.5]) | 1817.9 (+0.0 [+nan, +nan]) | 2342.2 (+0.0 [+0.0, +0.0]) | 2382.1 (+40.0 [+37.5, +42.4]) |
| Crew-caused delay (min) | 733.1 [595.5, 887.9] | 448.6 (-284.6 [-363.9, -212.7]) | 20.0 (+0.0 [+nan, +nan]) | 358.5 (-374.6 [-447.7, -307.8]) | 279.3 (-453.8 [-551.4, -364.5]) |
| Broken crew connections | 54.4 [48.2, 61.6] | 45.2 (-9.2 [-10.5, -8.0]) | 17.0 (+0.0 [+nan, +nan]) | 49.0 (-5.4 [-6.1, -4.7]) | 42.8 (-11.6 [-13.1, -10.1]) |
| Crews replaced at duty limit | 14.2 [12.9, 15.6] | 13.3 (-0.9 [-1.5, -0.4]) | 3.0 (+0.0 [+nan, +nan]) | 12.5 (-1.7 [-2.0, -1.4]) | 12.5 (-1.7 [-2.3, -1.2]) |
| Duty overruns in the air | 2.0 [1.6, 2.5] | 1.9 (-0.1 [-0.4, +0.2]) | 2.0 (+0.0 [+nan, +nan]) | 1.9 (-0.1 [-0.2, -0.1]) | 1.9 (-0.1 [-0.4, +0.1]) |

Days: 62; hard feasible on 1 (2%).

**All test days, test winter**

| Metric | Baseline | Best soft (Δ) | Best hard, paired days (Δ) | Baseline + repair (Δ) | Best soft + repair (Δ) |
|---|---|---|---|---|---|
| Crews used | 197.3 [188.1, 204.5] | 204.7 (+7.4 [+6.4, +8.5]) | 183.4 (+0.2 [+0.0, +0.3]) | 199.1 (+1.8 [+1.5, +2.2]) | 205.3 (+8.1 [+7.0, +9.1]) |
| Cost (pay hours) | 2129.5 [2026.9, 2217.5] | 2163.2 (+33.6 [+29.3, +38.0]) | 1965.3 (+0.8 [+0.2, +1.5]) | 2129.5 (+0.0 [+0.0, +0.0]) | 2163.2 (+33.6 [+29.3, +38.0]) |
| Crew-caused delay (min) | 330.7 [259.3, 411.9] | 175.2 (-155.5 [-203.8, -111.8]) | 216.7 (-30.2 [-68.6, -0.8]) | 134.1 (-196.6 [-254.2, -142.6]) | 107.4 (-223.2 [-285.1, -166.1]) |
| Broken crew connections | 26.7 [23.4, 30.2] | 20.3 (-6.4 [-7.5, -5.3]) | 21.8 (-0.0 [-0.8, +0.6]) | 23.3 (-3.3 [-4.0, -2.7]) | 19.1 (-7.5 [-8.8, -6.3]) |
| Crews replaced at duty limit | 6.1 [5.2, 7.1] | 5.9 (-0.2 [-0.6, +0.1]) | 4.5 (-0.1 [-0.6, +0.3]) | 5.4 (-0.7 [-0.9, -0.5]) | 5.5 (-0.7 [-1.1, -0.2]) |
| Duty overruns in the air | 2.3 [1.8, 2.9] | 2.4 (+0.1 [-0.2, +0.4]) | 2.0 (+0.0 [-0.3, +0.2]) | 2.2 (-0.1 [-0.2, -0.0]) | 2.4 (+0.1 [-0.2, +0.4]) |

Days: 61; hard feasible on 24 (39%).

**10 worst-weather days, test summer**

| Metric | Baseline | Best soft (Δ) | Best hard, paired days (Δ) | Baseline + repair (Δ) | Best soft + repair (Δ) |
|---|---|---|---|---|---|
| Crews used | 219.7 [217.7, 221.4] | 229.7 (+10.0 [+8.9, +11.1]) | n/a | 223.2 (+3.5 [+2.8, +4.0]) | 231.3 (+11.6 [+10.6, +12.6]) |
| Cost (pay hours) | 2365.7 [2342.1, 2383.3] | 2411.0 (+45.3 [+40.1, +51.0]) | n/a | 2365.7 (+0.0 [+0.0, +0.0]) | 2411.0 (+45.3 [+40.2, +50.9]) |
| Crew-caused delay (min) | 1290.0 [794.7, 1842.9] | 774.9 (-515.1 [-802.5, -255.3]) | n/a | 793.0 (-497.0 [-712.0, -324.5]) | 596.9 (-693.1 [-1025.6, -387.6]) |
| Broken crew connections | 89.4 [69.0, 117.5] | 75.8 (-13.6 [-16.7, -10.9]) | n/a | 83.2 (-6.2 [-7.5, -4.8]) | 73.4 (-16.0 [-19.8, -12.6]) |
| Crews replaced at duty limit | 20.1 [16.8, 23.7] | 17.8 (-2.3 [-3.7, -1.0]) | n/a | 17.5 (-2.6 [-3.2, -2.0]) | 16.5 (-3.6 [-5.1, -2.2]) |
| Duty overruns in the air | 2.2 [1.1, 3.6] | 2.1 (-0.1 [-0.9, +0.6]) | n/a | 2.0 (-0.2 [-0.5, +0.0]) | 2.0 (-0.2 [-1.1, +0.6]) |

Days: 10.

**10 worst-weather days, test winter**

| Metric | Baseline | Best soft (Δ) | Best hard, paired days (Δ) | Baseline + repair (Δ) | Best soft + repair (Δ) |
|---|---|---|---|---|---|
| Crews used | 210.5 [199.4, 219.3] | 218.7 (+8.2 [+6.0, +10.8]) | 215.0 (+0.2 [+0.0, +0.8]) | 213.7 (+3.2 [+2.5, +3.8]) | 220.1 (+9.6 [+7.8, +11.7]) |
| Cost (pay hours) | 2286.0 [2149.8, 2391.4] | 2322.5 (+36.5 [+26.6, +48.2]) | 2337.7 (+1.0 [+0.0, +3.0]) | 2286.0 (+0.0 [+0.0, +0.0]) | 2322.5 (+36.5 [+26.5, +47.9]) |
| Crew-caused delay (min) | 706.9 [475.5, 934.6] | 409.1 (-297.8 [-374.1, -209.4]) | 582.5 (-158.0 [-283.5, -32.5]) | 285.6 (-421.3 [-583.3, -277.0]) | 202.1 (-504.8 [-668.4, -346.3]) |
| Broken crew connections | 44.1 [35.1, 53.9] | 32.8 (-11.3 [-13.5, -9.0]) | 48.5 (-1.0 [-3.5, +1.0]) | 38.2 (-5.9 [-6.9, -4.8]) | 30.2 (-13.9 [-16.8, -10.9]) |
| Crews replaced at duty limit | 9.6 [7.3, 11.8] | 8.8 (-0.8 [-1.9, +0.1]) | 9.2 (-0.8 [-3.0, +1.2]) | 8.1 (-1.5 [-2.0, -1.0]) | 7.8 (-1.8 [-2.9, -0.6]) |
| Duty overruns in the air | 3.7 [1.8, 5.9] | 4.3 (+0.6 [-0.3, +1.5]) | 3.5 (-0.5 [-2.2, +0.8]) | 3.2 (-0.5 [-1.0, +0.0]) | 4.3 (+0.6 [-0.2, +1.5]) |

Days: 10; hard feasible on 4 (40%).

</details>

**Does robust planning add anything once repair exists?** Best soft + repair minus baseline + repair, paired by day (crew-caused delay, min/day; broken connections/day):

| Window | Days | Δ delay | Δ broken connections | Δ crews used |
|---|---|---|---|---|
| test summer | 62 | -79.2 [-131.9, -36.7] | -6.2 [-7.3, -5.2] | +7.5 [+7.0, +8.1] |
| test winter | 61 | -26.7 [-45.2, -9.8] | -4.2 [-5.0, -3.4] | +6.2 [+5.2, +7.2] |
| test summer (worst-weather days) | 10 | -196.1 [-439.8, -7.9] | -9.8 [-12.7, -7.4] | +8.1 [+6.8, +9.4] |
| test winter (worst-weather days) | 10 | -83.5 [-167.3, -20.3] | -8.0 [-10.2, -5.9] | +6.4 [+4.4, +8.5] |
