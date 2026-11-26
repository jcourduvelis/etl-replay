| # | Defect | Kind | Defective rows | Tests before fix | Tests added with fix | PK | FK | Natural key | Row count (oracle) | Row review, n=60 pooled | Shuffle |
|---|---|---|---|---|---|---|---|---|---|---|---|
| E1 | unit mapping omitted | sparse | 36 | missed | caught | missed | missed | missed | missed | 0.29 | missed (0/5) |
| E2 | 0 vs NULL (convention) | whole-column | 3195 | missed | missed | missed | missed | missed | missed | 1.00 | missed (0/5) |
| E3 | type/specialty/zip/0-vs-NULL | whole-column | 3681 | missed | caught | missed | missed | missed | missed | 1.00 | missed (0/5) |
| E4 | join fan-out duplicates | sparse | 58 | missed | missed | missed | missed | caught, over noisy baseline | caught | 0.07 (50/58 rows are exact copies) | missed (0/5) |
| E5 | timestamp-vs-date join | sparse | 143; up to 157 in some orders (3 runs) | missed | missed | missed | missed | missed | missed | 0.78 | n/a: E8 also present |
| E6 | 0 vs NULL (drug) | whole-column | 663 | missed | missed (flips unrelated) | missed | missed | missed | missed | 1.00 | n/a: E8 also present |
| E7 | datetime typed as date | whole-column | 6549 | missed | missed | missed | missed | caught | caught | 1.00 | n/a: E8 also present |
| E8 | order-dependent ROW_NUMBER ties | sparse | 0-28 per order | missed (425/425 pass on order 0; 425/425 pass on order 1, whose content differs in 26 rows) | n/a | missed | missed | missed | varies 1-2 rows; needs exact expected count | not assessable | **caught (18/20)** |

Row review = probability a uniform sample of 60 rows from the whole database contains a visibly wrong row, perfect reviewer.
Row count (oracle) = count differs from the fixed version; an upper bound on count reconciliation.
Natural key = increase in duplicates under documented keys vs the fixed version; keys also fire on correct output (see NOTES.md).
Shuffle 'n/a: E8 also present' = the buggy revision is in E8's window, so shuffle sensitivity there reflects E8, not this defect.
Scope: 8 replayed defects in one ETL (dbt-synthea), 27 synthetic patients. Not a general claim about ETL validation.
