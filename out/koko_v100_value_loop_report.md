# Koko Running v1.0.0 P0 Value Loop Dry Run

- Dry run: `True`
- Live network called: `False`
- Live business actions executed: `False`
- Product layers: `soul, virtualized_skill, mcp`

## Operating Summary

### 推荐采集
- `amazon-run-v100-001` score `100`: Amazon candidate, source metrics score, risk scan, pricing, and exact same-product gate passed.; Amazon 月销量 55650，需求验证较充分。; 评分 4.6，用户反馈健康。; 产品潜力指数 82，具备继续采集价值。

### 仅供参考
- `temu-run-v100-001` score `85`: Temu 月销量 12728、累计销量 81000，可用于趋势参考。; Temu 在 v1.0.0 只能作为趋势参考，不能进入店小秘采集队列。

### 人工复核
- None.

### 放弃原因
- `amazon-run-v100-001-1688-koko-run-v100-neg-pack` score `100`: Same product type is not enough for collection; exact identity evidence has conflicts.; pack/count/bundle composition conflict: source `1` vs supplier `2`.; pack/count/bundle composition conflict: source `single running waist belt with integrated phone pocket` vs supplier `two running waist belts bundled together`.; accessories/straps/components conflict: source `adjustable waist strap, buckle, no detachable lanyard, no armband` vs supplier `two adjustable waist straps, two buckles`.; Amazon 月销量 55650，需求验证较充分。; 评分 4.6，用户反馈健康。; 产品潜力指数 82，具备继续采集价值。
- `amazon-run-v100-001-1688-koko-run-v100-neg-armband` score `100`: Same product type is not enough for collection; exact identity evidence has conflicts.; pack/count/bundle composition conflict: source `single running waist belt with integrated phone pocket` vs supplier `single armband phone holder`.; shape/silhouette/structure conflict: source `slim horizontal waist belt, centered phone pocket, side elastic belt wings` vs supplier `vertical armband pouch, not waist belt`.; closure/opening mechanism conflict: source `top zipper phone-pocket opening plus waist buckle` vs supplier `hook-and-loop arm strap plus phone sleeve opening`.; accessories/straps/components conflict: source `adjustable waist strap, buckle, no detachable lanyard, no armband` vs supplier `detachable arm strap, no waist buckle`.; phone-window/layout/geometry conflict: source `opaque front pocket, horizontal rectangular phone compartment, no clear touch window` vs supplier `clear vertical touch window`.; Amazon 月销量 55650，需求验证较充分。; 评分 4.6，用户反馈健康。; 产品潜力指数 82，具备继续采集价值。
- `amazon-run-v100-001-673765443659` score `100`: Same product type is not enough for collection; exact identity evidence has conflicts.; pack/count/bundle composition conflict: source `single running waist belt with integrated phone pocket` vs supplier `single waterproof phone pouch with lanyard`.; color combination conflict: source `black body with silver reflective strip` vs supplier `clear front, black edge seal`.; shape/silhouette/structure conflict: source `slim horizontal waist belt, centered phone pocket, side elastic belt wings` vs supplier `flat hanging pouch, no waist belt wings`.; closure/opening mechanism conflict: source `top zipper phone-pocket opening plus waist buckle` vs supplier `triple snap-lock waterproof seal`.; accessories/straps/components conflict: source `adjustable waist strap, buckle, no detachable lanyard, no armband` vs supplier `detachable neck lanyard, no waist buckle`.; phone-window/layout/geometry conflict: source `opaque front pocket, horizontal rectangular phone compartment, no clear touch window` vs supplier `clear full-front phone window, vertical rectangle`.; brand/logo/IP risk conflict: source `fixture private label text only; no visible third-party IP` vs supplier `B0BTJ68LSC user-reviewed same-use-case fixture; no auto-pass`.; Amazon 月销量 55650，需求验证较充分。; 评分 4.6，用户反馈健康。; 产品潜力指数 82，具备继续采集价值。

## Exact Same-Product Gate

