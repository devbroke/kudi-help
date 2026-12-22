**English** · [Русский](../ru/ROADMAP.md) · [ქართული](../ka/ROADMAP.md)

# Roadmap

Straylink is a help router and a directory. A map is secondary and closed. The mission is record-keeping, treatment, rehoming, finding lost animals, legal help and documenting captures. The project does not mobilise people to physically resist captures. Every step must follow [THREAT_MODEL](THREAT_MODEL.md).

Status: ✅ done · 🚧 in progress · ⏳ planned · 👤 needs a human decision or action

## Phase 0. Preparation

- 👤 Consult a Georgian lawyer: is a platform or bot an "organisation of obstruction"? Do the grants and foreign-influence laws apply to an open-source project and its contributors? Exact dates of the 2,000 GEL fine and the criminal article.
- 👤 Talk to 2–3 organisations (Catebi, D.O.G., Animal Project, Zero Strays) and get written consent for their cards.
- ✅ Pseudonymous author infrastructure: separate GitHub account, commits in UTC without personal data.
- ✅ Threat model and data rules ([THREAT_MODEL](THREAT_MODEL.md)).
- 👤 Native-speaker review of all Georgian texts.

## Phase 1. Directory and law guide

- ✅ Static website in three languages: directory with filters, 2027 law guide, privacy page.
- ✅ Telegram bot that routes a person to an organisation and stores nothing.
- ✅ Trilingual documentation, English by default; CI with tests and a site build.
- ✅ Documentation on the website with a language switcher; "How to help" page.
- ✅ Publish the website on GitHub Pages under the project account.
- ✅ City-level map of where organisations work, without tiles or third-party requests.
- ✅ Vet clinics in Tbilisi, Batumi and Kutaisi with public clinic addresses only (from public listings, not yet confirmed by the clinics).

## Phase 2. Intake of reports

- ✅ The bot accepts a report (situation, district, species, optional photo) and forwards it to the matching partner organisation's private chat. Nothing is published. The organisation can reply through the bot if the person allowed it.
- ✅ No phone number requested, Telegram user id used only as a salted hash for rate limits, EXIF removed from photos, coordinates and map links removed, location pins refused. Nothing is written to disk.
- ✅ Optional storage of report metadata (city, district, species, situation, date) in SQLite, deleted after 180 days. Off by default; see [PLATFORM](PLATFORM.md).
- 👤 Turn storage on only after the lawyer and a partner organisation agree.
- ⏳ Web form as an alternative to Telegram, reachable via Tor.
- 👤 Bot token from @BotFather, a VPS outside Georgia, at least one partner organisation with a chat for reports.

## Phase 3. Generalised public layer

- ✅ Public table by district: counts only, delayed 14 days, a district is shown only with at least 3 reports, otherwise merged into the city's "other". Appears on the website once a summary is published.
- ⏳ H3 cells; a public point is a random point inside the cell, the exact point is stored separately.

## Phase 4. Closed part and access tiers

- ✅ PWA with tiers T0–T3 in three languages: invitations with two vouchers, zones of responsibility, rate limits, an audit log of every exact-point view, alerts on bulk reading. See [PLATFORM](PLATFORM.md).
- ✅ PostgreSQL with all rules in database functions; the API role cannot read tables. Exact coordinates are encrypted with a separate key and deleted 45 days after the case is closed.
- ✅ Sign-in without a phone number or email: a random access key shown once.
- 👤 A server outside Georgia and the lawyer's review before the platform goes live.
- ⏳ First transparency report and warrant canary.

## Phase 5. Sustainability

- ⏳ Case management: animal → treatment → rehoming.
- ⏳ Lost & found with district-level location; data exchange with eMia instead of competing.
- ⏳ Evidence archive of captures for lawyers (via Tella), joining the existing activist platform instead of building our own.
- ⏳ External security audit (Access Now or Deflect), published.
- ⏳ Hand ownership over to a coalition of organisations.

## Never

- public exact coordinates of animals or feeding spots;
- categories such as "pack", "near a school", "aggressive";
- collecting or distributing money through the platform;
- live alerts like "catchers are on street X now".
