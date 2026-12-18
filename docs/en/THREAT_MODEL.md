**English** · [Русский](../ru/THREAT_MODEL.md) · [ქართული](../ka/THREAT_MODEL.md)

# Threat model and data rules

The most valuable thing for an adversary is an exact map of animals with times. The second is a list of volunteers. So the public layer is generalised and delayed, and exact data is visible only to verified people and only in their own districts. **What is not on the server cannot be seized.**

This is not legal advice.

## Adversaries

| Adversary | Capabilities | What they want |
| --- | --- | --- |
| Municipal services | Read everything public, send catchers | Animal locations; a list of "obstructors" |
| Police and security services | Requests to providers, banks and Telegram; seizing phones; infiltrating chats | The organiser; an easy target for a show case |
| Dog hunters | Scraping the map, fake accounts | Exact coordinates and feeding times |
| Trolls and provocateurs | Fake reports, mass complaints, doxxing, "foreign funding" accusations | To undermine trust |
| Scammers | Fake fundraisers in the platform's name | Money |

## Access tiers

| Tier | Who | What they see |
| --- | --- | --- |
| T0, public | Everyone, including search engines | Directory, guides, district map: counts only, delayed 7–14 days, no photos with recognisable backgrounds |
| T1, registered | Anyone under a pseudonym | Cells of about 0.7 km²; can add reports (they go to moderation); sees exact places only of their own reports |
| T2, verified volunteers | By invitation and two vouchers | Exact coordinates only in their 1–3 districts, with rate limits and a view log |
| T3, partner coordinators | Appointed by the organisations themselves | Their whole region, moderation, export of their own cases |

## Rules for code (mandatory)

1. **No exact public coordinates.** The public layer shows only counts per cell, with a delay of 7–14 days and at least 3–5 reports per cell; smaller cells are merged with neighbours. A public point is a random point inside an H3 cell; the exact point is stored separately.
2. **Minimum data.** Never ask for a phone number, name or address. Store a Telegram user id only as a salted hash. Do not store IP addresses or access logs. Log at WARNING level without identifiers.
3. **Photos.** Remove EXIF on the device and again on the server; blur backgrounds where possible.
4. **Retention.** Exact coordinates are encrypted with a separate key kept outside the database and coarsened 30–60 days after a case is closed. Reports are deleted when no longer needed.
5. **No money.** The platform never accepts, holds or distributes money. It only links to organisations' own pages.
6. **No mobilisation.** No live alerts about catchers, no calls to block captures, no categories like "pack", "near a school", "aggressive".
7. **Consent.** An organisation's card is confirmed only with its written consent. Volunteers' personal contacts are never published.
8. **Telegram is an entry point, not storage.** Telegram hands over IP addresses and phone numbers on court orders and bot chats are not end-to-end encrypted. Warn users and offer Tor and Signal as alternatives.
9. **Audit.** Every view of an exact point is logged. One person viewing a whole zone is an alarm. Canary reports help find leaks.
10. **Anonymous authorship.** No personal names, emails or time zones in commits, code, metadata or infrastructure.

## Trust and moderation

- Partner organisations are the public anchor and moderate their regions.
- Open code, a public data policy and regular transparency reports (warrant canary).
- An invitation tree for T2: if someone turns out to be a mole, the chain is visible and the branch can be revoked.
- Reputation: a report reaches the public layer after two confirmations; new users have report limits; mass complaints send a report to review instead of hiding it.

## If something goes wrong

- Access and keys are held in advance by two trusted people outside Georgia, with a procedure to revoke the author's access and rotate keys.
- Access Now Digital Security Helpline, 24/7, with Russian support: accessnow.org/help.
