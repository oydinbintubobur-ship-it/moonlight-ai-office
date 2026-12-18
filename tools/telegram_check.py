# -*- coding: utf-8 -*-
"""Telegram уланишини ТЕКШИРАДИ (фақат ўқиш: getMe, getWebhookInfo, ихтиёрий getChat). Ҳеч нарса юбормайди."""
import os
import sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "src"))
from aico.telegram_api import Telegram, TelegramError  # noqa: E402

try:
    tg = Telegram()
    me = tg.call("getMe")
    print("Бот топилди: @%s (id %s), номи: %s" % (me.get("username"), me.get("id"), me.get("first_name")))
    print("  гуруҳга қўшила олади:", me.get("can_join_groups"), "| барча хабарларни ўқийди:", me.get("can_read_all_group_messages"))
    wh = tg.call("getWebhookInfo")
    print("Webhook:", wh.get("url") or "йўқ", "| кутаётган янгиланишлар:", wh.get("pending_update_count"))
    if wh.get("url"):
        print("  ОГОҲЛАНТИРИШ: бот бошқа жойда webhook билан ишлаяпти; getUpdates билан ўқиш мумкин эмас.")
    if tg.group_id:
        ch = tg.call("getChat", {"chat_id": tg.group_id})
        print("Гуруҳ:", ch.get("title"), "| тури:", ch.get("type"), "| топиклар (forum):", ch.get("is_forum"))
    else:
        print("TELEGRAM_GROUP_ID ҳали берилмаган.")
except TelegramError as e:
    print("ХАТО:", e)
    sys.exit(1)
