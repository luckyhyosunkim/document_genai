# Phase 1 baseline

See the [benchmark protocol](README.md) for scoring rules and limitations.

## Corpus

| Filing | Markdown tables | Local chunks | Input tokens | Stored chunks | Stored tokens |
| --- | ---: | ---: | ---: | ---: | ---: |
| AAPL 2025 | 62 | 211 | 112,248 | 201 | 118,875 |
| AAPL 2024 | 63 | 213 | 112,978 | 203 | 120,085 |
| AAPL 2023 | 66 | 218 | 114,218 | 206 | 121,387 |
| AAPL 2022 | 63 | 215 | 114,804 | 205 | 121,668 |
| AAPL 2021 | 63 | 212 | 114,143 | 206 | 121,800 |
| MSFT 2025 | 85 | 219 | 115,779 | 251 | 125,206 |
| MSFT 2024 | 92 | 240 | 127,923 | 282 | 138,499 |
| MSFT 2023 | 90 | 232 | 123,101 | 272 | 133,362 |
| MSFT 2022 | 259 | 230 | 124,162 | 269 | 133,895 |
| MSFT 2021 | 244 | 232 | 125,175 | 272 | 134,843 |
| NVDA 2025 | 68 | 281 | 156,445 | 273 | 166,100 |
| NVDA 2024 | 66 | 296 | 164,966 | 282 | 172,477 |
| NVDA 2023 | 66 | 292 | 165,310 | 287 | 174,303 |
| NVDA 2022 | 61 | 297 | 162,739 | 274 | 167,787 |
| NVDA 2021 | 59 | 281 | 155,094 | 263 | 160,622 |
| TSLA 2025 | 79 | 324 | 179,413 | 304 | 184,621 |
| TSLA 2024 | 86 | 400 | 229,461 | 376 | 228,332 |
| TSLA 2023 | 88 | 413 | 237,590 | 387 | 237,346 |
| TSLA 2022 | 100 | 248 | 134,676 | 251 | 149,584 |
| TSLA 2021 | 108 | 269 | 147,740 | 271 | 163,449 |
| GOOGL 2025 | 185 | 321 | 179,585 | 314 | 194,950 |
| GOOGL 2024 | 184 | 313 | 178,337 | 313 | 192,509 |
| GOOGL 2023 | 182 | 304 | 171,878 | 300 | 185,287 |
| GOOGL 2022 | 178 | 293 | 167,869 | 296 | 181,312 |
| GOOGL 2021 | 183 | 304 | 171,390 | 305 | 186,891 |
| **Total** | 2,780 | 6,858 | 3,787,024 | 6,863 | 4,015,190 |

Estimated local embedding cost at $0.02 per million input tokens is $0.075740.

## Extraction and citation checks

| Filing | Type | Fixture | Text and amounts present | Citation outcome |
| --- | --- | --- | --- | --- |
| AAPL 2025 | sales | iphone25 | yes | wrong values/width |
| AAPL 2024 | repurchases | repurchase | yes | headers/units |
| AAPL 2024 | sales | iphone | yes | wrong values/width |
| AAPL 2024 | sales | mac | yes | wrong values/width |
| AAPL 2024 | sales | services | yes | wrong values/width |
| AAPL 2024 | tax | tax | yes | exact |
| AAPL 2024 | tax | tax-rate | yes | wrong values/width |
| MSFT 2025 | goodwill | goodwill25 | yes | wrong values/width |
| MSFT 2024 | segments | ms-revenue | yes | wrong values/width |
| MSFT 2024 | segments | ms-income | yes | wrong values/width |
| MSFT 2021 | layout | bullet | yes | layout as table |
| NVDA 2025 | segments | dc25 | yes | wrong label |
| NVDA 2024 | income | eps | yes | wrong label |
| NVDA 2024 | income | shares | yes | wrong label |
| NVDA 2024 | balance | assets | yes | wrong label |
| NVDA 2024 | cash-flow | termination | yes | wrong label |
| NVDA 2024 | cash-flow | receivables | yes | wrong label |
| NVDA 2024 | cash-flow | cash | yes | wrong label |
| NVDA 2024 | per-share | eps-note | yes | wrong label |
| TSLA 2025 | balance | assets25 | yes | wrong label |
| TSLA 2024 | sales | auto | yes | no highlight |
| GOOGL 2025 | sales | cloud25 | yes | no table |
| GOOGL 2024 | sales | cloud | yes | no table |
| GOOGL 2024 | sales | cloud-note | yes | no table |

## Hybrid retrieval

| Question | Issuer | FY | Type | Ranked stored chunk indexes | First direct rank | With neighbors |
| --- | --- | --- | --- | --- | ---: | ---: |
| cloud | GOOGL | 2024 | sales | 261, 96, 83, 84, 263 | 1 | 1 |
| cloud-driver | GOOGL | 2024 | narrative | 84, 85, 75, 24, 33 | 1 | 1 |
| mac | AAPL | 2024 | sales | 60, 62, 61, 96, 97 | 3 | 1 |
| repurchase | AAPL | 2024 | repurchases | 53, 55, 129, 54, 45 | 1 | 1 |
| tax | AAPL | 2024 | tax | 65, 114, 117, 77, 115 | 1 | 1 |
| ms-revenue | MSFT | 2024 | segments | 92, 204, 82, 90, 227 | miss | 1 |
| ms-income | MSFT | 2024 | segments | 92, 90, 227, 91, 93 | 1 | 1 |
| auto | TSLA | 2024 | sales | 84, 81, 91, 86, 146 | 2 | 2 |
| eps | NVDA | 2024 | income | 127, 85, 156, 230, 178 | 1 | 1 |
| assets | NVDA | 2024 | balance | 130, 203, 131, 231, 178 | 3 | 1 |
| cash | NVDA | 2024 | cash-flow | 156, 150, 100, 89, 151 | miss | 5 |
| iphone25 | AAPL | 2025 | sales | 59, 60, 61, 96, 64 | 2 | 1 |
| cloud25 | GOOGL | 2025 | sales | 84, 254, 77, 79, 145 | 3 | 3 |
| goodwill25 | MSFT | 2025 | goodwill | 162, 161, 77, 159, 81 | 2 | 1 |
| dc25 | NVDA | 2025 | segments | 21, 20, 89, 84, 226 | 5 | 5 |
| supply25 | NVDA | 2025 | narrative | 39, 40, 84, 41, 90 | 2 | 1 |
| assets25 | TSLA | 2025 | balance | 113, 109, 114, 242, 160 | 3 | 1 |

## Split summary

| Split | Financial rows present | Exact citations | Direct top 5 | With neighbors |
| --- | ---: | ---: | ---: | ---: |
| Development | 18/18 | 1/18 | 9/11 | 11/11 |
| Holdout | 5/5 | 0/5 | 6/6 | 6/6 |
| All | 23/23 | 1/23 | 15/17 | 17/17 |
