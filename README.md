**English** · [Русский](README.ru.md) · [ქართული](README.ka.md)

# Straylink: help for street animals in Georgia

Website: straylink.help · bot: @straylinkbot

A directory of organisations (website) and a Telegram bot that routes a person to the right organisation. Both read the same data from `data/`.

Principles built into the code:

- no addresses of animals or feeding spots;
- no personal data: the bot stores nothing, the website has no cookies, analytics or third-party scripts;
- no money through the project: only links to the organisations' own pages;
- an organisation's card is published as confirmed only with its consent (`consent: true`); until then it is marked "not confirmed".

## Documentation

| | English | Русский | ქართული |
| --- | --- | --- | --- |
| Roadmap | [ROADMAP](docs/en/ROADMAP.md) | [ROADMAP](docs/ru/ROADMAP.md) | [ROADMAP](docs/ka/ROADMAP.md) |
| Threat model and data rules | [THREAT_MODEL](docs/en/THREAT_MODEL.md) | [THREAT_MODEL](docs/ru/THREAT_MODEL.md) | [THREAT_MODEL](docs/ka/THREAT_MODEL.md) |
| Contributing | [CONTRIBUTING](docs/en/CONTRIBUTING.md) | [CONTRIBUTING](docs/ru/CONTRIBUTING.md) | [CONTRIBUTING](docs/ka/CONTRIBUTING.md) |
| Deploying without revealing the author | [DEPLOY](docs/en/DEPLOY.md) | [DEPLOY](docs/ru/DEPLOY.md) | [DEPLOY](docs/ka/DEPLOY.md) |
| Report storage and the closed platform | [PLATFORM](docs/en/PLATFORM.md) | [PLATFORM](docs/ru/PLATFORM.md) | [PLATFORM](docs/ka/PLATFORM.md) |
| Reporting a vulnerability | [SECURITY](SECURITY.md) | [SECURITY](SECURITY.md#русский) | [SECURITY](SECURITY.md#ქართული) |

English is the project's default language: code, comments, branches, commits and pull requests are in English. User-facing texts and documentation are kept in all three languages. Georgian texts are drafts until reviewed by a native speaker.

## Structure

```
data/
  orgs.yaml            organisations (the main file to edit)
  labels.yaml          labels for cities, species, services and bot situations in 3 languages
  content/{en,ka,ru}/  page texts: law.md (2027 law), privacy.md
site/                  static website on Astro
bot/                   Telegram bot on aiogram 3
docs/{en,ru,ka}/       documentation
```

## Adding an organisation

1. Copy any card in `data/orgs.yaml` and fill in the fields. Allowed cities, species and services are listed at the top of the file.
2. Check: `cd bot && python -m pytest`. The test fails on a typo in a city or service, or on a missing translation.
3. Keep `consent: false` until the organisation has confirmed its card.

## Website

```
cd site
npm install
npm run dev        # http://localhost:4321
npm run build      # built site in site/dist/
```

Optional build variables:

- `PUBLIC_BOT_URL`: bot link in the menu, `https://t.me/straylinkbot` by default;
- `PUBLIC_CONTRIBUTE_URL`: the "Add or correct an organisation" link (a form or the repository).

Pages: `/en/`, `/ka/`, `/ru/` are the directory with filters by city, species and type of help; `/<lang>/law/` is the law guide; `/<lang>/privacy/` is the privacy page.

## Bot

```
cd bot
python -m venv .venv && .venv/bin/pip install -r requirements.txt
BOT_TOKEN=... SITE_URL=https://straylink.help .venv/bin/python -m straylink_bot.main
```

The token comes from @BotFather. Flow: language → "An animal needs help" → what happened → city → dog or cat → list of organisations with contacts. If the person picks "I see a capture", the bot first shows how to act lawfully. Dialogue state lives in the buttons, so the bot has no database.

### Reports to partner organisations

When an organisation has agreed to receive reports through the bot, its card in the bot gets a "Send a report" button. The person gives a district (not an address), a description and an optional photo; the bot forwards it to the organisation's private chat. Coordinates and map links are removed, location pins are refused, photos are re-encoded without metadata, and nothing is written to disk. The organisation can answer by replying to the report, if the person allowed it.

Partner chats are configured outside the repository: copy `bot/partners.example.yaml` to `partners.yaml` and run with `PARTNERS_FILE=partners.yaml`. Optional `REPORT_SALT` sets the salt for rate limiting. Without a partners file the bot is a directory only.

Docker (from the repository root): `docker build -f bot/Dockerfile -t straylink-bot . && docker run -e BOT_TOKEN=... -e SITE_URL=https://straylink.help straylink-bot`

## License

AGPL-3.0-or-later, see `LICENSE`. Anyone may use and change the code, but a modified version run as a service must publish its source code.
