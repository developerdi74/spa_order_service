"""Отправка заказов в Telegram.

Поддерживаются два канала:
1. Bot API (sendMessage) — TELEGRAM_BOT_TOKEN + TELEGRAM_CHAT_ID
2. Произвольный webhook/postMessage — TELEGRAM_WEBHOOK_URL
Если Telegram не настроен, заказ сохраняется в БД и функция
возвращает success=False с понятной причиной (для демо-режима).
"""
import json
import logging

import requests

from app import config

log = logging.getLogger(__name__)


def format_order_text(room_number, items, comment="", phone="", order_id=None):
    """Собирает текст сообщения о заказе."""
    lines = [f"🛎 Новый заказ! Кабинет №{room_number}", ""]
    total = 0.0
    for it in items:
        qty = int(it.get("qty", 1))
        price = float(it.get("price", 0))
        summa = price * qty
        total += summa
        if qty > 1:
            lines.append(f"• {it['name']} × {qty} — {summa:.0f} ₽")
        else:
            lines.append(f"• {it['name']} — {price:.0f} ₽")
    lines.append("")
    lines.append(f"Итого: {total:.0f} ₽")
    if comment:
        lines.append(f"💬 Комментарий: {comment}")
    if phone:
        lines.append(f"📞 Телефон: {phone}")
    if order_id:
        lines.append(f"(заказ #{order_id})")
    return "\n".join(lines)


def send_order_to_telegram(room_number, items, comment="", phone="", order_id=None):
    """Отправляет заказ. Возвращает dict(success, detail)."""
    text = format_order_text(room_number, items, comment, phone, order_id)

    # Вариант 1: кастомный webhook (например, postMessage-шлюз)
    if config.TELEGRAM_WEBHOOK_URL:
        try:
            resp = requests.post(
                config.TELEGRAM_WEBHOOK_URL,
                json={
                    "text": text,
                    "room": str(room_number),
                    "items": items,
                    "comment": comment,
                    "phone": phone,
                    "order_id": order_id,
                },
                timeout=10,
            )
            ok = resp.status_code < 400
            return {"success": ok, "detail": f"HTTP {resp.status_code}"}
        except requests.RequestException as e:
            log.exception("webhook error")
            return {"success": False, "detail": str(e)}

    # Вариант 2: Telegram Bot API
    if config.TELEGRAM_BOT_TOKEN and config.TELEGRAM_CHAT_ID:
        url = f"https://api.telegram.org/bot{config.TELEGRAM_BOT_TOKEN}/sendMessage"
        chat_ids = [c.strip() for c in str(config.TELEGRAM_CHAT_ID).split(",") if c.strip()]
        errors = []
        sent_any = False
        for chat_id in chat_ids:
            try:
                resp = requests.post(
                    url,
                    data={
                        "chat_id": chat_id,
                        "text": text,
                        "disable_web_page_preview": True,
                    },
                    timeout=10,
                )
                payload = {}
                try:
                    payload = resp.json()
                except (json.JSONDecodeError, ValueError):
                    pass
                if resp.status_code == 200 and payload.get("ok"):
                    sent_any = True
                else:
                    errors.append(f"{chat_id}: {payload.get('description', resp.status_code)}")
            except requests.RequestException as e:
                errors.append(f"{chat_id}: {e}")
        if sent_any and not errors:
            return {"success": True, "detail": "ok"}
        if sent_any:
            return {"success": True, "detail": "partial: " + "; ".join(errors)}
        return {"success": False, "detail": "; ".join(errors) or "unknown error"}

    # Не настроено — демо-режим
    log.info("Telegram не настроен. Заказ (демо):\n%s", text)
    return {
        "success": False,
        "detail": "Telegram не настроен (TELEGRAM_BOT_TOKEN/TELEGRAM_CHAT_ID). Заказ сохранён в базе.",
    }
