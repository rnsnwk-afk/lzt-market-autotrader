<p align="center">
  <a id="top"></a>
  <picture>
    <source media="(max-width: 576px) and (prefers-color-scheme: light)" srcset="docs/readme/compact-light.svg">
    <source media="(max-width: 576px)" srcset="docs/readme/compact.svg">
    <source media="(prefers-color-scheme: light)" srcset="docs/readme/cover-light.svg">
    <img src="docs/readme/cover.svg" alt="LZT AutoTrader AI — Аналитика и симулятор" width="100%">
  </picture>
</p>

<p align="center">
  <a href="#start"><img src="docs/readme/start-mint.svg" alt="Запуск" width="112"></a> &nbsp;
  <a href="https://github.com/rnsnwk-afk/lzt-market-autotrader/archive/refs/heads/main.zip"><img src="docs/readme/zip.svg" alt="Скачать ZIP" width="147"></a> &nbsp;
  <a href="https://rnsnwk-afk.github.io/lzt-market-autotrader/"><img src="docs/showcase/site.svg" alt="Обзор" width="115"></a>
</p>

<p align="center"><strong>Исследователь рынка Lolzteam Market и торговый симулятор (DRY_RUN по умолчанию)</strong></p>

<p align="center">
  <a href="https://github.com/rnsnwk-afk/lzt-market-autotrader/actions/workflows/tests.yml"><img src="https://github.com/rnsnwk-afk/lzt-market-autotrader/actions/workflows/tests.yml/badge.svg" alt="tests"></a>
  <img src="https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&logoColor=white" alt="Python">
  <img src="https://img.shields.io/badge/SQLite-003B57?logo=sqlite&logoColor=white" alt="SQLite">
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-View_and_Reference-lightgrey" alt="View and Reference License"></a>
</p>

<p align="center">
  <a href="#stats">Статистика</a> · <a href="https://github.com/rnsnwk-afk/lzt-market-autotrader/discussions">Обсуждения</a> · <a href="https://github.com/rnsnwk-afk/lzt-market-autotrader/releases">Релизы</a>
</p>

<p align="center">
  <a href="https://rnsnwk-afk.github.io/lzt-market-autotrader/#flow"><picture><source media="(prefers-color-scheme: light)" srcset="docs/showcase/demo-light.svg"><img src="docs/showcase/demo.svg" alt="Лоты → Анализ → Симуляция" width="100%"></picture></a>
</p>

## <a><img src="docs/readme/bars.svg" width="35" alt="" align="absmiddle"></a>О проекте

Асинхронный исследователь рынка и торговый симулятор Lolzteam Market. Проверено локально на Ubuntu Linux aarch64 и Python 3.14.4. `DRY_RUN=true` по умолчанию. Реальные покупки и публикации требуют нескольких независимых настроек; переписки покупателей отключены.

<a id="start"></a>

## <a><img src="docs/readme/terminal.svg" width="35" alt="" align="absmiddle"></a>Установка в Ubuntu под Termux/proot

```bash
apt update
apt install -y python3 python3-venv
cd /root/lzt_autotrader/lzt_autotrader
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
cp .env.example .env  # если .env уже есть, не перезаписывайте его
```

В `.env` укажите `LZT_TOKEN`. При `CATEGORIES=[]` сканер получает все категории, для которых Market API возвращает `can_be_resold=1` и `add_item_available=1`. Можно задать свой меньший список. Курс `USD_RUB` и время `RATE_UPDATED_AT` (ISO 8601 с часовым поясом) можно задать вручную; если курс отсутствует или устарел, сканер получает официальный USD/RUB из XML Банка России и записывает дату источника в события. Если курс получить не удалось, финансовые решения останавливаются. `DRY_RUN=true` установлен по умолчанию. Используйте минимальный scope Market API. Для истории платежей требуется отдельный scope `payment`.

По умолчанию используется локальная модель (`AI_BACKEND=local`), поэтому ключ Gemini не нужен. Установите её и запускайте бота вместе с сервером одной командой:

```bash
./scripts/setup_local_model.sh
./scripts/run_local.sh run
```

