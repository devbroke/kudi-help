**English** · [Русский](../ru/DEPLOY.md) · [ქართული](../ka/DEPLOY.md)

# Deploying without revealing the author

These are general practices, not legal advice. The reasoning is in [THREAT_MODEL](THREAT_MODEL.md).

## Before publishing code

- [ ] A separate pseudonym and email (Proton or Tuta), created over Tor. Never sign in to project accounts from a home IP without a VPN or Tor.
- [ ] The repository lives on Codeberg or GitHub under the pseudonym only. **Never publish this code from a personal account.**
- [ ] Git settings for this repository only:
  ```
  git config user.name "pseudonym"
  git config user.email "pseudonym@users.noreply.github.com"
  git config commit.gpgsign false
  ```
  Commit with `TZ=UTC git commit ...` so the time zone does not reveal a location.
- [ ] Put the account name in the remote URL (`https://pseudonym@github.com/...`) so Git Credential Manager keeps this login separate from any personal one. If the browser sign-in hangs behind a VPN, use the device-code flow: `GCM_GITHUB_AUTHMODES=device git push`.
- [ ] Check that the history has no commits with a real name: `git log --format='%an %ae %ad'`.

## Website

- Static hosting: Codeberg Pages or GitHub Pages under the pseudonym. For your own server, a VPS outside Georgia (Hetzner, Netcup, 1984 Hosting) with access logs turned off.
- Domain `straylink.help` (spare: `straylink.net`) with private WHOIS. Not `.ge`.
- DDoS protection: Cloudflare, or Deflect (deflect.ca), free for civil society projects.
- Do not pay for hosting or the domain with a personal card, especially a Georgian one.

## Bot

- Bot name `@straylinkbot`, channel `@straylink` or `@straylink_help` (free as of 18 Dec 2026).
- A @BotFather account is tied to a phone number. Use a number that is not registered to your passport in Georgia.
- Run the bot on the same VPS outside Georgia (Dockerfile in `bot/`). Log at WARNING level only, without user identifiers.
- Keep the bot token in an environment variable, never in the repository.

## If something goes wrong

- Give access to the repository, domain, server and bot to two trusted people outside Georgia in advance.
- 24/7 digital security help, with Russian support: Access Now Digital Security Helpline (accessnow.org/help).
