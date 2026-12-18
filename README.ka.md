[English](README.md) · [Русский](README.ru.md) · **ქართული**

> ქართული თარგმანი სამუშაო ვერსიაა და მშობლიური ენის მცოდნის მიერ შემოწმებას საჭიროებს.

# Straylink: დახმარება ქუჩის ცხოველებს საქართველოში

საიტი: straylink.help · ბოტი: @straylinkbot

ორგანიზაციების ცნობარი (საიტი) და Telegram-ბოტი, რომელიც ადამიანს სწორ ორგანიზაციასთან აკავშირებს. ორივე ერთსა და იმავე მონაცემებს კითხულობს `data/` საქაღალდიდან.

კოდში ჩადებული პრინციპები:

- ცხოველების და კვების ადგილების მისამართები არ ქვეყნდება;
- პერსონალური მონაცემები არ გროვდება: ბოტი არაფერს ინახავს, საიტს არ აქვს cookies, ანალიტიკა და გარე სკრიპტები;
- პროექტი ფულს არ აგროვებს: მხოლოდ ბმულები ორგანიზაციების საკუთარ გვერდებზე;
- ორგანიზაციის ბარათი დადასტურებულად ითვლება მხოლოდ მისი თანხმობით (`consent: true`), მანამდე მონიშნულია, როგორც „არ არის დადასტურებული“.

## დოკუმენტაცია

| | English | Русский | ქართული |
| --- | --- | --- | --- |
| საგზაო რუკა | [ROADMAP](docs/en/ROADMAP.md) | [ROADMAP](docs/ru/ROADMAP.md) | [ROADMAP](docs/ka/ROADMAP.md) |
| საფრთხეების მოდელი და მონაცემთა წესები | [THREAT_MODEL](docs/en/THREAT_MODEL.md) | [THREAT_MODEL](docs/ru/THREAT_MODEL.md) | [THREAT_MODEL](docs/ka/THREAT_MODEL.md) |
| როგორ მივიღოთ მონაწილეობა | [CONTRIBUTING](docs/en/CONTRIBUTING.md) | [CONTRIBUTING](docs/ru/CONTRIBUTING.md) | [CONTRIBUTING](docs/ka/CONTRIBUTING.md) |
| განთავსება ავტორის გამჟღავნების გარეშე | [DEPLOY](docs/en/DEPLOY.md) | [DEPLOY](docs/ru/DEPLOY.md) | [DEPLOY](docs/ka/DEPLOY.md) |
| განაცხადების შენახვა და დახურული პლატფორმა | [PLATFORM](docs/en/PLATFORM.md) | [PLATFORM](docs/ru/PLATFORM.md) | [PLATFORM](docs/ka/PLATFORM.md) |
| მოწყვლადობის შეტყობინება | [SECURITY](SECURITY.md) | [SECURITY](SECURITY.md#русский) | [SECURITY](SECURITY.md#ქართული) |

პროექტის ძირითადი ენა ინგლისურია: კოდი, კომენტარები, branch-ები, commit-ები და pull request-ები ინგლისურად იწერება. მომხმარებლისთვის განკუთვნილი ტექსტები და დოკუმენტაცია სამ ენაზეა.

## სტრუქტურა

```
data/
  orgs.yaml            ორგანიზაციები (მთავარი ფაილი რედაქტირებისთვის)
  labels.yaml          ქალაქების, სახეობების, სერვისების და ბოტის სიტუაციების სახელები 3 ენაზე
  content/{en,ka,ru}/  გვერდების ტექსტები: law.md (2027 წლის კანონი), privacy.md
site/                  სტატიკური საიტი Astro-ზე
bot/                   Telegram-ბოტი aiogram 3-ზე
docs/{en,ru,ka}/       დოკუმენტაცია
```

## როგორ დავამატოთ ორგანიზაცია

1. დააკოპირეთ ნებისმიერი ბარათი `data/orgs.yaml`-ში და შეავსეთ ველები. დასაშვები ქალაქები, სახეობები და სერვისები ფაილის დასაწყისშია.
2. შეამოწმეთ: `cd bot && python -m pytest`. ტესტი ჩავარდება, თუ ქალაქში ან სერვისში შეცდომაა ან თარგმანი აკლია.
3. სანამ ორგანიზაცია ბარათს არ დაადასტურებს, დატოვეთ `consent: false`.

## საიტი

```
cd site
npm install
npm run dev        # http://localhost:4321
npm run build      # მზა საიტი site/dist/-ში
```

გვერდები: `/en/`, `/ka/`, `/ru/` — ცნობარი ფილტრებით; `/<ენა>/law/` — კანონის მიმოხილვა; `/<ენა>/privacy/` — კონფიდენციალურობა.

## ბოტი

```
cd bot
python -m venv .venv && .venv/bin/pip install -r requirements.txt
BOT_TOKEN=... SITE_URL=https://straylink.help .venv/bin/python -m straylink_bot.main
```

ტოკენს გასცემს @BotFather. ბოტს მონაცემთა ბაზა არ აქვს: დიალოგის მდგომარეობა ღილაკებშია შენახული.

### განაცხადები პარტნიორ ორგანიზაციებში

თუ ორგანიზაცია დათანხმდა ბოტით განაცხადების მიღებას, ბოტში მის ბარათს ემატება ღილაკი „განაცხადის გაგზავნა“. ბოტი განაცხადს აგზავნის ორგანიზაციის დახურულ ჩატში; კოორდინატები და ფოტოს მეტამონაცემები იშლება, დისკზე არაფერი იწერება. პარტნიორების ჩატები რეპოზიტორიის გარეთ კონფიგურირდება: `bot/partners.example.yaml` → `partners.yaml`, `PARTNERS_FILE=partners.yaml`.

## ლიცენზია

AGPL-3.0-or-later, იხ. `LICENSE`.