- 运营口径：same product type 不是 exact same product；同用途、同类目、同关键词不能自动进入采集队列。
- 同款通过条件：包装数量、组合、颜色、轮廓结构、开口方式、配件、手机窗口布局、品牌/IP 风险字段全部一致。
- Temu 仍仅供趋势参考，不因 exact gate 或高分进入店小秘队列。
- 用户已判定 B0BTJ68LSC same-use-case 1688 候选不是同款，只能 review/reject：`https://detail.1688.com/offer/673765443659.html`, `https://detail.1688.com/offer/817147016871.html`, `https://detail.1688.com/offer/933954785549.html`
- `amazon-run-v100-001` / supplier `1688-koko-run-v100-001`: `pass`, exact_match `True`, confidence `1.0`. 同款通过：身份字段全部一致，可以进入后续 Amazon 采集候选判断。 冲突字段：none
- `amazon-run-v100-001-1688-koko-run-v100-neg-pack` / supplier `1688-koko-run-v100-neg-pack`: `reject`, exact_match `False`, confidence `0.625`. 同类不同款拦截：关键身份字段冲突，不能采集。 冲突字段：pack/count/bundle composition conflict: source `1` vs supplier `2`.; pack/count/bundle composition conflict: source `single running waist belt with integrated phone pocket` vs supplier `two running waist belts bundled together`.; accessories/straps/components conflict: source `adjustable waist strap, buckle, no detachable lanyard, no armband` vs supplier `two adjustable waist straps, two buckles`.
- `amazon-run-v100-001-1688-koko-run-v100-neg-armband` / supplier `1688-koko-run-v100-neg-armband`: `reject`, exact_match `False`, confidence `0.375`. 同类不同款拦截：关键身份字段冲突，不能采集。 冲突字段：pack/count/bundle composition conflict: source `single running waist belt with integrated phone pocket` vs supplier `single armband phone holder`.; shape/silhouette/structure conflict: source `slim horizontal waist belt, centered phone pocket, side elastic belt wings` vs supplier `vertical armband pouch, not waist belt`.; closure/opening mechanism conflict: source `top zipper phone-pocket opening plus waist buckle` vs supplier `hook-and-loop arm strap plus phone sleeve opening`.; accessories/straps/components conflict: source `adjustable waist strap, buckle, no detachable lanyard, no armband` vs supplier `detachable arm strap, no waist buckle`.; phone-window/layout/geometry conflict: source `opaque front pocket, horizontal rectangular phone compartment, no clear touch window` vs supplier `clear vertical touch window`.
- `amazon-run-v100-001-673765443659` / supplier `673765443659`: `reject`, exact_match `False`, confidence `0.125`. 同类不同款拦截：关键身份字段冲突，不能采集。 冲突字段：pack/count/bundle composition conflict: source `single running waist belt with integrated phone pocket` vs supplier `single waterproof phone pouch with lanyard`.; color combination conflict: source `black body with silver reflective strip` vs supplier `clear front, black edge seal`.; shape/silhouette/structure conflict: source `slim horizontal waist belt, centered phone pocket, side elastic belt wings` vs supplier `flat hanging pouch, no waist belt wings`.; closure/opening mechanism conflict: source `top zipper phone-pocket opening plus waist buckle` vs supplier `triple snap-lock waterproof seal`.; accessories/straps/components conflict: source `adjustable waist strap, buckle, no detachable lanyard, no armband` vs supplier `detachable neck lanyard, no waist buckle`.; phone-window/layout/geometry conflict: source `opaque front pocket, horizontal rectangular phone compartment, no clear touch window` vs supplier `clear full-front phone window, vertical rectangle`.; brand/logo/IP risk conflict: source `fixture private label text only; no visible third-party IP` vs supplier `B0BTJ68LSC user-reviewed same-use-case fixture; no auto-pass`.
- `temu-run-v100-001` / supplier `1688-koko-run-v100-001`: `not_applicable`, exact_match `False`, confidence `0.0`. 不适用：该来源不是 Amazon 采集候选。 冲突字段：none

## Visual Evidence / Contact Sheet

