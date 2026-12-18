[English](README.md) · **Русский** · [ქართული](README.ka.md)

# Straylink: помощь уличным животным в Грузии

Сайт: straylink.help · бот: @straylinkbot

Справочник организаций (сайт) и Telegram-бот, который передаёт человека нужному фонду. Оба читают одни и те же данные из `data/`.

Принципы, заложенные в код:

- никаких адресов животных и мест кормления;
- никаких персональных данных: бот ничего не хранит, у сайта нет cookies, аналитики и сторонних скриптов;
- никаких денег через проект: только ссылки на страницы самих организаций;
- карточка организации считается подтверждённой только с её согласия (`consent: true`), до этого она помечена «не подтверждено».

## Документация

| | English | Русский | ქართული |
| --- | --- | --- | --- |
| Дорожная карта | [ROADMAP](docs/en/ROADMAP.md) | [ROADMAP](docs/ru/ROADMAP.md) | [ROADMAP](docs/ka/ROADMAP.md) |
| Модель угроз и правила данных | [THREAT_MODEL](docs/en/THREAT_MODEL.md) | [THREAT_MODEL](docs/ru/THREAT_MODEL.md) | [THREAT_MODEL](docs/ka/THREAT_MODEL.md) |
| Как участвовать | [CONTRIBUTING](docs/en/CONTRIBUTING.md) | [CONTRIBUTING](docs/ru/CONTRIBUTING.md) | [CONTRIBUTING](docs/ka/CONTRIBUTING.md) |
| Развёртывание без раскрытия автора | [DEPLOY](docs/en/DEPLOY.md) | [DEPLOY](docs/ru/DEPLOY.md) | [DEPLOY](docs/ka/DEPLOY.md) |
| Сообщить об уязвимости | [SECURITY](SECURITY.md) | [SECURITY](SECURITY.md#русский) | [SECURITY](SECURITY.md#ქართული) |

Основной язык проекта английский: код, комментарии, ветки, коммиты и pull request'ы пишутся на нём. Тексты для пользователей и документация ведутся на трёх языках. Грузинские тексты остаются черновиком, пока их не вычитает носитель языка.

## Структура

```
data/
  orgs.yaml            организации (главный файл для правок)
  labels.yaml          подписи городов, видов, услуг и ситуаций бота на 3 языках
  content/{en,ka,ru}/  тексты страниц: law.md (закон 2027), privacy.md
site/                  статический сайт на Astro
bot/                   Telegram-бот на aiogram 3
docs/{en,ru,ka}/       документация
```

## Как добавить организацию

1. Скопируйте любую карточку в `data/orgs.yaml` и заполните поля. Допустимые города, виды и услуги перечислены в начале файла.
2. Проверьте: `cd bot && python -m pytest`. Тест упадёт при опечатке в городе или услуге либо если не хватает перевода.
3. Пока организация не подтвердила карточку, оставьте `consent: false`.

## Сайт

```
cd site
npm install
npm run dev        # http://localhost:4321
npm run build      # готовый сайт в site/dist/
```

Необязательные переменные при сборке:

- `PUBLIC_BOT_URL`: ссылка на бота в меню, по умолчанию `https://t.me/straylinkbot`;
- `PUBLIC_CONTRIBUTE_URL`: ссылка «Добавить или исправить организацию» (форма или репозиторий).

Страницы: `/en/`, `/ka/`, `/ru/` — справочник с фильтрами по городу, виду и типу помощи; `/<язык>/law/` — памятка по закону; `/<язык>/privacy/` — приватность.

## Бот

```
cd bot
python -m venv .venv && .venv/bin/pip install -r requirements.txt
BOT_TOKEN=... SITE_URL=https://straylink.help .venv/bin/python -m straylink_bot.main
```

Токен выдаёт @BotFather. Сценарий: язык → «Животному нужна помощь» → что случилось → город → собака или кошка → список организаций с контактами. При выборе «Вижу отлов» бот сначала показывает, как действовать законно. Состояние диалога хранится в кнопках, поэтому у бота нет базы данных.

Docker (из корня репозитория): `docker build -f bot/Dockerfile -t straylink-bot . && docker run -e BOT_TOKEN=... -e SITE_URL=https://straylink.help straylink-bot`

## Лицензия

AGPL-3.0-or-later, текст в файле `LICENSE`. Любой может использовать и менять код, но изменённую версию, запущенную как сервис, нужно публиковать с исходным кодом.
