Benchmark: 294 synthetic citizen requests, one per sampled scheme (stratified by category), written by `openai/gpt-oss-20b` from each scheme's benefits/eligibility without naming it. Gold = that scheme. Catalogue: 3,397 schemes.

**State known (filtered to state + central)**

| System | R@1 | R@5 | R@10 | MRR@10 | nDCG@10 | ms/query |
|---|---:|---:|---:|---:|---:|---:|
| bm25 | 0.469 | 0.684 | 0.748 | 0.563 | 0.608 | 13.9 |
| dense | 0.446 | 0.687 | 0.752 | 0.546 | 0.596 | 13.7 |
| hybrid | 0.517 | 0.741 | 0.796 | 0.613 | 0.657 | 23.3 |
| hybrid+rerank | 0.415 | 0.653 | 0.769 | 0.520 | 0.579 | 15.8 |
| hybrid+ce-minilm | 0.565 | 0.806 | 0.867 | 0.668 | 0.716 | 1363.8 |
| hybrid+ce-bge | 0.527 | 0.748 | 0.864 | 0.627 | 0.683 | 6665.4 |

**State unknown (all India)**

| System | R@1 | R@5 | R@10 | MRR@10 | nDCG@10 | ms/query |
|---|---:|---:|---:|---:|---:|---:|
| bm25 | 0.381 | 0.619 | 0.697 | 0.486 | 0.537 | 25.3 |
| dense | 0.401 | 0.599 | 0.684 | 0.488 | 0.534 | 12.6 |
| hybrid | 0.466 | 0.724 | 0.765 | 0.572 | 0.619 | 44.2 |
| hybrid+rerank | 0.255 | 0.497 | 0.612 | 0.354 | 0.415 | 18.5 |
| hybrid+ce-minilm | 0.551 | 0.803 | 0.840 | 0.650 | 0.696 | 1100.4 |
| hybrid+ce-bge | 0.514 | 0.718 | 0.823 | 0.602 | 0.654 | 4607.1 |
