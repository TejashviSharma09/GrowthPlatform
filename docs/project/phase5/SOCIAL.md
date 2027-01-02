# 5.3 Instagram/Facebook and content rehearsal

Migration 0018: campaign, social comment, signed event ledger and manual
attribution facts. Only demo-ig-* and demo-fb-* registered preview accounts.
No real account, social API, publishing, DM or follower data.

POST /v1/social/preview/campaigns creates idempotent weekly plan items with
published active branch offer, approved local site mapping, caption, asset
source and rights evidence, language, keyword, schedule, expiry. CTA is the
registered landing site. Owner explicitly approves; manager invokes
publish-preview for an approved due plan. Only photo is simulated; all other
formats require manual publication. Synthetic post refs never leave the app.
GET /campaigns lists ordered plan items. No calendar UI/scheduler or actual
creative asset generation. Rights evidence must be checked by owner.

Signed POST /campaigns/{id}/events identifies registered active account, fake
post and comment. Exactly one private-reply intent per matching Instagram
comment within synthetic seven-day boundary. Live and Facebook comments
are manual. Reply event can open synthetic 24h follow-up eligibility; no
second automatic message. Duplicate event body is idempotent, conflicts reject;
repeated comments with different event IDs cannot create a second intent.
Response landing_site is a registered site slug only; moving to WhatsApp
requires independent opt-in. Check actual provider policies, app review,
permissions, supported account types and current limits before any live release.

POST /campaigns/{id}/metrics records manually evidenced visit, qualified lead,
completed sale or INR minor-unit spend; unique evidence+kind prevents duplicates.
GET metrics aggregates. These are operator-entered synthetic facts, not automated
cross-platform attribution, ad platform reconciliation or verified conversion.
Migration downgrade removes social records only, use disposable DB.