- Contact sheets are offline audit evidence generated from local fixture placeholders; they do not prove live image fetching is complete.
- Queue binding: Amazon candidates require `visual_gate_status=pass`; reject/review/reference_only evidence cannot enter the dry-run queue.
- `amazon-run-v100-001` / supplier `1688-koko-run-v100-001`: `pass`; contact sheet `out/contact_sheets/amazon-run-v100-001_1688-koko-run-v100-001.svg`; visual conflicts: none
- `amazon-run-v100-001-1688-koko-run-v100-neg-pack` / supplier `1688-koko-run-v100-neg-pack`: `reject`; contact sheet `out/contact_sheets/amazon-run-v100-001-1688-koko-run-v100-neg-pack_1688-koko-run-v100-neg-pack.svg`; visual conflicts: pack/count visual conflict: source `1` vs supplier `2`.; components visual conflict: source `adjustable waist strap, buckle, no detachable lanyard, no armband` vs supplier `two adjustable waist straps, two buckles`.
- `amazon-run-v100-001-1688-koko-run-v100-neg-armband` / supplier `1688-koko-run-v100-neg-armband`: `reject`; contact sheet `out/contact_sheets/amazon-run-v100-001-1688-koko-run-v100-neg-armband_1688-koko-run-v100-neg-armband.svg`; visual conflicts: silhouette visual conflict: source `slim horizontal waist belt, centered phone pocket, side elastic belt wings` vs supplier `vertical armband pouch, not waist belt`.; closure visual conflict: source `top zipper phone-pocket opening plus waist buckle` vs supplier `hook-and-loop arm strap plus phone sleeve opening`.; components visual conflict: source `adjustable waist strap, buckle, no detachable lanyard, no armband` vs supplier `detachable arm strap, no waist buckle`.; phone-window visual conflict: source `opaque front pocket, horizontal rectangular phone compartment, no clear touch window` vs supplier `clear vertical touch window`.
- `amazon-run-v100-001-673765443659` / supplier `673765443659`: `reject`; contact sheet `out/contact_sheets/amazon-run-v100-001-673765443659_673765443659.svg`; visual conflicts: color visual conflict: source `black body with silver reflective strip` vs supplier `clear front, black edge seal`.; silhouette visual conflict: source `slim horizontal waist belt, centered phone pocket, side elastic belt wings` vs supplier `flat hanging pouch, no waist belt wings`.; closure visual conflict: source `top zipper phone-pocket opening plus waist buckle` vs supplier `triple snap-lock waterproof seal`.; components visual conflict: source `adjustable waist strap, buckle, no detachable lanyard, no armband` vs supplier `detachable neck lanyard, no waist buckle`.; phone-window visual conflict: source `opaque front pocket, horizontal rectangular phone compartment, no clear touch window` vs supplier `clear full-front phone window, vertical rectangle`.
- `temu-run-v100-001` / supplier `1688-koko-run-v100-001`: `reference_only`; contact sheet `out/contact_sheets/temu-run-v100-001_1688-koko-run-v100-001.svg`; visual conflicts: Temu visual evidence is reference_only and cannot enter queue.

## Decisions

### amazon-run-v100-001

- Source platform: `amazon`
- Listing policy: `listing_candidate`
- Collection eligibility: `eligible`
- Queue eligible: `True`
- Score: `100`
- Exact gate: `pass`
- Exact match: `True`
- Exact gate confidence: `1.0`
- Exact gate decision effect: `pass_allowed`
- Exact gate mismatches: none
- Visual gate: `pass`
- Contact sheet: `out/contact_sheets/amazon-run-v100-001_1688-koko-run-v100-001.svg`
- Visual mismatches: none
- Decision: `pass`
- Operational judgment: **推荐采集**
- Next action: `collect_to_dianxiaomi_dry_run`
- Risk flags: `none`
- Score breakdown: `{"metrics_source": "source_metrics", "monthly_sales": 15, "monthly_revenue": 12, "rating": 12, "review_count": 8, "fulfillment_method": 8, "fba_fee": 6, "category_fit": 8, "price": 8, "has_aplus": 5, "potential_index": 18}`
- Reasons: Amazon candidate, source metrics score, risk scan, pricing, and exact same-product gate passed.; Amazon 月销量 55650，需求验证较充分。; 评分 4.6，用户反馈健康。; 产品潜力指数 82，具备继续采集价值。

