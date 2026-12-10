Benchmark: 23 synthetic citizen requests, one per sampled scheme (stratified by category), written by `openai/gpt-oss-20b` from each scheme's benefits/eligibility without naming it. Gold = that scheme. Catalogue: 3,397 schemes.

**State known (filtered to state + central)**

| System | R@1 | R@5 | R@10 | MRR@10 | nDCG@10 | ms/query |
|---|---:|---:|---:|---:|---:|---:|
| bm25 | 0.348 | 0.609 | 0.739 | 0.471 | 0.534 | 11.5 |
| dense | 0.130 | 0.565 | 0.652 | 0.300 | 0.385 | 10.2 |
| hybrid | 0.348 | 0.696 | 0.826 | 0.464 | 0.549 | 28.6 |
| hybrid+rerank | 0.304 | 0.609 | 0.696 | 0.422 | 0.488 | 16.5 |
| hybrid+ce-minilm | 0.391 | 0.826 | 0.957 | 0.585 | 0.675 | 1607.2 |
| hybrid+ce-bge | 0.478 | 0.652 | 0.870 | 0.567 | 0.637 | 7285.2 |

**State unknown (all India)**

| System | R@1 | R@5 | R@10 | MRR@10 | nDCG@10 | ms/query |
|---|---:|---:|---:|---:|---:|---:|
| bm25 | 0.217 | 0.565 | 0.696 | 0.384 | 0.458 | 21.4 |
| dense | 0.130 | 0.348 | 0.478 | 0.245 | 0.301 | 9.5 |
| hybrid | 0.348 | 0.565 | 0.609 | 0.415 | 0.461 | 27.0 |
| hybrid+rerank | 0.304 | 0.435 | 0.478 | 0.348 | 0.379 | 16.8 |
| hybrid+ce-minilm | 0.348 | 0.783 | 0.870 | 0.502 | 0.591 | 1521.6 |
| hybrid+ce-bge | 0.435 | 0.565 | 0.696 | 0.501 | 0.546 | 5914.3 |
