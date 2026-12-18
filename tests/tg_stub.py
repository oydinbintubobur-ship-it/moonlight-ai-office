# -*- coding: utf-8 -*-
"""Telethon'нинг ҲАҚИҚИЙ типлари билан ёзилган сохта клиент: адаптер расмий MTProto сўровларини тўғри тузишини текширади (тармоқсиз)."""
import types as pytypes


def make(T):
    TC, f, t, u, e = T._telethon()
    nextid = [3000000000]

    class Msg:
        def __init__(s, txt): s.raw_text = txt

    class Conv:
        def __init__(s, script): s.script, s.sent = list(script), []
        def __enter__(s): return s
        def __exit__(s, *a): pass
        def send_message(s, m): s.sent.append(m)
        def get_response(s): return Msg(s.script.pop(0))

    class Client:
        def __init__(s, bot_reply=None):
            s.reqs = []
            s.bot_reply = bot_reply or ["Alright", "Good. Now choose a username", "Done! Use this token:\n7123456789:AAH" + "x" * 32 + "\nKeep it safe"]
        def __call__(s, r):
            s.reqs.append(r)
            if type(r).__name__ == "CreateChannelRequest":
                nextid[0] += 1
                ch = t.Channel(id=nextid[0], title=r.title, photo=t.ChatPhotoEmpty(), date=None, megagroup=bool(r.megagroup), broadcast=bool(r.broadcast), forum=bool(r.forum), access_hash=1)
                return pytypes.SimpleNamespace(chats=[ch])
            return True
        def get_me(s): return pytypes.SimpleNamespace(id=42)
        def get_entity(s, x):
            return t.InputPeerChannel(abs(x) % 10**10, 1) if isinstance(x, int) else t.InputPeerUser(5, 6)
        def conversation(s, *a, **k): return Conv(s.bot_reply)
    return Client
