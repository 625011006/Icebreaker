# UCI school portal catalogue (roster ingestion)

Status of each UCI school's faculty-roster source, for the per-portal adapter approach in `scripts/roster/build_roster.py`.
This is the schedule-critical work: research content is solved by OpenAlex, but names + official emails must come from these portals, and each is its own stack.
Verify each portal individually - "has a WordPress API" does not imply "the API returns emails."

Legend:
- DONE - adapter written, emails obtained.
- API-NO-EMAIL - has a JSON API but email is not in the payload (needs profile-page follow-up or a different field).
- STATIC-EMAIL - plain server-rendered HTML with emails in the source (parseable, watch for bot-blocking).
- SPA/OTHER - JavaScript-rendered or non-WP; needs endpoint-sniffing or a headless browser.
- BOT-RESTRICTED - actively returns "Access Restricted" to automated requests; must be polite / may be off-limits.
- TODO - not yet investigated.

| School / portal | Host | Status | Notes |
|---|---|---|---|
| Physical Sciences | ps.uci.edu | **DONE** | WP REST `/wp/v2/fprofile`, 271 profiles, email in `acf.fprofile_cinfo`. Covers Math, Physics & Astronomy, Chemistry, Earth System Science. |
| Info & Computer Sciences (ICS/CS) | ics.uci.edu / www.ics.uci.edu | **SPA/OTHER + BOT-RESTRICTED** | Modern `ics.uci.edu` is WordPress but exposes **no** people custom-post-type. Legacy `www.ics.uci.edu/faculty/` has ~18 emails in static HTML but returns "Access Restricted" on repeat hits - needs a careful, low-rate adapter. Highest-value dept for this product; prioritize. |
| Biological Sciences | www.bio.uci.edu | **DONE** | Emails are not in the WP REST post type (`ucibiosci_faculty` has empty ACF) or on profile pages. The directory page's own endpoint `/wp-json/ucibiosci/v1/faculty` returns HTML cards with title, department and email. 244 people as of 2026-12-22: 175 current, 59 emeritus, 10 previous faculty (skipped, no email). Covers all five departments. |
| Public Health | publichealth.uci.edu | **API-NO-EMAIL** | WP `/wp/v2/cpsc_directory`, ~160 items, but email not in default fields. Needs ACF exposure or profile-page follow-up. |
| Pharmacy | pharmsci.uci.edu | **TODO (WP-ish)** | WP `/wp/v2/cpsc_directory`, ~76 items; confirm email field. |
| Nursing | nursing.uci.edu | **TODO (WP-ish)** | `/wpcom/v2/profile` seen; confirm faculty + email. |
| Engineering (Samueli) | engineering.uci.edu | **SPA/OTHER** | No usable WP JSON from a plain fetch. Needs endpoint-sniff or headless. |
| Social Sciences | socsci.uci.edu | **SPA/OTHER** | No usable WP JSON. |
| Social Ecology | socialecology.uci.edu | **SPA/OTHER** | No usable WP JSON. |
| Humanities | humanities.uci.edu | **SPA/OTHER** | wp-json root not valid JSON on fetch; investigate. |
| Business (Merage) | merage.uci.edu | **SPA/OTHER** | No usable WP JSON. |
| Education | education.uci.edu | **SPA/OTHER** | No usable WP JSON. |
| Arts (CTSA) | arts.uci.edu | **SPA/OTHER** | No usable WP JSON. |
| Law | law.uci.edu | **SPA/OTHER** | No usable WP JSON. |
| Medicine (SOM) | som.uci.edu | **SPA/OTHER** | No usable WP JSON; largest faculty body, likely the hardest. |

## Method notes
- The first-pass SPA labels are from a crude probe and are likely too pessimistic - ICS turned out to be WordPress once looked at properly. Each "SPA/OTHER" deserves a real check: inspect the page's network calls (its own backend JSON), look for `__NEXT_DATA__`/embedded JSON, or try the school's `/wp-json/` with the correct custom-post-type name before deciding a headless browser is needed.
- Respect `robots.txt` and any "Access Restricted" signal. Identify requests, keep volume low, cache aggressively (the roster changes slowly - refresh monthly, not per-run).
- Where a school aggregates its departments (like Physical Sciences), a single portal can cover several departments at once - prefer these.

## Go / no-go for all-UCI in 4 weeks
The number of SPA/OTHER portals that resist a cheap adapter is the gating variable. If, after a focused pass, several large schools (Engineering, Medicine, Social Sciences) still require bespoke headless crawlers, the pragmatic launch is the clean-API schools first (Physical Sciences + confirmed WP schools) with the rest added as adapters land - without abandoning the all-UCI end goal.
