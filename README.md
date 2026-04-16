# MAX AI Bot

## Обзор
- Async Python 3.11
- Aiogram 3: MAX bot + Telegram bot (единая БД)
- SQLAlchemy async + Alembic
- S3 (aioboto3) для master/temp
- RouterAI (Gemini prompt + Flux img2img)
- FSM онбординг, фримодель с водяным знаком, рефералы (бонус за первую оплату друга), баланс/шоты
- Логирование structlog, ретраи tenacity
- Платежи: MAX SBP; Ozon (заказ + ссылка, вебхук в работе)

## Настройка
1) `.env` — см. `.env.example`. Ключевые поля:
   - DATABASE_URL
   - S3_* (endpoint/access/secret/master/temp)
   - ROUTERAI_* (base, api key, timeouts, retries)
   - MAX_* (token, webhook secret, public URL)
   - TG_TOKEN (для Telegram бота)
   - OZON_* (base url, token, secret key, notification key)
   - Billing: ESSENTIAL_SHOTS/PRO_SHOTS/INFINITY_MONTHLY_LIMIT/FREE_SHOT_WATERMARK_TEXT/REFERRAL_BONUS_SHOTS
   - Observability: SENTRY_DSN, ENVIRONMENT
2) Установить зависимости: `pip install -r requirements.txt`
3) Миграции: `python -m alembic upgrade head` (включая `20260324_000004_add_ozon_order_id` и `20260324_000005_add_payment_indices`)

## Структура
- `bot/app.py` — точка входа, webhook установка, запуск polling + aiohttp-приложение для платёжного вебхука
- `bot/handlers/`:
  - `start.py` — /start, парсит реферальный payload, кладёт `referred_by` в FSM; заглушка `/simulate_payment` начисляет бонус рефереру при первой оплате
  - `onboarding.py` — FSM: селфи → валидация → upload master в S3 → выбор strength → RouterAI Flux → watermark (только free) → upload temp → ответ; баланс: free-shot, списание/откат при ошибке; сохраняет `referred_by` в БД
  - `payments.py` — /balance, /pay <plan>, создание инвойса через MAX Payments API, запись Payment в БД
  - `router.py` — сборка роутеров
- `bot/payment_webhook.py` — aiohttp endpoint `/payment/webhook`, проверка секрета, идемпотентная обработка оплаты, начисление шотов и реферального бонуса
- `core/settings.py` — Pydantic settings (плоские поля)
- `core/logger.py` — structlog + ujson
- `services/ai_service.py` — RouterAI client с ретраями (build_prompt, start_flux_task, poll_flux_task)
- `services/payment_service.py` — клиент MAX Payments (создание инвойса)
- `services/s3_service.py` — aioboto3, upload master/temp, get_object, delete_temp (нет очистки старых — TODO)
- `database/`:
  - `models/` — User, Generation, Payment, Base
  - `session.py` — async engine/session
  - `repositories/user_repo.py` — CRUD пользователя, баланс (inc/dec), free_used, payments, master_photo, referred_by, increment_balance_and_return
  - `repositories/payment_repo.py` — создание/поиск платежей, маркеры paid/failed с блокировкой
- `utils/states/onboarding.py` — FSM стейты
- `utils/validators/face.py` — валидация лица через OpenCV Haar cascade

## Поток онбординга
1. /start: сохраняет `referred_by` в FSM, ставит `waiting_selfie`.
2. Пользователь шлёт фото → `handle_selfie`: валидация, создание пользователя, upload master в S3, сохранение master_url и referred_by в БД, переход к выбору strength.
3. Callback strength: проверка free/баланс (free-shot или decrement, с откатом при ошибке), RouterAI prompt+Flux, скачивание итогового URL, watermark если free, upload temp, ответ с фото.

## Рефералы
- `referred_by` сохраняется при /start и пишется в БД при первом фото.
- Бонус (`REFERRAL_BONUS_SHOTS`) начисляется пригласившему на первую реальную оплату друга в вебхуке платежей.

## Оплата/баланс
- `/balance` — показывает баланс шотов и статус бесплатного кадра.
- `/pay <plan>` — создаёт Payment (БД) и инвойс в MAX Payments API; планы: `essential` (`ESSENTIAL_SHOTS` / `ESSENTIAL_PRICE_RUB`), `pro` (`PRO_SHOTS` / `PRO_PRICE_RUB`).
- Ozon: метод `create_ozon_order` создаёт Payment и заказ в Ozon, получение pay_url; FastAPI вебхук + TG /pay находятся в разработке.
- Вебхук `/payment/webhook` (aiohttp): проверка секрета, идемпотентность по external_id, проставление статуса paid/failed, начисление шотов, запись successful_payments, реферальный бонус один раз на первую оплату друга.

## Очистка S3 temp (TODO)
- Добавить фоновые таски: листинг temp bucket, удаление объектов старше TTL (например, 24h) и удаление при выдаче пресайнов (если нужны).

## Тесты (TODO)
- Репозитории: мок engine/session
- Сервисы: мок RouterAI/S3 (aiohttp/aioboto3 stubs)
- FSM: прогон сценария онбординга, баланс/откат

## Запуск
- Пример: `python bot/app.py` (MAX) или `python bot/tg_app.py` (Telegram). Убедитесь, что публичные URL/токены заданы и миграции применены.

## Логи
- structlog stdout, уровень по умолчанию INFO.