### amazon-run-v100-001-1688-koko-run-v100-neg-pack

- Source platform: `amazon`
- Listing policy: `listing_candidate`
- Collection eligibility: `not_eligible`
- Queue eligible: `False`
- Score: `100`
- Exact gate: `reject`
- Exact match: `False`
- Exact gate confidence: `0.625`
- Exact gate decision effect: `reject_required`
- Exact gate mismatches: pack/count/bundle composition conflict: source `1` vs supplier `2`.; pack/count/bundle composition conflict: source `single running waist belt with integrated phone pocket` vs supplier `two running waist belts bundled together`.; accessories/straps/components conflict: source `adjustable waist strap, buckle, no detachable lanyard, no armband` vs supplier `two adjustable waist straps, two buckles`.
- Visual gate: `reject`
- Contact sheet: `out/contact_sheets/amazon-run-v100-001-1688-koko-run-v100-neg-pack_1688-koko-run-v100-neg-pack.svg`
- Visual mismatches: pack/count visual conflict: source `1` vs supplier `2`.; components visual conflict: source `adjustable waist strap, buckle, no detachable lanyard, no armband` vs supplier `two adjustable waist straps, two buckles`.
- Decision: `reject`
- Operational judgment: **放弃**
- Next action: `do_not_collect`
- Risk flags: `none`
- Score breakdown: `{"metrics_source": "source_metrics", "monthly_sales": 15, "monthly_revenue": 12, "rating": 12, "review_count": 8, "fulfillment_method": 8, "fba_fee": 6, "category_fit": 8, "price": 8, "has_aplus": 5, "potential_index": 18}`
- Reasons: Same product type is not enough for collection; exact identity evidence has conflicts.; pack/count/bundle composition conflict: source `1` vs supplier `2`.; pack/count/bundle composition conflict: source `single running waist belt with integrated phone pocket` vs supplier `two running waist belts bundled together`.; accessories/straps/components conflict: source `adjustable waist strap, buckle, no detachable lanyard, no armband` vs supplier `two adjustable waist straps, two buckles`.; Amazon 月销量 55650，需求验证较充分。; 评分 4.6，用户反馈健康。; 产品潜力指数 82，具备继续采集价值。

### amazon-run-v100-001-1688-koko-run-v100-neg-armband

