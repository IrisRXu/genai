# DABstep demo results

## Labeled development tasks

| Condition | Easy | Hard | Correct | Completed | Calls | Tokens | Seconds | Est. USD/correct |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| A1 | 1/3 | 2/7 | 3/10 | 9 | 10 | 88,233 | 42 | $0.015 |
| A2 | 1/3 | 2/7 | 3/10 | 8 | 36 | 421,528 | 123 | $0.059 |
| A2+memory | 1/3 | 3/7 | 4/10 | 10 | 32 | 528,614 | 110 | $0.052 |
| A4 | 1/3 | 1/7 | 2/10 | 8 | 39 | 394,134 | 147 | $0.080 |
| A4+memory | 1/3 | 2/7 | 3/10 | 7 | 40 | 604,000 | 133 | $0.081 |
| A5+memory | 1/3 | 1/7 | 2/10 | 7 | 47 | 712,371 | 148 | $0.130 |

Each condition ran once per task. Development cases informed design. Small paired differences are exploratory.

| Change | Newly correct IDs | Newly incorrect IDs |
|---|---|---|
| A2 → A2+memory | 1681 | — |
| A2 → A4 | — | 1464 |
| A4 → A4+memory | 1464, 1753 | 1305 |
| A4+memory → A5+memory | — | 1753 |

## Frozen manipulation pilot and expansion estimate

| Condition | Completed / attempted | Input tokens | Output tokens | Pilot USD | Remaining USD | Serial hours remaining |
|---|---:|---:|---:|---:|---:|---:|
| A1 | 25/30 | 241,477 | 19,509 | $0.12 | $1.85 | 0.43 |
| A2 | 27/30 | 1,049,691 | 44,598 | $0.43 | $6.95 | 1.33 |
| A2+memory | 24/30 | 1,490,641 | 53,821 | $0.58 | $9.30 | 1.48 |
| A4 | 29/30 | 1,115,034 | 43,372 | $0.44 | $6.83 | 1.28 |
| A4+memory | 25/30 | 1,659,807 | 50,454 | $0.62 | $9.59 | 1.36 |

Five remaining runs together project to **$34.51 and 5.9 serial hours**. Pilot accuracy is withheld. Estimates weight Easy and Hard separately. The pilot excluded lookup questions and is not representative within every stratum.

Estimates use uncached global standard Gemini 3.5 Flash-Lite text rates of $0.30/M input and $2.50/M output. Actual billing, caching, rate limits and run time can differ. [Google pricing](https://cloud.google.com/model-garden/pricing).
