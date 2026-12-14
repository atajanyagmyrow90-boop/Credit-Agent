# Credit Agent — Telegram-бот ИИ-ассистента по кредитной истории

Двуязычный (RU/EN) бот: ИИ-ассистент, разбор PDF-отчётов, план на 30/60/90 дней, трекер скора, напоминания о дате выписки, лиды специалистам, подписка через Stripe (автопродление) и Zelle (годовой план, ручное подтверждение), админ-панель.

## Запуск на Railway

1. railway.com → New Project → Deploy from GitHub repo → выбрать этот репозиторий.
2. В проекте: **+ New → Database → PostgreSQL**. В сервисе бота в Variables добавить `DATABASE_URL` = `${{Postgres.DATABASE_URL}}`.
3. Сервис бота → Settings → Networking → **Generate Domain** (нужен для вебхука Stripe).
4. Заполнить переменные (Variables) из таблицы ниже. После сохранения бот перезапустится сам.

## Переменные окружения

| Переменная | Что это |
|---|---|
| `BOT_TOKEN` | токен бота от @BotFather |
| `OPENAI_API_KEY` | ключ OpenAI |
| `OPENAI_MODEL` | модель для чата, по умолчанию `gpt-4o-mini` |
| `OPENAI_REPORT_MODEL` | модель для разбора отчётов (можно сильнее, напр. `gpt-4o`) |
| `DATABASE_URL` | `${{Postgres.DATABASE_URL}}` |
| `ADMIN_IDS` | Telegram id админов через запятую (узнать: написать боту `/myid`) |
| `SPECIALIST_IDS` | id специалистов через запятую (подтверждают Zelle, берут лиды) |
| `SPECIALIST_CHAT_ID` | id группы специалистов (добавить бота в группу, написать там `/myid`) |
| `STRIPE_SECRET_KEY` | секретный ключ Stripe (`sk_live_...`) |
| `STRIPE_PRICE_MONTHLY` | Price ID месячного тарифа $14.99 (`price_...`) |
| `STRIPE_PRICE_YEARLY` | Price ID годового тарифа $119 |
| `STRIPE_WEBHOOK_SECRET` | секрет вебхука (`whsec_...`) |
| `ZELLE_RECIPIENT` | email или телефон компании в Zelle |
| `ZELLE_NAME` | название получателя, как отображается в Zelle |
| `ZELLE_YEARLY_AMOUNT` | `119` |
| `PRICE_MONTHLY_LABEL` / `PRICE_YEARLY_LABEL` | `$14.99` / `$119` |
| `SMARTCREDIT_LINK` | ваша партнёрская ссылка SmartCredit |
| `COMPANY_NAME` | название компании в приветствии |
| `TRIAL_DAYS` | `30` |
| `DAILY_MESSAGE_LIMIT` / `MONTHLY_REPORT_LIMIT` | лимиты честного использования (60 / 4) |

## Stripe

1. Products → создать продукт с двумя ценами: $14.99/месяц и $119/год (recurring). Скопировать Price ID в переменные.
2. Developers → Webhooks → Add endpoint: `https://<ваш-домен-railway>/stripe/webhook`, события: `invoice.paid`, `customer.subscription.deleted`, `invoice.payment_failed`. Секрет — в `STRIPE_WEBHOOK_SECRET`.
3. Settings → Billing → Customer portal → включить (клиент сам отменяет подписку и меняет карту).

## Как работают оплаты

- **Stripe**: клиент платит по ссылке → вебхук `invoice.paid` → подписка продлевается автоматически, в группу специалистов приходит уведомление.
- **Zelle** (только годовой план): клиент переводит с кодом `TG<id>` в комментарии и пишет имя/дату или шлёт скриншот → в группу приходит карточка с кнопками «Деньги получены / Не найдено» → после подтверждения подписка продлевается на 365 дней автоматически.

## Админ-панель

`/admin` — статистика (в т.ч. конверсия триал → оплата), поиск клиента (id, @username, имя, телефон), продление +30/+365 дней, закрыть доступ, блокировка, список лидов, платежи Zelle на проверке, рассылка.

## Данные и ограничения

- PDF-отчёт не сохраняется: хранится только структурированный разбор; номера SSN маскируются до отправки в OpenAI.
- Бот не составляет письма и шаблоны, не обещает удаление записей и рост скора; на прямой вопрос о праве на самостоятельный спор отвечает честно (FCRA).
- Перед запуском тексты подписки и условия стоит проверить у юриста (CROA, TSR, законы штатов).

## Локальный запуск

```
pip install -r requirements.txt
cd bot && BOT_TOKEN=... OPENAI_API_KEY=... python main.py
```
Без `DATABASE_URL` используется локальный SQLite.
