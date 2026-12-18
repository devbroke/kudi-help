**English** · [Русский](../ru/CONTRIBUTING.md) · [ქართული](../ka/CONTRIBUTING.md)

# Contributing

Thank you for helping. Please read [THREAT_MODEL](THREAT_MODEL.md) first: its data rules are requirements, and a change that breaks them will not be merged.

## Protect yourself

- You do not need to use your real name. Contribute under a pseudonym and set `user.name` and `user.email` for this repository only.
- Commit in UTC: `TZ=UTC git commit ...`.
- Never put a real animal location, a feeding spot, a volunteer's name or phone number in an issue, commit, test or screenshot. Use made-up data.

## Language

- Code, comments, identifiers, branch names, commit messages, issues and pull requests are in **English**.
- Every user-facing text exists in English, Georgian and Russian. A missing translation fails the tests.
- Documentation lives in `docs/en/`, `docs/ru/` and `docs/ka/` with the same file names. Each file starts with a language switcher line. When you change one language, update the other two or open an issue asking for a translation.

## Branches and commits

- Branch from `main` with a prefix: `feat/`, `fix/`, `docs/`, `chore/`, `data/`. Example: `data/add-batumi-clinic`.
- Commit messages: imperative mood, short subject line, details in the body. Example: `Add Kutaisi shelter to the directory`.
- One logical change per pull request.

## Checks

```
cd bot && python -m pytest        # data validation and bot logic
cd site && npm ci && npm run build # website build
```

CI runs the same checks on every push and pull request.

## Adding or correcting an organisation

Edit `data/orgs.yaml`. Publish only what the organisation publishes itself. Keep `consent: false` until the organisation has confirmed its card in writing, and set `checked` to the date you verified the contacts.
