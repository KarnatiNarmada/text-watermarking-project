## Calibration: choosing the threshold

Unmarked calibration passages: 150. Watermarked calibration outputs: 5 (latest attempt per passage).

| Threshold | Unmarked flagged (false positives) | Watermark outputs flagged | Watermark outputs unflagged |
|---|---|---|---|
| 0.55 | 63/150 (42.0%) | 3/5 | 2/5 |
| 0.60 | 19/150 (12.7%) | 3/5 | 2/5 |
| 0.65 | 5/150 (3.3%) | 0/5 | 5/5 |
| 0.70 | 2/150 (1.3%) | 0/5 | 5/5 |

Unmarked calibration passages flagged, by length group:

| Threshold | Short (51) | Medium (48) | Long (51) |
|---|---|---|---|
| 0.55 | 19 | 22 | 22 |
| 0.60 | 6 | 8 | 5 |
| 0.65 | 3 | 0 | 2 |
| 0.70 | 2 | 0 | 0 |

### Watermarking calibration outputs

| Passage | Editor | Start | Final | Change | Words changed | Minutes | Stop reason | Usable (reviewer) |
|---|---|---|---|---|---|---|---|---|
| wm001 | Sravya | 0.619 | 0.629 | +0.010 | 1 | 17.0 | time limit | pending |
| wm002 | Sravya | 0.379 | 0.408 | +0.029 | 3 | 4.9 | finished all sentences | pending |
| wm003 | Sravya | 0.475 | 0.500 | +0.025 | 3 | 2.7 | finished all sentences | pending |
| wm004 | Narmada | 0.491 | 0.613 | +0.123 | 35 | 7.1 | finished all sentences | pending |
| wm005 | Narmada | 0.584 | 0.615 | +0.031 | 8 | 4.7 | finished all sentences | pending |

Score change from editing: min +0.010, median +0.029, max +0.123. Starting scores: min 0.379, max 0.619.