- Source platform: `amazon`
- Listing policy: `listing_candidate`
- Collection eligibility: `not_eligible`
- Queue eligible: `False`
- Score: `100`
- Exact gate: `reject`
- Exact match: `False`
- Exact gate confidence: `0.375`
- Exact gate decision effect: `reject_required`
- Exact gate mismatches: pack/count/bundle composition conflict: source `single running waist belt with integrated phone pocket` vs supplier `single armband phone holder`.; shape/silhouette/structure conflict: source `slim horizontal waist belt, centered phone pocket, side elastic belt wings` vs supplier `vertical armband pouch, not waist belt`.; closure/opening mechanism conflict: source `top zipper phone-pocket opening plus waist buckle` vs supplier `hook-and-loop arm strap plus phone sleeve opening`.; accessories/straps/components conflict: source `adjustable waist strap, buckle, no detachable lanyard, no armband` vs supplier `detachable arm strap, no waist buckle`.; phone-window/layout/geometry conflict: source `opaque front pocket, horizontal rectangular phone compartment, no clear touch window` vs supplier `clear vertical touch window`.
- Visual gate: `reject`
- Contact sheet: `out/contact_sheets/amazon-run-v100-001-1688-koko-run-v100-neg-armband_1688-koko-run-v100-neg-armband.svg`
- Visual mismatches: silhouette visual conflict: source `slim horizontal waist belt, centered phone pocket, side elastic belt wings` vs supplier `vertical armband pouch, not waist belt`.; closure visual conflict: source `top zipper phone-pocket opening plus waist buckle` vs supplier `hook-and-loop arm strap plus phone sleeve opening`.; components visual conflict: source `adjustable waist strap, buckle, no detachable lanyard, no armband` vs supplier `detachable arm strap, no waist buckle`.; phone-window visual conflict: source `opaque front pocket, horizontal rectangular phone compartment, no clear touch window` vs supplier `clear vertical touch window`.
- Decision: `reject`
- Operational judgment: **放弃**
- Next action: `do_not_collect`
- Risk flags: `none`
- Score breakdown: `{"metrics_source": "source_metrics", "monthly_sales": 15, "monthly_revenue": 12, "rating": 12, "review_count": 8, "fulfillment_method": 8, "fba_fee": 6, "category_fit": 8, "price": 8, "has_aplus": 5, "potential_index": 18}`
- Reasons: Same product type is not enough for collection; exact identity evidence has conflicts.; pack/count/bundle composition conflict: source `single running waist belt with integrated phone pocket` vs supplier `single armband phone holder`.; shape/silhouette/structure conflict: source `slim horizontal waist belt, centered phone pocket, side elastic belt wings` vs supplier `vertical armband pouch, not waist belt`.; closure/opening mechanism conflict: source `top zipper phone-pocket opening plus waist buckle` vs supplier `hook-and-loop arm strap plus phone sleeve opening`.; accessories/straps/components conflict: source `adjustable waist strap, buckle, no detachable lanyard, no armband` vs supplier `detachable arm strap, no waist buckle`.; phone-window/layout/geometry conflict: source `opaque front pocket, horizontal rectangular phone compartment, no clear touch window` vs supplier `clear vertical touch window`.; Amazon 月销量 55650，需求验证较充分。; 评分 4.6，用户反馈健康。; 产品潜力指数 82，具备继续采集价值。

### amazon-run-v100-001-673765443659

- Source platform: `amazon`
- Listing policy: `listing_candidate`
- Collection eligibility: `not_eligible`
- Queue eligible: `False`
- Score: `100`
- Exact gate: `reject`
- Exact match: `False`
- Exact gate confidence: `0.125`
- Exact gate decision effect: `reject_required`
- Exact gate mismatches: pack/count/bundle composition conflict: source `single running waist belt with integrated phone pocket` vs supplier `single waterproof phone pouch with lanyard`.; color combination conflict: source `black body with silver reflective strip` vs supplier `clear front, black edge seal`.; shape/silhouette/structure conflict: source `slim horizontal waist belt, centered phone pocket, side elastic belt wings` vs supplier `flat hanging pouch, no waist belt wings`.; closure/opening mechanism conflict: source `top zipper phone-pocket opening plus waist buckle` vs supplier `triple snap-lock waterproof seal`.; accessories/straps/components conflict: source `adjustable waist strap, buckle, no detachable lanyard, no armband` vs supplier `detachable neck lanyard, no waist buckle`.; phone-window/layout/geometry conflict: source `opaque front pocket, horizontal rectangular phone compartment, no clear touch window` vs supplier `clear full-front phone window, vertical rectangle`.; brand/logo/IP risk conflict: source `fixture private label text only; no visible third-party IP` vs supplier `B0BTJ68LSC user-reviewed same-use-case fixture; no auto-pass`.
- Visual gate: `reject`
- Contact sheet: `out/contact_sheets/amazon-run-v100-001-673765443659_673765443659.svg`
- Visual mismatches: color visual conflict: source `black body with silver reflective strip` vs supplier `clear front, black edge seal`.; silhouette visual conflict: source `slim horizontal waist belt, centered phone pocket, side elastic belt wings` vs supplier `flat hanging pouch, no waist belt wings`.; closure visual conflict: source `top zipper phone-pocket opening plus waist buckle` vs supplier `triple snap-lock waterproof seal`.; components visual conflict: source `adjustable waist strap, buckle, no detachable lanyard, no armband` vs supplier `detachable neck lanyard, no waist buckle`.; phone-window visual conflict: source `opaque front pocket, horizontal rectangular phone compartment, no clear touch window` vs supplier `clear full-front phone window, vertical rectangle`.
- Decision: `reject`
- Operational judgment: **放弃**
- Next action: `do_not_collect`
- Risk flags: `none`
- Score breakdown: `{"metrics_source": "source_metrics", "monthly_sales": 15, "monthly_revenue": 12, "rating": 12, "review_count": 8, "fulfillment_method": 8, "fba_fee": 6, "category_fit": 8, "price": 8, "has_aplus": 5, "potential_index": 18}`
- Reasons: Same product type is not enough for collection; exact identity evidence has conflicts.; pack/count/bundle composition conflict: source `single running waist belt with integrated phone pocket` vs supplier `single waterproof phone pouch with lanyard`.; color combination conflict: source `black body with silver reflective strip` vs supplier `clear front, black edge seal`.; shape/silhouette/structure conflict: source `slim horizontal waist belt, centered phone pocket, side elastic belt wings` vs supplier `flat hanging pouch, no waist belt wings`.; closure/opening mechanism conflict: source `top zipper phone-pocket opening plus waist buckle` vs supplier `triple snap-lock waterproof seal`.; accessories/straps/components conflict: source `adjustable waist strap, buckle, no detachable lanyard, no armband` vs supplier `detachable neck lanyard, no waist buckle`.; phone-window/layout/geometry conflict: source `opaque front pocket, horizontal rectangular phone compartment, no clear touch window` vs supplier `clear full-front phone window, vertical rectangle`.; brand/logo/IP risk conflict: source `fixture private label text only; no visible third-party IP` vs supplier `B0BTJ68LSC user-reviewed same-use-case fixture; no auto-pass`.; Amazon 月销量 55650，需求验证较充分。; 评分 4.6，用户反馈健康。; 产品潜力指数 82，具备继续采集价值。

