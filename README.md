# ☕ SPA Order — веб-сервис заказов из кабинетов

Мини-сервис для спа/салона:

1. В кабинете висит **QR-код** со ссылкой `order.spa-di.ru/room/{номер кабинета}`.
2. Гость сканирует QR → открывается страница кабинета со **списком заложенных товаров** (чай, кофе, булочка…).
3. Гость отмечает нужные позиции (можно несколько, с количеством), при желании пишет комментарий.
4. После выбора становится активной кнопка **«Отправить заказ»** → заказ уходит в **Telegram** администратору (Bot API `sendMessage`) и сохраняется в базе.

## Возможности

- 🧾 Клиентская страница `/room/<number>` — карточки товаров, мультивыбор, счётчик, итоговая сумма. Неизвестный номер кабинета создаётся автоматически.
- 🛠 Админка:
  - `/admin/products` — товары: добавить («заложить»), редактировать, фото, цена, скрыть/показать, удалить;
  - `/admin/rooms` — кабинеты + готовые **QR-коды** на ссылку `order.spa-di.ru/room/<номер>`;
  - `/admin/orders` — история заказов, статус доставки в Telegram, повторная отправка 🔁.
- 📡 Интеграция с Telegram: Bot API (`TELEGRAM_BOT_TOKEN` + `TELEGRAM_CHAT_ID`, можно несколько chat_id через запятую) либо свой `TELEGRAM_WEBHOOK_URL`.
- 💾 SQLite (файл `app/instance/orders.db`) — не требует сервера БД.
- ⚙️ Если Telegram не настроен — демо-режим: заказы сохраняются в БД и видны в админке.

## Быстрый старт

```bash
pip install -r requirements.txt
cp .env.example .env        # заполнить TELEGRAM_BOT_TOKEN и TELEGRAM_CHAT_ID
python -m app.main          # http://localhost:5000
```

Продакшн:

```bash
gunicorn -w 2 -b 0.0.0.0:5000 wsgi:app
```

На домене `order.spa-di.ru` достаточно настроить DNS/A-запись и reverse-proxy (nginx/Caddy) на порт приложения; HTTPS обязателен для корректной работы камеры/сканеров QR в некоторых браузерах.

## Настройка Telegram

1. Создайте бота у [@BotFather](https://t.me/BotFather) → получите токен → `TELEGRAM_BOT_TOKEN`.
2. Узнайте chat_id получателя (напишите боту сообщение и откройте
   `https://api.telegram.org/bot<TOKEN>/getUpdates`, или используйте @userinfobot для группы/канала) → `TELEGRAM_CHAT_ID`.
3. Перезапустите сервис. Проверка: `GET /health` → `"telegram_configured": true`.

## Пример сообщения в Telegram

```
🛎 Новый заказ! Кабинет №101

• Чай × 2 — 300 ₽
• Булочка — 120 ₽

Итого: 420 ₽
💬 Комментарий: чай без сахара
(заказ #7)
```

## Структура проекта

```
app/
  config.py       # настройки (.env)
  models.py       # SQLite: rooms, products, orders
  telegram.py     # отправка заказов (Bot API / webhook)
  main.py         # Flask-приложение, маршруты клиента и админки
  templates/      # client/* (гость), admin/* (персонал)
  static/         # css, js, uploads (фото товаров)
wsgi.py           # точка входа для gunicorn
```

## Безопасность (что стоит добавить перед продакшном)

- Авторизацию в `/admin` (например, HTTP Basic или Flask-Login).
- Rate-limit на `POST /room/<number>/order` (Flask-Limiter).
- Свой SECRET_KEY и HTTPS за reverse-proxy.