Установка загружает официальный готовый бинарник `llama.cpp` для Ubuntu arm64 и компактный GGUF Qwen3 0.6B в `.local_ai/` (около 500 МБ вместе с архивом). SHA-256 обоих файлов проверяется. Сервер слушает только `127.0.0.1:9931` и останавливается при завершении `run_local.sh`. Для отдельного запуска сервера используйте `./scripts/start_local_model.sh`. После запуска `diagnostics.py` должен показать `local model: ready`. Если сервер остановлен, бот использует фактические шаблоны. Это локальная готовая модель, а не обучение весов с нуля. Источники: [llama.cpp](https://github.com/ggml-org/llama.cpp/blob/master/tools/server/README.md) и [GGUF модели](https://huggingface.co/ggml-org/Qwen3-0.6B-GGUF).

```bash
.venv/bin/python trader.py demo   # полный синтетический цикл без сети и денег
.venv/bin/python trader.py once   # один проход по разрешённым категориям
.venv/bin/python trader.py run    # периодический dry-run
.venv/bin/python diagnostics.py  # только чтение: права API, курс, бюджет, локальная модель
.venv/bin/python -m pytest -q
```

`demo` устанавливает курс 80 RUB/USD только внутри синтетического примера, если курс не задан. Реальный сканер никогда не подставляет этот курс. База создаётся автоматически в `DB_PATH` с WAL и миграцией существующей таблицы `deals`.

### Разрешение реального режима

Владелец подтвердил намерение включить реальную торговлю, но реальные транзакции здесь не запускались. После проверки прав перепродажи и корректности `LZT_BALANCE_ID` в `.env` должны одновременно стоять `DRY_RUN=false`, `LIVE_TRADING_ENABLED=true`, `LIVE_CONFIRMATION=I_ACCEPT_REAL_LZT_PURCHASES_AND_LISTINGS` и идентификатор нужного баланса из официального `GET /balance/exchange`. Для реальной работы задайте новый пустой `DB_PATH` (например, `trader-live.sqlite3`): запуск блокируется, если база содержит тестовые сделки. Первый запуск `once` может совершить одну реальную покупку в рамках установленного бюджета.

## <a><img src="docs/readme/star.svg" width="35" alt="" align="absmiddle"></a>Реализовано

- Официальный Market API: `GET /category`, `GET /{category}`, `GET /{item_id}`, `GET /me`, `GET /balance/exchange`, `GET /user/payments`. Асинхронный `httpx`, паузы между поисковыми запросами и повтор только безопасных GET-запросов.
- Перед оценкой сканер читает фактический баланс через `GET /me` и прекращает расчёт, если валюта/баланс не распознаны или денег недостаточно.
- Методы проверки, покупки, публикации и редактирования цены описаны на основании официальной документации. `fast-buy` передаёт обязательные `price` и `balance_id`. После таймаута денежный POST не повторяется; неоднозначный результат останавливает торговлю для сверки.
- Оценка по минимум трём объявлениям с одинаковыми публичными признаками. Учитываются резерв 20%, лимит 80%, курс, комиссия, допрасходы и чистая маржа 20%. Для цены в рублях используется `rub_price`: поле `price` в фактическом ответе API может быть в USD. Низкая цена сама по себе не даёт допуска.
- Повторная проверка цены лота перед тестовой покупкой, атомарная фиксация ID и проверяемые переходы состояний в SQLite. `demo` проходит `DISCOVERED → EVALUATED → PURCHASE_PENDING → PURCHASED → VERIFYING → VERIFIED → LISTING_PENDING → LISTED → SOLD` с тестовыми данными.
- Локальная модель через `llama.cpp` и Pydantic JSON-схемы выбирает только ключи подтверждённых фактов; название и описание объявления собираются из этих фактов. При недоступной модели используются фактические шаблоны. Лимит вызовов задаётся `AI_MAX_CALLS`. Gemini сохранён как необязательный backend (`AI_BACKEND=gemini` и `pip install -r requirements-gemini.txt`).
- Telegram-панель владельца: `/profit` разделяет реализованную прибыль и прибыль симуляций.
- Telegram-панель владельца: `/start`, `/status`, `/balance`, `/profit`, `/inventory`, `/deals`, `/settings`, `/pause`, `/resume`, `/errors`, `/mode`. Команды доступны только `TELEGRAM_OWNER_ID`; панель опрашивается при `run`.

## <a><img src="docs/readme/book.svg" width="35" alt="" align="absmiddle"></a>Ограничения

1. **Реальный `fast-buy` и `check-account` проверены одной разрешённой тестовой покупкой за $0.01.** Ответ проверки содержал `status=ok` и `item_state=paid`; последующий GET сообщил `canResellItem=true`. Верификатор учитывает этот подтверждённый ответ. Реальная публикация `fast-sell` ещё не выполнялась.
2. Переписки с покупателями отключены по решению владельца; API диалогов не опрашивается.
3. Ликвидность оценена консервативно только по активным объявлениям. История фактических продаж, реальная скорость продажи и фактическая комиссия API не подтверждены; `FEE_FRACTION` задаётся вручную. Поэтому результат `demo` — симуляция, не прогноз прибыли.
4. В реальном dry-run 31 октября 2026 года API вернул 21 категорию с разрешённой перепродажей; публичный поиск `tarkov`, `wf` и `wot` вернул `404`. Нормализатор принимает только явно публичные признаки. Категории без достаточных сопоставимых данных не получают оценку. Признак перепродажи категории не подтверждает право передачи конкретного аккаунта: такой кандидат переходит в `REVIEW_REQUIRED` и не выставляется.
5. Telegram `/resume` возобновляет только тестовое сканирование, не реальные операции. Симулированная прибыль не учитывается в поле реализованной прибыли.

## <a><img src="docs/readme/plug.svg" width="35" alt="" align="absmiddle"></a>Документация API

- [Общая информация и ограничения частоты](https://lzt-market.readme.io/reference/information)
- [Категории](https://lzt-market.readme.io/reference/categorylist), [данные лота](https://lzt-market.readme.io/reference/managingget)
- [Проверка](https://lzt-market.readme.io/reference/purchasingcheck), [покупка с проверкой](https://lzt-market.readme.io/reference/purchasingfastbuy), [добавление аккаунта](https://lzt-market.readme.io/reference/publishingfastsell), [изменение лота](https://lzt-market.readme.io/reference/managingedit)
- [Профиль](https://lzt-market.readme.io/reference/profileget), [история платежей](https://lzt-market.readme.io/reference/paymentshistory)
- [Gemini Python SDK](https://googleapis.github.io/python-genai/)
- [Курсы Банка России XML](https://www.cbr.ru/development/SXML/)

---

<p align="center">
  <a href="https://t.me/cunemu"><img src="docs/readme/dm-mint.svg" alt="Написать в Telegram" width="222"></a>
</p>

<p align="center">
  <img src="docs/showcase/line.svg" alt="" width="100%">
</p>

<a id="stats"></a>

<details>
<summary><strong>Статистика проекта · языки, коммиты и календарь</strong></summary>

<p align="center">
  <a href="https://github.com/rnsnwk-afk/lzt-market-autotrader/stargazers"><img src="https://img.shields.io/github/stars/rnsnwk-afk/lzt-market-autotrader?style=flat&amp;label=%D0%B7%D0%B2%D1%91%D0%B7%D0%B4%D1%8B&amp;labelColor=202E3D&amp;color=62edbc" alt="Звёзды GitHub"></a>
  <a href="https://github.com/rnsnwk-afk/lzt-market-autotrader/forks"><img src="https://img.shields.io/github/forks/rnsnwk-afk/lzt-market-autotrader?style=flat&amp;label=%D1%84%D0%BE%D1%80%D0%BA%D0%B8&amp;labelColor=202E3D&amp;color=62edbc" alt="Форки GitHub"></a>
  <a href="https://github.com/rnsnwk-afk/lzt-market-autotrader/commits/main/"><img src="https://img.shields.io/github/last-commit/rnsnwk-afk/lzt-market-autotrader/main?style=flat&amp;label=%D0%BA%D0%BE%D0%BC%D0%BC%D0%B8%D1%82&amp;labelColor=202E3D&amp;color=62edbc" alt="Последнее изменение в main"></a>
  <a href="https://github.com/rnsnwk-afk/lzt-market-autotrader/tree/main"><img src="https://img.shields.io/github/repo-size/rnsnwk-afk/lzt-market-autotrader?style=flat&amp;label=%D1%80%D0%B0%D0%B7%D0%BC%D0%B5%D1%80&amp;labelColor=202E3D&amp;color=62edbc" alt="Размер репозитория"></a>
  <a href="https://github.com/rnsnwk-afk/lzt-market-autotrader/releases"><img src="https://img.shields.io/github/downloads/rnsnwk-afk/lzt-market-autotrader/total?style=flat&amp;label=%D0%B7%D0%B0%D0%B3%D1%80%D1%83%D0%B7%D0%BA%D0%B8&amp;labelColor=202E3D&amp;color=62edbc" alt="Загрузки вложений релизов"></a>
  <a href="https://github.com/rnsnwk-afk/lzt-market-autotrader/actions"><img src="https://github.com/rnsnwk-afk/lzt-market-autotrader/actions/workflows/pages/pages-build-deployment/badge.svg" alt="Публикация сайта"></a>
</p>

<p align="center">
  <a href="https://rnsnwk-afk.github.io/lzt-market-autotrader/#stats"><picture><source media="(prefers-color-scheme: light)" srcset="docs/showcase/chart-light.svg"><img src="docs/showcase/chart.svg" alt="7 коммитов в main. Языки проекта — Python, Shell" width="100%"></picture></a>
</p>

<p align="center">
  <a href="https://rnsnwk-afk.github.io/lzt-market-autotrader/#stats"><picture><source media="(prefers-color-scheme: light)" srcset="docs/showcase/grid-light.svg"><img src="docs/showcase/grid.svg" alt="Календарь активности. Активных дней — 2, рекорд подряд — 1" width="100%"></picture></a>
</p>

<p align="center">
  <a href="https://rnsnwk-afk.github.io/lzt-market-autotrader/#stats"><picture><source media="(prefers-color-scheme: light)" srcset="docs/showcase/events-light.svg"><img src="docs/showcase/events.svg" alt="Коммиты за последние 30 дней — 7" width="100%"></picture></a>
</p>

<p align="center">
  <a href="https://github.com/rnsnwk-afk/lzt-market-autotrader/tree/main"><picture><source media="(prefers-color-scheme: light)" srcset="docs/showcase/terminal-light.svg"><img src="docs/showcase/terminal.svg" alt="Клонировать lzt-market-autotrader через Git" width="100%"></picture></a>
</p>

Данные на 19 декабря 2026 г. Учтены коммиты в [основной ветке](https://github.com/rnsnwk-afk/lzt-market-autotrader/commits/main/). Доли языков рассчитаны по объёму кода в GitHub Linguist.

<p align="center">
  <a href="https://rnsnwk-afk.github.io/lzt-market-autotrader/#stats">Статистика на сайте</a> · <a href="https://github.com/rnsnwk-afk/lzt-market-autotrader/activity">Активность</a> · <a href="https://github.com/rnsnwk-afk/lzt-market-autotrader/actions">Сборки</a> · <a href="https://github.com/rnsnwk-afk/lzt-market-autotrader/releases">Релизы</a>
</p>

</details>

<p align="center">
  <a href="https://rnsnwk-afk.github.io/rnsnwk-afk/"><picture><source media="(prefers-color-scheme: light)" srcset="docs/showcase/chase-light.svg"><img src="docs/showcase/chase.svg" alt="Все проекты severom" width="100%"></picture></a>
</p>

<p align="center">
  <a href="https://github.com/rnsnwk-afk/lzt-market-autotrader/discussions"><img src="docs/showcase/discuss.svg" alt="Обсудить" width="133"></a> &nbsp; <a href="https://github.com/rnsnwk-afk/lzt-market-autotrader/releases/tag/showcase-2026.12"><img src="docs/showcase/assets.svg" alt="Оформление" width="161"></a>
</p>

<p align="center">
  <a href="https://rnsnwk-afk.github.io/rnsnwk-afk/">Портфолио</a> · <a href="https://github.com/rnsnwk-afk/lzt-market-autotrader/releases">Релизы</a> · <a href="LICENSE">Лицензия</a> · <a href="docs/showcase/README.md">Об оформлении</a>
</p>

<p align="center">
  <a href="#top"><picture><source media="(prefers-color-scheme: light)" srcset="docs/showcase/footer-light.svg"><img src="docs/showcase/footer.svg" alt="Наверх" width="100%"></picture></a>
</p>
