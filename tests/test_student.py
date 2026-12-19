# -*- coding: utf-8 -*-
"""CEO suhbati, o'quvchi o'rnatuvchisi va zaxira testlari (tashqi xizmatsiz)."""
import json, sys, tempfile, unittest
from pathlib import Path
R = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(R / "src")); sys.path.insert(0, str(R / "setup"))
from aico import ceo_chat  # noqa: E402
import student_install as si  # noqa: E402
import backup  # noqa: E402


class CeoParse(unittest.TestCase):
    def test_valid_delegate(self):
        r = ceo_chat.parse('{"reply":"ok","delegate":{"agent":"seo","task":"kalit so\'zlar"},"remember":["maqsad: kurs sotish"]}')
        self.assertEqual(r["delegate"]["agent"], "seo"); self.assertEqual(r["remember"], ["maqsad: kurs sotish"])

    def test_untrusted_output_rejected(self):
        r = ceo_chat.parse('{"reply":"ok","delegate":{"agent":"root","task":"rm -rf"},"remember":[]}')
        self.assertIsNone(r["delegate"])
        self.assertIsNone(ceo_chat.parse("matn, json yo'q"))
        self.assertIsNone(ceo_chat.parse('{"reply":"  "}'))

    def test_secrets_not_remembered(self):
        for s in ("token: 123456789:ABCdefGhIJKlmNoPQRsTUVwxyZ0123456789", "parol = qwerty123", "a" * 10 + "0123456789abcdef0123456789abcdef"):
            self.assertIsNone(ceo_chat.clean_fact(s), s)
        self.assertEqual(ceo_chat.clean_fact("auditoriya: 18-30 yosh"), "auditoriya: 18-30 yosh")

    def test_memory_and_fallback(self):
        with tempfile.TemporaryDirectory() as d:
            ceo_chat.MEM_PATH = str(Path(d) / "m.json"); ceo_chat.STATE_DIR = d
            out = ceo_chat.chat("salom", "X", caller=lambda s, u: '{"reply":"Salom!","delegate":null,"remember":["sen deb gaplash"]}')
            self.assertEqual(out["reply"], "Salom!")
            seen = []
            ceo_chat.chat("yana", "X", caller=lambda s, u: seen.append(u) or '{"reply":"ha","delegate":null,"remember":[]}')
            self.assertIn("sen deb gaplash", seen[0]); self.assertIn("Salom!", seen[0])      # xotira va tarix keyingi chaqiruvga ketdi
            def boom(s, u): raise RuntimeError("claude yo'q")
            self.assertIsNone(ceo_chat.chat("x", "X", caller=boom))                           # xato bo'lsa eski yo'l


class Installer(unittest.TestCase):
    def test_host_validation(self):
        for bad in ("root", "a b@c", "x@y; rm -rf /", "$(id)@h"):
            with self.assertRaises(SystemExit): si.ssh_base(bad)
        self.assertIn("BatchMode=yes", si.ssh_base("u@1.2.3.4"))

    def test_plan_is_dry_and_no_secrets_in_tar(self):
        self.assertTrue(si.server_install("u@h", dry=True))
        cmd = " ".join(si.build_tar_cmd())
        for must in (".env", "real", "*.session", "cloudflare_keys.env"):
            self.assertIn("--exclude=" + must, cmd)

    def test_with_secrets_only_telegram_keys(self):
        sent = []
        def fake(args, **kw):
            if kw.get("input") and ".env" in args[-1]: sent.append(kw["input"])
            class P: returncode = 0; stdout = "ok"; stderr = ""
            return P()
        orig_popen, orig_root = si.subprocess.Popen, si.ROOT
        tmp = tempfile.mkdtemp()
        Path(tmp, ".env").write_text("TELEGRAM_BOT_TOKEN=1:fake\nTELEGRAM_GROUP_ID=-1\nCLOUDFLARE_API_TOKEN=secret1\nGH_DISPATCH_TOKEN=secret2\nSTUDIO_PASSPHRASE=p\nTELEGRAM_API_HASH=h\n", encoding="utf-8")
        si.ROOT = Path(tmp)
        si.subprocess.Popen = lambda *a, **k: type("T", (), {"stdout": None})()
        try:
            si.server_install("u@h", with_secrets=True, dry=False, run=fake)
        finally:
            si.subprocess.Popen, si.ROOT = orig_popen, orig_root
        txt = "".join(sent)
        self.assertIn("TELEGRAM_BOT_TOKEN", txt)
        for k in ("CLOUDFLARE", "GH_", "SCHEDULER", "STUDIO_PASSPHRASE", "TELEGRAM_API_HASH"):
            self.assertNotIn(k, txt)