### temu-run-v100-001

- Source platform: `temu`
- Listing policy: `reference_only`
- Collection eligibility: `not_eligible`
- Queue eligible: `False`
- Score: `85`
- Exact gate: `not_applicable`
- Exact match: `False`
- Exact gate confidence: `0.0`
- Exact gate decision effect: `reference_only`
- Exact gate mismatches: none
- Visual gate: `reference_only`
- Contact sheet: `out/contact_sheets/temu-run-v100-001_1688-koko-run-v100-001.svg`
- Visual mismatches: Temu visual evidence is reference_only and cannot enter queue.
- Decision: `reference_only`
- Operational judgment: **仅供参考**
- Next action: `trend_report_only`
- Risk flags: `temu_reference_only`
- Score breakdown: `{"metrics_source": "trend_metrics", "monthly_sales": 18, "monthly_revenue": 12, "monthly_sales_growth": 5, "cumulative_sales": 10, "managed_type": 8, "rating": 10, "review_count": 6, "category_fit": 8, "price": 8}`
- Reasons: Temu 月销量 12728、累计销量 81000，可用于趋势参考。; Temu 在 v1.0.0 只能作为趋势参考，不能进入店小秘采集队列。

## Dianxiaomi Dry-Run Queue

- Queued count: `1`
- Queued `amazon-run-v100-001`: 1688 price `20.0`, multiplier `2.5` to `3.0`, suggested `50.0` to `60.0`
- Rejected `amazon-run-v100-001-1688-koko-run-v100-neg-pack`: Decision is reject, not pass.
- Rejected `amazon-run-v100-001-1688-koko-run-v100-neg-armband`: Decision is reject, not pass.
- Rejected `amazon-run-v100-001-673765443659`: Decision is reject, not pass.
- Rejected `temu-run-v100-001`: Only Amazon listing candidates can enter Dianxiaomi queue.

## Temu Cross Validation

- Temu filter matched rules: `logic_1_new_1m`
- Temu listing policy: `reference_only`
- Temu collection eligibility: `not_eligible`
- Aliprice reverse lookup status: `matched`
- Collection target platform: `amazon`

## Business Conclusion

P0 proves a SOUL + virtualized SKILL + MCP product skeleton, not a bare MCP.
