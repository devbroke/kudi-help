---
title: Privacy
updated: 2026-12-22
---

The project is built to keep as little data as possible.

- **The website** is static pages only. No cookies, counters, analytics or third-party scripts. The site is hosted on GitHub Pages: GitHub logs and stores the IP address of every visitor for security purposes ([GitHub docs](https://docs.github.com/en/pages/getting-started-with-github-pages/what-is-github-pages#data-collection)). The project itself cannot see these logs. To hide your IP address from GitHub, open the site through Tor Browser or a VPN.
- **The Telegram bot** does not ask for your phone number, name or address. It does not store or publish your messages. It only matches organisations by city, species and type of help; the answer is shown to you and nothing is kept.
- **Reports** you choose to send through the bot go only to the private chat of the organisation you picked. They contain the district (exact coordinates and map links are removed automatically), your description and an optional photo re-encoded without metadata such as location. The bot does not keep reports. If you allow the organisation to reply, your chat id is kept in the bot's memory only, for up to 7 days, and is lost on restart. Rate limiting uses a salted hash of your Telegram id, also in memory only.
- **Telegram itself** may hand a user's IP address and phone number to authorities on a court order. If that is a risk for you, browse the directory via Tor Browser and contact organisations via Signal.
- **Donations** are not collected by the project. Links go straight to the organisations' own pages.
- **Animal locations** are never published. Do not post exact addresses or feeding spots in open groups.

The code is open source, so anyone can check what it does.