class Backup(unittest.TestCase):
    def test_backup_excludes_secrets_and_rollback_keeps_them(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d) / "off"; (root / "real" / "secrets").mkdir(parents=True); (root / "src").mkdir()
            (root / ".env").write_text("TOKEN=secret"); (root / "real" / "secrets" / "x.session").write_text("s")
            (root / "src" / "a.py").write_text("v1")
            backup.ROOT = root; backup.DEST = Path(d) / "bk"
            b = backup.create("t")
            import tarfile
            names = tarfile.open(b).getnames()
            self.assertEqual(names, ["src/a.py"])
            (root / "src" / "a.py").write_text("v2"); (root / ".env").write_text("TOKEN=new")
            backup.rollback()
            self.assertEqual((root / "src" / "a.py").read_text(), "v1")
            self.assertEqual((root / ".env").read_text(), "TOKEN=new")        # sirga tegilmadi


class PlanAndSchedule(unittest.TestCase):
    def setUp(self):
        import datetime
        from aico import content_plan, channel_schedule
        self.cp, self.cs, self.dt = content_plan, channel_schedule, datetime
        self.d = tempfile.mkdtemp()
        self.cp.STATE_DIR = self.d; self.cp.PATH = str(Path(self.d) / "plans.json")
        self.cs.STATE_DIR = self.d; self.cs.LEDGER = str(Path(self.d) / "sched.jsonl")

    def test_plan_generate_approve_once(self):
        raw = json.dumps({"items": [{"day": i, "time": "25:99" if i == 1 else "10:30", "title": "t%d" % i, "format": "x", "hook": "h", "caption": "c"} for i in range(1, 10)]})
        p = self.cp.generate("reja", 7, [], lambda s, u: raw)
        self.assertEqual(len(p["items"]), 7)                                  # 7 dan ko'p bo'lmaydi
        self.assertEqual(p["items"][0]["time"], "19:00"); self.assertEqual(p["items"][0]["format"], "reels")   # yaroqsiz qiymat tuzatildi
        self.assertEqual(self.cp.decide(p["id"], True)["status"], "approved")
        self.assertIsNone(self.cp.decide(p["id"], False))                     # ikki marta qaror yo'q
        self.assertIsNone(self.cp.generate("x", 1, [], lambda s, u: "json yo'q"))

    def test_schedule_gates_dedup_retry_alert(self):
        when = self.dt.datetime.now(self.dt.timezone.utc) + self.dt.timedelta(hours=2)
        sent, alerts = [], []
        ok = lambda ch, w, t, m: sent.append(t) or 77
        self.assertEqual(self.cs.schedule(-100, when, "salom", ok)["status"], "refused")                          # tasdiqsiz
        self.assertEqual(self.cs.schedule(-100, self.dt.datetime.now(self.dt.timezone.utc), "x", ok, approved_by_owner=True)["status"], "refused")  # o'tgan vaqt
        self.assertEqual(self.cs.schedule(-100, when, "salom", ok, approved_by_owner=True)["status"], "scheduled")
        self.assertEqual(self.cs.schedule(-100, when, "salom", ok, approved_by_owner=True)["status"], "duplicate")  # dublikat yo'q
        self.assertEqual(sent, ["salom"])
        n = []
        def bad(ch, w, t, m): n.append(1); raise RuntimeError("tarmoq")
        r = self.cs.schedule(-100, when, "boshqa", bad, approved_by_owner=True, alert=alerts.append, sleep=lambda s: None)
        self.assertEqual((r["status"], len(n), len(alerts)), ("failed", 3, 1))


