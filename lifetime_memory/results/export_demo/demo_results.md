# Offline fixture: does the target memory survive each canvas condition?

10 probes (5 masked, 5 control), weekly dev. 'hidden' = update session removed (our export); 'full' = every session up to the question date. Fixture facts come from our own add/update/delete rules, not from a model. Retrieval is the harness's FactCanvas.retrieve, query = question text, 2048-token budget, top_k 8.

| class | history | condition | target memory kept | mean stored records | mean retained in reader context |
|---|---|---|---|---|---|
| masked | hidden | C0 | 5/5 | 18.6 | 7.4 |
| masked | hidden | C1 | 5/5 | 14.2 | 6.6 |
| masked | hidden | C2 | 5/5 | 18.6 | 5.8 |
| masked | hidden | C3 | 5/5 | 18.6 | 7.4 |
| masked | full | C0 | 5/5 | 95.0 | 12.6 |
| masked | full | C1 | 0/5 | 47.0 | 8.0 |
| masked | full | C2 | 0/5 | 95.0 | 3.4 |
| masked | full | C3 | 5/5 | 95.0 | 12.6 |
| control | hidden | C0 | 5/5 | 18.6 | 7.0 |
| control | hidden | C1 | 5/5 | 14.2 | 6.6 |
| control | hidden | C2 | 5/5 | 18.6 | 6.2 |
| control | hidden | C3 | 5/5 | 18.6 | 7.0 |
| control | full | C0 | 5/5 | 95.0 | 8.8 |
| control | full | C1 | 5/5 | 47.0 | 8.0 |
| control | full | C2 | 5/5 | 95.0 | 4.6 |
| control | full | C3 | 5/5 | 95.0 | 8.8 |

Planner modes across rows: {"current": 56, "as_of": 24}
