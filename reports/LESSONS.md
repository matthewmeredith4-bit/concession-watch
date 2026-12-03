# Lessons from Shortage Watch

Written 17 Nov 2026 at the end of the build (two runs, about 65 minutes and about 45 minutes).

## What worked
- **Checking sources before designing anything.** Phase 1 found that MHRA, EMA and SPS were unusable and that monthly Tariff files only exist from Oct 2019. The model design followed the data that existed.
- **Reporting skill on "new" concessions as well as overall.** Overall precision (99%) would have been the headline and would have been misleading: four in five concessions simply roll over. The 17% figure is the honest one and is what an expert would ask for first.
- **Baselines stronger than the spec asked for.** Adding "count of concessions in the last 12 months" made the comparison harder to dismiss.
- **Scoring the holdout once, with a guard in code.** `p3_model holdout` refuses to run twice and logs the commit. When the exclusion list widened afterwards, scores were filtered instead of rescored.
- **A blind checker on a stronger model.** It found nothing wrong in the data but did find a real gap in the Takeda-family exclusion and a blind spot in the leak test. Both were worth more than the 221 field checks.
- **Exact matching only.** No fuzzy name matching meant 41 old lines stayed unmatched, and every match could be defended.
- **National totals from the NHSBSA API** instead of bulk downloads: 155 small queries in place of gigabytes.
- **Small committed audit files** (`data/audit/*.json`). The findings Doc and the dashboard were both written from them without re-reading data, which kept the second run short.
- **Checkpointing after every step.** Run 2 started from `progress.json` and the four reports and needed nothing else.

## What wasted time or went wrong
- **The `add_repo` tool named in the run instruction does not exist in these sessions.** Both runs spent a step discovering that. The repo was already attached.
- **A public source can stop answering.** CPE served the project on 16 Nov and returned 403 on 17 Nov. The planned check of the watchlist against November's part-month list could not be done. Raw caches are not kept between runs, so nothing could be re-read either.
- **The spec named a design skill that was not installed** and a dependency (Jinja2) that the repo did not have and that could not be added from this folder.
- **Reconstructing 2014–2019** took real effort and added nothing to the forecast. It was kept for the cost history only.
- **Licence-holder counts** were in the spec as a feature and were never obtainable.

## Data and method lessons
- A price concession is a pricing event. It is a proxy for supply trouble, and the name of the project overstates what is measured. Decide the name after the target is fixed.
- The published Tariff price for next month is the most useful public signal, and it is known before the month starts.
- Rare, first-time events are not predictable from price and history. Say so before a reader finds it.
- "Extra cost" needs a definition in the same sentence as the number: gross or net, list or paid, which years are estimates.
- Any feature that is a present-day snapshot (supplier counts) is look-ahead in a back-test and must stay out.
- An exclusion rule needs two tests: one on the rule's patterns and one that scans every output for the exact names the rule flagged.

## What would make the next project better
1. Put the tool and skill names in the run instruction through a dry run first, with fallbacks written in ("if `add_repo` is absent, clone directly").
2. Commit a small compressed copy of each parsed source (not the raw cache), so a later run can work when a site blocks it.
3. Decide in the spec which optional sources may be dropped without a decision entry.
4. Write the red-team section before the model, so its questions shape the evaluation.
5. Record the first-publication date of each source file where the site gives one, to allow a within-month timing test.
6. Plan a live forward test from day one: save each month's list before the outcome is known and score it a month later. This project has one such list (November 2026) waiting to be scored.
7. Ask for the three decisions earlier. The exclusion-list review in particular should not wait for the final document.
