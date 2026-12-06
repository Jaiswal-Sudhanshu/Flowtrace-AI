# FlowTrace AI — Phase 04 Counterfactual Twin Audit Report (INTERNAL ONLY)

> **WARNING — INTERNAL AUDIT ARTIFACT ONLY**: This report contains ground-truth answers, pair categories, and intervention metadata. Never expose to evaluated models.

- **Dataset ID**: `twins_ffaf547f9d0c`
- **Total Accepted Pairs**: `100` (all passed automated dual-solver, semantic, layout, and visual diff validation)
- **Gallery Sample Size**: `13` pairs spanning all three categories

| # | Pair ID | Category | Operator | Target | Diff | Question | Original Answer | Twin Answer | Sem Diff | Changed Px | Mask |
| :--- | :--- | :--- | :--- | :--- | :---: | :--- | :--- | :--- | :---: | :---: | :--- |
| 1 | `ftp_60f13e6703884b` | `answer_changing_semantic` | `bypass_availability` | `V02` | L2 | What is the minimum number of pipeline connections required to reach destination tank T02 from source tank T01 through operational components? Answer with an integer or "UNREACHABLE". | `5` | `UNREACHABLE` | 1 | 2220 | [mask](masks/mask_ftp_60f13e6703884b.png) |
| 2 | `ftp_3b257ed93d4cf2` | `answer_changing_semantic` | `direction_reversal` | `E10` | L2 | Under the depicted component operating states, which source tanks can supply flow to destination tank T03? | `['T01']` | `[]` | 1 | 660 | [mask](masks/mask_ftp_3b257ed93d4cf2.png) |
| 3 | `ftp_3bc17f92636d79` | `answer_changing_semantic` | `pump_state` | `P01` | L2 | Under the depicted component operating states, which source tanks can supply flow to destination tank T03? | `['T01']` | `[]` | 1 | 1799 | [mask](masks/mask_ftp_3bc17f92636d79.png) |
| 4 | `ftp_c6bf039aebb1e0` | `answer_changing_semantic` | `valve_state` | `V01` | L2 | Under the depicted component operating states, which source tanks can supply flow to destination tank T03? | `['T01']` | `[]` | 1 | 2196 | [mask](masks/mask_ftp_c6bf039aebb1e0.png) |
| 5 | `ftp_3212d89d80c1c3` | `answer_changing_semantic` | `bypass_availability` | `V03` | L2 | What is the minimum number of pipeline connections required to reach destination tank T02 from source tank T01 through operational components? Answer with an integer or "UNREACHABLE". | `5` | `UNREACHABLE` | 1 | 2135 | [mask](masks/mask_ftp_3212d89d80c1c3.png) |
| 6 | `ftp_bd47f3ce1d9964` | `answer_changing_semantic` | `direction_reversal` | `E01` | L4 | Ignoring component operating states, which destination tanks are reachable from source tank T01 via directed pipeline paths? | `['T04', 'T05', 'T06']` | `[]` | 1 | 902 | [mask](masks/mask_ftp_bd47f3ce1d9964.png) |
| 7 | `ftp_eaeb0f10f61ff9` | `answer_changing_semantic` | `pump_state` | `P01` | L2 | Is pump P01 depicted as on or off? | `on` | `off` | 1 | 1802 | [mask](masks/mask_ftp_eaeb0f10f61ff9.png) |
| 8 | `ftp_81e49cdaa7131e` | `answer_preserving_semantic` | `bypass_availability` | `V03` | L4 | Ignoring component operating states, which destination tanks are reachable from source tank T01 via directed pipeline paths? | `['T04', 'T05', 'T06']` | `['T04', 'T05', 'T06']` | 1 | 2253 | [mask](masks/mask_ftp_81e49cdaa7131e.png) |
| 9 | `ftp_f1c8f7fa8f1f29` | `answer_preserving_semantic` | `direction_reversal` | `E05` | L2 | Under the depicted component operating states, which source tanks can supply flow to destination tank T03? | `['T01']` | `['T01']` | 1 | 842 | [mask](masks/mask_ftp_f1c8f7fa8f1f29.png) |
| 10 | `ftp_545ab3f6386b03` | `answer_preserving_semantic` | `pump_state` | `P01` | L4 | Ignoring component operating states, which destination tanks are reachable from source tank T01 via directed pipeline paths? | `['T04', 'T05', 'T06']` | `['T04', 'T05', 'T06']` | 1 | 1838 | [mask](masks/mask_ftp_545ab3f6386b03.png) |
| 11 | `ftp_84615b8b77f804` | `appearance_only` | `font_scale` | `global` | L2 | What is the minimum number of pipeline connections required to reach destination tank T02 from source tank T01 through operational components? Answer with an integer or "UNREACHABLE". | `5` | `5` | 0 | 3801 | — |
| 12 | `ftp_c24626bb05c84a` | `appearance_only` | `stroke_weight` | `global` | L2 | Is pump P01 depicted as on or off? | `on` | `on` | 0 | 5252 | — |
| 13 | `ftp_0b61b91dcb4635` | `appearance_only` | `theme_blueprint` | `global` | L4 | Ignoring component operating states, which destination tanks are reachable from source tank T01 via directed pipeline paths? | `['T04', 'T05', 'T06']` | `['T04', 'T05', 'T06']` | 0 | 1628065 | — |