class VideoStyles(unittest.TestCase):
    def setUp(self):
        from aico import video_styles
        self.vs = video_styles
        self.dirs = []

    def _student(self):
        d = tempfile.mkdtemp(); self.vs.STATE_DIR = d; self.vs.PATH = str(Path(d) / "style_profile.json"); return d

    def test_profile_validation_and_isolation(self):
        self._student()
        self.vs.update(style="3d", palette={"bg1": "#ffffff", "bg2": "#000000", "accent": "#123456", "ink": "#abcdef"})
        self.vs.update(style="evil", palette={"bg1": "url(x)", "bg2": "#000", "accent": "#1", "ink": "#2"})   # yaroqsizlar e'tiborga olinmaydi
        a = self.vs.load(); self.assertEqual(a["style"], "3d"); self.assertEqual(a["palette"]["accent"], "#123456")
        self._student()                                                                                      # boshqa o'quvchi: bo'sh profil
        self.assertIsNone(self.vs.load()["style"])

    def test_closest_style_and_palette(self):
        self.assertEqual(self.vs.closest_style({"look": {"style": "2D animation"}}), "cartoon")
        self.assertEqual(self.vs.closest_style({"look": {"style": "realistic live camera"}}), "realistic")
        self.assertEqual(self.vs.closest_style({}), "motion")
        self.assertIsNone(self.vs.sanitize_palette({"bg1": "red"}))
        self.assertTrue(self.vs.STYLES["realistic"]["paid"]); self.assertFalse(self.vs.STYLES["cartoon"]["paid"])

    def test_ceo_video_field_validated(self):
        r = ceo_chat.parse('{"reply":"ok","video":{"style":"cartoon","topic":"x"}}')
        self.assertEqual(r["video"]["style"], "cartoon")
        self.assertIsNone(ceo_chat.parse('{"reply":"ok","video":{"style":"rm -rf","topic":"x"}}')["video"])

    def test_realistic_is_never_rendered_locally(self):
        with self.assertRaises(ValueError):
            self.vs.render_styled({}, "realistic", "b", "o.mp4", tempfile.mkdtemp())

    def test_schedule_needs_two_step_and_approved_status(self):
        # video tasdiqlanmagan bo'lsa rejalashtirish tugmasi hech narsa qilmaydi (kodda tekshiriladi)
        import inspect
        from aico import telegram_bot
        src = inspect.getsource(telegram_bot.MoonBot.schedule_callback)
        self.assertIn('approved_for_instagram', src); self.assertIn("approved_by_owner=True", src); self.assertIn('kind == "vsc"', src)



class MediaBridgeTests(unittest.TestCase):
    def test_not_configured_and_validation(self):
        import tempfile, os, io, json
        import media_bridge as mb
        f = tempfile.NamedTemporaryFile(suffix=".mp4", delete=False); f.write(b"\x00\x00\x00\x18ftypmp42" + b"0" * 50); f.close()
        try:
            with self.assertRaises(mb.BridgeError):
                mb.upload(f.name, {})
            class R:
                def __init__(s, b): s.b = b
                def read(s): return s.b
                def __enter__(s): return s
                def __exit__(s, *a): return False
            env = {"MEDIA_BRIDGE_URL": "https://x.example", "MEDIA_BRIDGE_KEY": "k" * 40}
            ok = mb.upload(f.name, env, opener=lambda req, timeout: R(json.dumps({"url": "https://github.com/o/r/releases/download/t/v.mp4"}).encode()))
            self.assertTrue(ok.startswith("https://github.com/"))
            with self.assertRaises(mb.BridgeError):
                mb.upload(f.name, env, opener=lambda req, timeout: R(json.dumps({"url": "javascript:alert(1)"}).encode()))
        finally:
            os.unlink(f.name)


class AvatarInstallTests(unittest.TestCase):
    def test_gate_idempotent_and_no_secret(self):
        import avatars_install as av, tempfile, shutil
        tmp = Path(tempfile.mkdtemp())
        try:
            av.AV, av.STATE, av.CFG = tmp / "av", tmp / "state.json", tmp / "company.json"
            av.AV.mkdir()
            for n in ("logo", "ceo", "seo"):
                (av.AV / (n + ".png")).write_bytes(b"\x89PNG" + b"0" * 10)
            av.STATE.write_text(json.dumps({"topics": {"3": {"name": "CEO", "agent": "ceo"}, "5": {"name": "SEO", "agent": "seo"}, "9": {"name": "R", "agent": "ready"}}}), encoding="utf-8")

            class TG:
                group_id = "-100"; calls = []
                def call(self, m, p=None):
                    self.calls.append(m)
                    return [] if m == "getForumTopicIconStickers" else True
            sent = []
            def send(tg, method, fields, field, path):
                sent.append(method); return {"message_id": 7}
            av.CFG.write_text(json.dumps({}), encoding="utf-8")
            self.assertEqual(av.install(TG(), send)[0], "skipped")      # tasdiqsiz hech narsa yuborilmaydi
            self.assertEqual(sent, [])
            av.CFG.write_text(json.dumps({"avatars_approved": True}), encoding="utf-8")
            s, n = av.install(TG(), send)
            self.assertEqual(s, "done"); self.assertEqual(sent.count("setChatPhoto"), 1); self.assertEqual(sent.count("sendPhoto"), 2)
            sent.clear()
            av.install(TG(), send)                                       # qayta: dublikat yo'q
            self.assertEqual(sent, [])
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

if __name__ == "__main__":
    unittest.main(verbosity=1)
