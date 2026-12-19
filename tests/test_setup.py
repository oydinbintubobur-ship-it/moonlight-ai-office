# -*- coding: utf-8 -*-
"""Ўрнатиш тизими тестлари: сирлар, қайта бошлаш, Telegram (сохта сервер), булут режаси, QR, овоз, махфийлик сканери.
Ҳақиқий хизматга уланмайди, пул сарфламайди."""
import hashlib
import io
import time
import base64
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
SETUP = REPO / "setup"
sys.path.insert(0, str(SETUP))
sys.path.insert(0, str(REPO / "src"))


def sandbox():
    """Тоза «янги фойдаланувчи» папкаси: фақат шаблон файллар."""
    d = Path(tempfile.mkdtemp())
    for f in (".env.example", "cloudflare_keys.env.example"):
        shutil.copy(REPO / f, d / f)
    (d / "config").mkdir()
    shutil.copy(REPO / "config" / "company.example.json", d / "config" / "company.example.json")
    return d


def run_py(script, root, *args, env=None):
    e = dict(os.environ, MOONLIGHT_ROOT=str(root), PYTHONUTF8="1")
    e.update(env or {})
    r = subprocess.run([sys.executable, str(script), *args], capture_output=True, text=True, encoding="utf-8", env=e, timeout=60)
    return r.returncode, (r.stdout or "") + (r.stderr or "")


class FakeTelegram(BaseHTTPRequestHandler):
    topics = []
    forum_user = 777
    multi = False

    def log_message(self, *a):
        pass

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
        m = self.path.rsplit("/", 1)[-1]
        if m == "getMe":
            r = {"id": 1, "username": "test_bot", "is_bot": True}
        elif m == "getUpdates":
            r = [{"update_id": i, "message": {"chat": {"id": -100123, "type": "supergroup", "is_forum": True}, "from": {"id": u, "is_bot": False}, "text": "салом"}}
                 for i, u in enumerate([FakeTelegram.forum_user] + ([888] if FakeTelegram.multi else []))]
        elif m == "createForumTopic":
            FakeTelegram.topics.append(body["name"])
            r = {"message_thread_id": 100 + len(FakeTelegram.topics), "name": body["name"]}
        else:
            r = {}
        out = json.dumps({"ok": True, "result": r}).encode()
        self.send_response(200); self.send_header("Content-Type", "application/json"); self.end_headers(); self.wfile.write(out)


class T(unittest.TestCase):
    def test_env_writer_and_redaction(self):
        d = sandbox()
        os.environ["MOONLIGHT_ROOT"] = str(d)
        import importlib, common
        importlib.reload(common)
        p = d / ".env"
        p.write_text("# izoh\nA=1\nSTUDIO_PASSPHRASE=\nB=2\n", encoding="utf-8")
        common.set_env_value(p, "STUDIO_PASSPHRASE", "super-secret-value-123")
        common.set_env_value(p, "NEW", "x")
        t = p.read_text(encoding="utf-8")
        self.assertIn("# izoh", t); self.assertIn("A=1", t); self.assertIn("B=2", t); self.assertIn("NEW=x", t)
        self.assertEqual(t.count("STUDIO_PASSPHRASE="), 1)
        self.assertNotIn("super-secret-value-123", common.redact("log: super-secret-value-123 ok"))
        common.log("токен super-secret-value-123 ёзилди")
        self.assertNotIn("super-secret-value-123", (d / "setup" / "setup.log").read_text(encoding="utf-8"))
        st = common.State(); st.set("x", "done", "n super-secret-value-123")
        self.assertNotIn("super-secret-value-123", (d / "setup" / ".state.json").read_text(encoding="utf-8"))
        self.assertEqual(common.State().get("x")["status"], "done")        # қайта очилганда эслайди
        os.environ.pop("MOONLIGHT_ROOT")

    def test_config_step_is_idempotent_and_hides_secrets(self):
        d = sandbox()
        rc, out = run_py(SETUP / "bootstrap.py", d, "run", "--only", "config")
        self.assertEqual(rc, 0, out)
        env1 = (d / ".env").read_text(encoding="utf-8")
        pw = re.search(r"STUDIO_PASSPHRASE=(.+)", env1).group(1)
        self.assertRegex(pw, r"^[a-z2-9]{5}(-[a-z2-9]{5}){3}$")
        self.assertNotIn(pw, out)                                       # экранга чиқмайди
        for k in ("SCHEDULER_STATUS_TOKEN", "SCHEDULER_PULL_TOKEN", "SCHEDULER_SESSION_SECRET"):
            self.assertRegex(env1, k + r"=\S{20,}")
        rc, out = run_py(SETUP / "bootstrap.py", d, "run", "--only", "config")
        self.assertIn("ўтказилди", out)                                  # қайта бошлаганда тайёр қадам ўтказилади
        self.assertEqual((d / ".env").read_text(encoding="utf-8"), env1)  # сирлар ўзгармади
        self.assertTrue((d / "cloudflare_keys.env").exists() and (d / "config" / "company.json").exists())
        self.assertTrue((d / "real" / "workspace" / "REAL_WORKSPACE.txt").exists())
        rc, out = run_py(SETUP / "bootstrap.py", d, "status")
        self.assertIn("config", out)

    def test_check_reruns_broken_step(self):
        d = sandbox()
        run_py(SETUP / "bootstrap.py", d, "run", "--only", "config")
        (d / "config" / "company.json").unlink()                         # фойдаланувчи файлни ўчирди
        rc, out = run_py(SETUP / "bootstrap.py", d, "run", "--only", "config")
        self.assertNotIn("ўтказилди", out)
        self.assertTrue((d / "config" / "company.json").exists())

    def test_telegram_setup_with_fake_server(self):
        srv = HTTPServer(("127.0.0.1", 0), FakeTelegram)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        FakeTelegram.topics = []
        d = sandbox()
        run_py(SETUP / "bootstrap.py", d, "run", "--only", "config")
        tok = "123456789:" + "A" * 35
        e = {"TELEGRAM_API_BASE": "http://127.0.0.1:%d" % srv.server_port}
        # 1) токен йўқ -> эгадан сўрайди
        rc, out = run_py(SETUP / "telegram_setup.py", d, env=e)
        self.assertEqual(rc, 3); self.assertIn("BotFather", out)
        # 2) токен бор -> гуруҳ топилади, топиклар яратилади
        (d / ".env").write_text((d / ".env").read_text(encoding="utf-8").replace("TELEGRAM_BOT_TOKEN=", "TELEGRAM_BOT_TOKEN=" + tok), encoding="utf-8")
        rc, out = run_py(SETUP / "telegram_setup.py", d, env=e)
        self.assertEqual(rc, 0, out)
        env = (d / ".env").read_text(encoding="utf-8")
        self.assertIn("TELEGRAM_GROUP_ID=-100123", env); self.assertIn("TELEGRAM_OWNER_USER_ID=777", env)
        st = json.loads((d / "real" / "workspace" / "telegram" / "state.json").read_text(encoding="utf-8"))
        self.assertEqual({t["agent"] for t in st["topics"].values()}, {"ceo", "marketing", "creator", "seo", "sales", "it", "qa", "ready", "reports", "rules"})
        self.assertEqual(sorted(FakeTelegram.topics), sorted(["AI CEO — Директор", "Marketing", "Creator", "SEO", "Sales", "IT & Automation", "QA", "Тайёр ишлар", "Ҳисоботлар", "Қоидалар"]))
        # 3) қайта ишга туширилса, янги топик яратилмайди
        rc, out = run_py(SETUP / "telegram_setup.py", d, env=e)
        self.assertEqual(rc, 0); self.assertEqual(len(FakeTelegram.topics), 10)
        self.assertNotIn(tok, out)
        # REAL панел иш папкаси Telegram ҳолатидан кейин ҳам рад этилмаслиги керак (sandbox_guard ҳимояси юмшатилмайди)
        code = ("import sys; sys.path.insert(0, %r); from aico import core; from aico.storage import Store; Store(%r); print('OK')"
                % (str(REPO / "src"), str(d / "real" / "workspace")))
        r = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, encoding="utf-8", env=dict(os.environ, AICO_MODE="real", PYTHONUTF8="1"))
        self.assertIn("OK", r.stdout + r.stderr)
        # 4) бир нечта одам ёзган гуруҳда эгани тахмин қилмайди
        FakeTelegram.multi = True
        d2 = sandbox(); run_py(SETUP / "bootstrap.py", d2, "run", "--only", "config")
        (d2 / ".env").write_text((d2 / ".env").read_text(encoding="utf-8").replace("TELEGRAM_BOT_TOKEN=", "TELEGRAM_BOT_TOKEN=" + tok), encoding="utf-8")
        (d2 / ".env").write_text((d2 / ".env").read_text(encoding="utf-8") + "TELEGRAM_GROUP_ID=-100123\n", encoding="utf-8")
        rc, out = run_py(SETUP / "telegram_setup.py", d2, env=e)
        self.assertEqual(rc, 3); self.assertIn("OWNER", out)
        FakeTelegram.multi = False
        srv.shutdown()

    def test_cloud_dry_run_plan_and_no_leak(self):
        d = sandbox()
        run_py(SETUP / "bootstrap.py", d, "run", "--only", "config")
        (d / "cloudflare_keys.env").write_text("CLOUDFLARE_API_TOKEN=cf-test-token-aaaaaaaa\nCLOUDFLARE_ACCOUNT_ID=\nGH_DISPATCH_TOKEN=gh-test-token-bbbbbbbb\n", encoding="utf-8")
        rc, out = run_py(SETUP / "cloud_deploy.py", d, "--dry-run")
        self.assertEqual(rc, 0, out)
        for must in ("d1 create", "--file=schema.sql", "secret put STATUS_TOKEN", "secret put GH_TOKEN", "secret put LOGIN_VERIFIER", "secret put SESSION_SECRET",
                     "secret put PULL_TOKEN", "deploy", "repo create", "--public", "STUDIO_PASSPHRASE", "wrangler@4.176.0"):
            self.assertIn(must, out)
        pw = re.search(r"STUDIO_PASSPHRASE=(.+)", (d / ".env").read_text(encoding="utf-8")).group(1)
        for secret in (pw, "cf-test-token-aaaaaaaa", "gh-test-token-bbbbbbbb"):
            self.assertNotIn(secret, out)
        # ҳақиқий режим: розиликсиз ошкор репо/аккаунт ўзгариши бажарилмайди
        rc, out = run_py(SETUP / "cloud_deploy.py", d)
        self.assertEqual(rc, 3); self.assertIn("consents", out)

    def test_login_verifier_matches_node(self):
        import cloud_deploy
        pw = "abcde-fghjk-mnpqr-stuvw"
        js = "const c=require('crypto');process.stdout.write(c.pbkdf2Sync(process.argv[1],'moonlight-login-v1',100000,32,'sha256').toString('base64'))"
        out = subprocess.run(["node", "-e", js, pw], capture_output=True, text=True).stdout
        self.assertEqual(cloud_deploy.login_verifier(pw), out)
        self.assertEqual(cloud_deploy.login_verifier(" %s\n" % pw), out)        # бўшлиқлар кесилади

    def test_qr_page_has_no_plaintext_secret(self):
        if not (SETUP / "node_modules").exists():
            r = subprocess.run(["npm", "ci", "--no-audit", "--no-fund"], cwd=str(SETUP), capture_output=True, text=True, shell=(os.name == "nt"))
            self.assertEqual(r.returncode, 0, r.stderr)
        out = Path(tempfile.mkdtemp()) / "qr.html"
        pw = "abcde-fghjk-mnpqr-stuvw"
        r = subprocess.run(["node", str(SETUP / "qr.mjs"), "https://example.workers.dev", str(out)], env=dict(os.environ, STUDIO_PASSPHRASE=pw), capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        html = out.read_text(encoding="utf-8")
        self.assertIn("<svg", html); self.assertNotIn(pw, html)

    def test_voice_is_optional(self):
        from aico import voice_in
        self.assertIsNone(voice_in.transcribe("/no/such/file.ogg"))

    def test_agent_prompts_follow_company_config(self):
        src = (REPO / "src" / "aico" / "telegram_bot.py").read_text(encoding="utf-8")
        self.assertIn("brand.COMPANY", src)


class DiagnosisOnboardingOps(unittest.TestCase):
    def test_doctor_fixes_safely_and_never_prints_secrets(self):
        d = sandbox()
        (d / ".env.example").write_text((REPO / ".env.example").read_text(encoding="utf-8"), encoding="utf-8")
        common_env = d / ".env"
        shutil.copy(d / ".env.example", common_env)
        secret = "SUPERSECRETVALUE123456"
        with open(common_env, "a", encoding="utf-8") as f:
            f.write("\nSTUDIO_PASSPHRASE=%s\n" % secret)
        rc, out = run_py(SETUP / "doctor.py", d, "--json")
        data = json.loads(out.strip().splitlines()[-1])
        self.assertNotIn(secret, out)
        self.assertTrue(all(r["status"] in ("ok", "warn", "fail", "info") for r in data["rows"]))
        self.assertFalse((d / "real" / "workspace" / "REAL_WORKSPACE.txt").exists())          # --fix бўлмаса тегмайди
        rc, out = run_py(SETUP / "doctor.py", d, "--fix", "--json")
        self.assertTrue((d / "real" / "workspace" / "REAL_WORKSPACE.txt").exists())
        self.assertTrue((d / "config" / "company.json").exists())

    def test_onboarding_is_one_time(self):
        d = sandbox()
        rc, out = run_py(SETUP / "onboard.py", d)
        self.assertEqual(rc, 1)                                                              # маълумотсиз тугалланмайди
        rc, out = run_py(SETUP / "onboard.py", d, "--name", "Тест ЖШЖ", "--description", "оддий тавсиф", "--consent-public-repo")
        self.assertEqual(rc, 0, out)
        c = json.loads((d / "config" / "company.json").read_text(encoding="utf-8"))
        self.assertTrue(c["onboarded"] and c["company_name"] == "Тест ЖШЖ" and c["consents"]["public_studio_repo"])
        self.assertFalse(c["consents"]["cloudflare_account_changes"])                        # берилмаган розилик ёқилмайди
        rc, out = run_py(SETUP / "onboard.py", d, "--consent-autostart")                     # қайта сўрамайди, ном сақланади
        c = json.loads((d / "config" / "company.json").read_text(encoding="utf-8"))
        self.assertEqual((rc, c["company_name"], c["consents"]["autostart"]), (0, "Тест ЖШЖ", True))

    def test_it_and_qa_agents_exist_and_it_report_is_safe(self):
        from aico import ops_agents
        self.assertTrue((REPO / ".claude" / "agents" / "ai-it.md").exists() and (REPO / ".claude" / "agents" / "ai-qa.md").exists())
        rep = ops_agents.it_report(net=False)
        self.assertIn("AI IT", rep)
        self.assertNotRegex(rep, r"\b\d{8,10}:[A-Za-z0-9_-]{35}\b")

    def test_telegram_topics_include_it_qa_ready(self):
        import telegram_setup
        want = {"AI CEO — Директор", "Marketing", "Creator", "SEO", "Sales", "IT & Automation", "QA", "Тайёр ишлар", "Ҳисоботлар", "Қоидалар"}
        self.assertEqual({t for t, a in telegram_setup.TOPICS}, want)
        self.assertEqual((telegram_setup.AGENT_OF["it"], telegram_setup.AGENT_OF["qa"], telegram_setup.AGENT_OF["tayyor ishlar"]), ("it", "qa", "ready"))


class UniversalInstaller(unittest.TestCase):
    def test_connector_registry_is_honest_and_complete(self):
        reg = json.loads((REPO / "connectors" / "connectors.json").read_text(encoding="utf-8"))["connectors"]
        ids = {c["id"] for c in reg}
        for need in ("github", "telegram", "cloudflare", "instagram", "facebook", "youtube", "tiktok", "windsor_analytics", "vidiq", "elevenlabs"):
            self.assertIn(need, ids)
        by = {c["id"]: c for c in reg}
        self.assertIn("ПОСТ ЖОЙЛАМАЙДИ", " ".join(by["windsor_analytics"]["not"]))          # аналитика ≠ нашр коннектори
        self.assertIn("ПУЛЛИК", " ".join(by["elevenlabs"]["not"]))
        self.assertTrue(by["tiktok"]["not"] and by["vidiq"]["not"])                          # чекловлар яширилмаган
        for c in reg:
            for k in ("name", "connect", "what", "not", "student_does", "live_check", "cost"):
                self.assertIn(k, c, c["id"])
            self.assertIn(c["connect"], ("automatic", "claude_oauth", "student_key"))
        # ҳеч қандай шахсий аккаунт йўқ
        self.assertNotRegex(json.dumps(reg, ensure_ascii=False), r"moonlight_ai__|oydinbintubobur|@moonlight")

    def test_unchecked_connectors_are_never_reported_connected(self):
        d = sandbox()
        rc, out = run_py(SETUP / "connectors.py", d, "--json")
        rows = {r["id"]: r for r in json.loads(out.strip().splitlines()[-1])}
        for i in ("instagram", "facebook", "youtube", "tiktok", "vidiq", "elevenlabs", "windsor_analytics"):
            self.assertEqual(rows[i]["status"], "unchecked", i)                             # далил (--record) йўқ → уланган эмас
        self.assertNotEqual(rows["telegram"]["status"], "connected")                         # токен йўқ
        rc, out = run_py(SETUP / "connectors.py", d, "--record", "instagram=connected:тест")
        rc, out = run_py(SETUP / "connectors.py", d, "--json")
        rows = {r["id"]: r for r in json.loads(out.strip().splitlines()[-1])}
        self.assertEqual(rows["instagram"]["status"], "connected")
        self.assertIn("Claude текширди", rows["instagram"]["source"])

    def test_install_deps_plan_uses_official_package_managers_only(self):
        import install_deps as idp
        os.environ["MOONLIGHT_FAKE_MISSING"] = "node,ffmpeg,git"
        try:
            items = idp.plan()
            ids = {i["tool"]: i["cmd"] for i in items}
            if idp.platform_kind() == "windows" and shutil.which("winget"):
                self.assertIn("OpenJS.NodeJS.LTS", ids["node"]); self.assertIn("Gyan.FFmpeg", ids["ffmpeg"]); self.assertIn("Git.Git", ids["git"])
            for c in ids.values():
                if c:
                    self.assertIn(c[0], ("winget", "brew", "sudo"))
                    self.assertNotIn("|", " ".join(c))                                        # curl|sh, irm|iex йўқ
            calls = []
            res = idp.apply([i for i in items if i["cmd"] and not i.get("manual")], runner=lambda c: calls.append(c) or 0)
            self.assertEqual(len(calls), len([i for i in items if i["cmd"] and not i.get("manual")]))
            self.assertTrue(all(r[1] == "ok" for r in res))
            self.assertEqual(idp.command_for("node", "linux")[0], "sudo")                     # Linux: скрипт ўзи ишга туширмайди
            self.assertTrue([i for i in [{"cmd": idp.command_for("node", "linux"), "manual": True}] if i["manual"]])
        finally:
            os.environ.pop("MOONLIGHT_FAKE_MISSING", None)

    def test_student_guide_cards_exist_for_every_personal_step(self):
        import guide
        for step in ("onboarding", "telegram", "cloud", "qr", "connectors", "autostart"):
            c = guide.card(step)
            self.assertTrue(c and "қадам" in c.lower() or step == "onboarding", step)
        self.assertIn("my.telegram.org", guide.card("telegram")); self.assertIn("@BotFather", guide.card("telegram_manual"))
        self.assertIn("QR", guide.card("qr"))

    def test_two_students_are_fully_isolated(self):
        a, b = sandbox(), sandbox()
        for d, name in ((a, "Нилуфар"), (b, "Жасур")):
            rc, out = run_py(SETUP / "bootstrap.py", d, "run", "--only", "config")
            self.assertEqual(rc, 0, out)
            rc, out = run_py(SETUP / "onboard.py", d, "--name", name, "--description", "тест")
            self.assertEqual(rc, 0, out)
        ea, eb = (common_read(a / ".env"), common_read(b / ".env"))
        for k in ("STUDIO_PASSPHRASE", "SCHEDULER_STATUS_TOKEN", "SCHEDULER_PULL_TOKEN", "SCHEDULER_SESSION_SECRET"):
            self.assertTrue(ea[k] and eb[k] and ea[k] != eb[k], k)                            # ҳар ўқувчида ўз тасодифий сирлари
        ca = json.loads((a / "config" / "company.json").read_text(encoding="utf-8"))
        cb = json.loads((b / "config" / "company.json").read_text(encoding="utf-8"))
        self.assertEqual((ca["company_name"], cb["company_name"]), ("Нилуфар", "Жасур"))
        # бири иккинчисининг папкасига ёзмайди
        self.assertFalse(set(os.listdir(a)) ^ set(os.listdir(b)))
        for tokfile in (a / ".env", b / ".env"):
            self.assertNotIn(ea["STUDIO_PASSPHRASE"] if tokfile == b / ".env" else eb["STUDIO_PASSPHRASE"], tokfile.read_text(encoding="utf-8"))

    def test_clone_remote_is_renamed_to_upstream(self):
        d = sandbox()
        subprocess.run(["git", "init", "-q"], cwd=str(d), check=True)
        subprocess.run(["git", "remote", "add", "origin", "https://github.com/someone/moonlight-ai-office.git"], cwd=str(d), check=True)
        rc, out = run_py(SETUP / "bootstrap.py", d, "run", "--only", "config")
        self.assertEqual(rc, 0, out)
        r = subprocess.run(["git", "remote"], cwd=str(d), capture_output=True, text=True)
        self.assertEqual(r.stdout.split(), ["upstream"])                                      # origin йўқ: муаллиф репосига тасодифан push бўлмайди

    def test_student_sees_own_brand_not_authors(self):
        bad = []
        for p in SecretScan().candidates():
            if p.is_file() and p.suffix in (".py", ".json", ".md", ".js", ".mjs", ".html", ".tsx", ".yml", ".toml", ".webmanifest", ".ps1", ".bat") and "tests" not in p.parts and p.name != "LICENSE":
                t = p.read_text(encoding="utf-8", errors="ignore")
                for needle in ("Moonlight AI", "moonlight-studio", "moonlight-scheduler", "Moonlight-AI-Office"):
                    if needle in t:
                        bad.append("%s:%s" % (p.relative_to(REPO), needle))
        self.assertEqual(bad, [])                                                         # видео белгиси, канал/бот номи, PWA, репо номлари — ўқувчиники

    def test_avatars_are_generated_free_valid_png_and_installed_per_topic(self):
        import avatar_gen, avatars_install as av, struct, zlib
        d = Path(tempfile.mkdtemp())
        avatar_gen.N = 48
        made = avatar_gen.generate(out=d, roles=["ceo", "logo"])
        self.assertEqual(made, ["ceo", "logo"])
        b = (d / "ceo.png").read_bytes()
        self.assertEqual(b[:8], b"\x89PNG\r\n\x1a\n")
        w, h = struct.unpack(">II", b[16:24]); self.assertEqual((w, h), (48, 48))
        self.assertEqual(avatar_gen.generate(out=d, roles=["ceo"]), [])                    # мавжудини қайта чизмайди
        # топикларга ўрнатиш: тасдиқ бўлмаса ҳеч нарса юборилмайди; бўлса ҳар агент топигига расм + қадаш
        av.AV, av.STATE, av.CFG = d, d / "state.json", d / "company.json"
        av.STATE.write_text(json.dumps({"topics": {"11": {"name": "A", "agent": "ceo"}, "12": {"name": "B", "agent": "ready"}}}), encoding="utf-8")
        sent = []
        tg = FakeTG(); tg.group_id = "-100555"; tg.base = ""; tg._token = ""
        av.CFG.write_text(json.dumps({"avatars_approved": False}), encoding="utf-8")
        self.assertEqual(av.install(tg, send=lambda *a: sent.append(a))[0], "skipped"); self.assertEqual(sent, [])
        av.CFG.write_text(json.dumps({"avatars_approved": True}), encoding="utf-8")
        st, note = av.install(tg, send=lambda t, m, f, fld, p: sent.append((m, f)) or {"message_id": 9})
        self.assertEqual(st, "done", note)
        self.assertIn(("setChatPhoto", {"chat_id": "-100555"}), [(m, f) for m, f in sent])
        photos = [f for m, f in sent if m == "sendPhoto"]
        self.assertEqual([f["message_thread_id"] for f in photos], ["11"])                  # фақат агентли топикка (ready йўқ)
        self.assertTrue(tg.pinned)
        n = len(sent); av.install(tg, send=lambda *a: sent.append(a) or {"message_id": 9})
        self.assertEqual(len(sent), n)                                                      # қайта ишга туширилса, такрор юборилмайди

    def test_no_author_accounts_in_tracked_files(self):
        bad = []
        for p in SecretScan().candidates():
            if p.is_file() and p.suffix in (".py", ".json", ".md", ".js", ".toml", ".yml", ".mjs", ".html") and p.name != "test_setup.py" and "reports" not in p.parts:
                t = p.read_text(encoding="utf-8", errors="ignore")
                for needle in ("moonlight_ai__", "9288971177", "1005671574164", "aikompaniya_bot", "17841419656439359"):
                    if needle in t:
                        bad.append("%s:%s" % (p.relative_to(REPO), needle))
        self.assertEqual(bad, [])


class FakeTG:
    """Bot API'нинг хотирадаги нусхаси (тармоқсиз): топиклар, хабарлар, қадаш, copyMessage."""
    def __init__(self, admin=True, forum=True):
        self.topics, self.sent, self.pinned, self.copied, self.admin, self.forum = {}, [], [], [], admin, forum
        self.group_id, self.owner_id, self.channel_id = "-100555", "42", "-100777"

    def call(self, m, p=None, timeout=0):
        p = p or {}
        if m == "getMe": return {"id": 9, "username": "x_bot"}
        if m == "createForumTopic":
            i = 10 + len(self.topics); self.topics[i] = p["name"]; return {"message_thread_id": i}
        if m == "sendMessage":
            self.sent.append(p); return {"message_id": 500 + len(self.sent)}
        if m == "pinChatMessage": self.pinned.append(p["message_id"]); return True
        if m == "getChat": return {"title": "T", "type": "supergroup" if int(p["chat_id"]) == -100555 else "channel", "is_forum": self.forum}
        if m == "getChatMember": return {"status": "administrator" if self.admin else "member", "can_manage_topics": self.admin, "can_post_messages": self.admin}
        if m == "editForumTopic":
            from aico.telegram_api import TelegramError
            if int(p["message_thread_id"]) in self.topics: raise TelegramError("editForumTopic: Bad Request: TOPIC_NOT_MODIFIED")
            raise TelegramError("editForumTopic: Bad Request: TOPIC_ID_INVALID")
        if m == "getWebhookInfo": return {"url": ""}
        if m == "copyMessage": self.copied.append(p); return {"message_id": 1}
        return {}


class FakeAdapter:
    def __init__(self, fail_at=None):
        self.calls, self.fail_at = [], fail_at
        self.token = "7%09d:AAH%s" % (123456789, "x" * 32)

    def _do(self, n):
        if self.fail_at == n:
            self.fail_at = None; raise RuntimeError("тармоқ узилди (%s)" % n)
        self.calls.append(n)

    def me_id(self): self._do("me"); return 4242
    def create_channel(self, t, a): self._do("channel"); self.ch_title = t; return -1002001
    def create_forum(self, t, a): self._do("forum"); self.gr_title = t; return -1002002
    def new_bot(self, name, username): self._do("bot"); self.bot_name = (name, username); return username, self.token
    def add_bot(self, cid, u, channel): self._do("admin_channel" if channel else "admin_group")
    def link_discussion(self, a, b): self._do("link")


class TelegramFromScratch(unittest.TestCase):
    def setUp(self):
        self.d = sandbox()
        os.environ["MOONLIGHT_ROOT"] = str(self.d)
        import importlib, common
        importlib.reload(common)
        import tg_account, telegram_setup
        importlib.reload(tg_account); importlib.reload(telegram_setup)
        self.common, self.tga, self.tgs = common, tg_account, telegram_setup
        (self.d / "config").mkdir(exist_ok=True)
        (self.d / "config" / "company.json").write_text(json.dumps({"company_name": "Нилуфар Академия"}, ensure_ascii=False), encoding="utf-8")
        (self.d / ".env").write_text("TELEGRAM_BOT_TOKEN=\n", encoding="utf-8")

    def tearDown(self):
        os.environ.pop("MOONLIGHT_ROOT", None)

    def test_provision_requires_consent(self):
        with self.assertRaises(PermissionError):
            self.tga.provision(FakeAdapter(), state_path=self.d / "p.json", env_path=self.d / ".env")

    def test_provision_creates_everything_once_names_and_saves_ids_without_leaking(self):
        a, lines = FakeAdapter(), []
        sp = self.d / "p.json"; sp.write_text(json.dumps({"consent": True}))
        st = self.tga.provision(a, state_path=sp, env_path=self.d / ".env", log=lines.append)
        self.assertEqual(a.calls, ["me", "channel", "forum", "bot", "admin_group", "admin_channel", "link"])
        self.assertEqual(a.ch_title, "Нилуфар Академия | AI")                       # ўқувчининг ўз номи, муаллифнинг брендисиз
        self.assertTrue(a.bot_name[1].endswith("_bot") and 5 <= len(a.bot_name[1]) <= 32 and re.fullmatch(r"[A-Za-z0-9_]+", a.bot_name[1]), a.bot_name)
        env = self.common.read_env(self.d / ".env")
        self.assertEqual((env["TELEGRAM_GROUP_ID"], env["TELEGRAM_CHANNEL_ID"], env["TELEGRAM_OWNER_USER_ID"]), ("-1002002", "-1002001", "4242"))
        self.assertEqual(env["TELEGRAM_BOT_TOKEN"], a.token)
        self.assertNotIn(a.token, "\n".join(lines))                                   # токен логга чиқмайди
        a2 = FakeAdapter(); self.tga.provision(a2, state_path=sp, env_path=self.d / ".env", log=lines.append)
        self.assertEqual(a2.calls, [])                                               # иккинчи марта ҳеч нарса яратилмайди

    def test_provision_resumes_after_failure_without_duplicates(self):
        sp = self.d / "p.json"; sp.write_text(json.dumps({"consent": True}))
        a = FakeAdapter(fail_at="admin_group")
        with self.assertRaises(RuntimeError):
            self.tga.provision(a, state_path=sp, env_path=self.d / ".env", log=lambda x: None)
        self.assertEqual(a.calls, ["me", "channel", "forum", "bot"])
        self.tga.provision(a, state_path=sp, env_path=self.d / ".env", log=lambda x: None)
        self.assertEqual(a.calls, ["me", "channel", "forum", "bot", "admin_group", "admin_channel", "link"])   # канал/бот қайта яратилмади

    def test_bot_username_retry_when_taken(self):
        sp = self.d / "p.json"; sp.write_text(json.dumps({"consent": True}))

        class A(FakeAdapter):
            n = 0
            def new_bot(s, name, u):
                A.n += 1
                return (None, None) if A.n == 1 else (u, s.token)
        self.tga.provision(A(), state_path=sp, env_path=self.d / ".env", log=lambda x: None)
        self.assertEqual(A.n, 2)

    def test_mtproto_adapter_builds_valid_official_requests(self):
        if not self.tga.ensure_telethon():
            self.skipTest("Telethon ўрнатиб бўлмади (офлайн)")
        sys.path.insert(0, str(REPO / "tests"))
        import tg_stub
        c = tg_stub.make(self.tga)()
        ad = self.tga.TelethonAdapter(c)
        self.assertEqual(ad.me_id(), 42)
        ch = ad.create_channel("Moonlight AI | X", "a"); gr = ad.create_forum("Moonlight AI | X — Жамоа", "a")
        self.assertTrue(str(ch).startswith("-100") and str(gr).startswith("-100") and ch != gr)       # Bot API форматидаги ID
        user, token = ad.new_bot("Moonlight AI | X", "moon_x_ab12_bot")
        self.assertEqual(user, "moon_x_ab12_bot"); self.assertRegex(token, r"^\d{6,}:[A-Za-z0-9_-]{30,}$")
        ad.add_bot(gr, user, channel=False); ad.add_bot(ch, user, channel=True); ad.link_discussion(ch, gr)
        r = {type(x).__name__: x for x in c.reqs}
        reqs = c.reqs
        self.assertTrue(reqs[0].broadcast and not reqs[0].megagroup)                                  # 1-чи: КАНАЛ
        self.assertTrue(reqs[1].megagroup and reqs[1].forum)                                          # 2-чи: СУПЕРГРУППА + Forum Topics
        admins = [x for x in reqs if type(x).__name__ == "EditAdminRequest"]
        self.assertTrue(admins[0].admin_rights.manage_topics and admins[0].admin_rights.pin_messages)  # гуруҳ: топикларни бошқариш
        self.assertTrue(admins[1].admin_rights.post_messages)                                         # канал: пост ҳуқуқи
        for x in reqs: self.assertTrue(len(bytes(x)) > 8)                                             # ҳар сўров MTProto'га сериалланади
        c2 = tg_stub.make(self.tga)(bot_reply=["ok", "ok", "Sorry, this username is already taken."])
        self.assertEqual(self.tga.TelethonAdapter(c2).new_bot("n", "taken_bot"), (None, None))        # банд username → қайта уриниш сигнали

    def test_topics_nine_rules_posted_and_pinned_once(self):
        tg = FakeTG()
        made = self.tgs.create_topics(tg, -100555, self.tgs.TOPICS)
        self.assertEqual(len(made), 10)
        self.assertEqual(len(tg.pinned), 1)
        self.assertIn("Қоидалар", tg.sent[0]["text"])
        self.assertEqual(self.tgs.create_topics(tg, -100555, self.tgs.TOPICS), [])
        self.assertEqual(len(tg.topics), 10); self.assertEqual(len(tg.pinned), 1)

    def test_verify_is_real_about_missing_pieces(self):
        tg = FakeTG()
        self.tgs.create_topics(tg, -100555, self.tgs.TOPICS)
        env = {"TELEGRAM_BOT_TOKEN": "x", "TELEGRAM_GROUP_ID": "-100555", "TELEGRAM_CHANNEL_ID": "-100777"}
        res = self.tgs.verify(tg, env)
        self.assertTrue(all(ok for _, ok, _ in res), [r for r in res if not r[1]])
        res = self.tgs.verify(FakeTG(admin=False), env)
        self.assertFalse([ok for n, ok, _ in res if "админ" in n][0])               # админ эмас → ўтмайди
        res = self.tgs.verify(tg, {"TELEGRAM_BOT_TOKEN": "x", "TELEGRAM_GROUP_ID": "-100555"})
        self.assertFalse([ok for n, ok, _ in res if n == "канал"][0])                # канал йўқ → «тайёр» дейилмайди
        tg2 = FakeTG(); tg2.topics = {}
        res = self.tgs.verify(tg2, env)
        self.assertTrue(any(n.startswith("топик") and not ok for n, ok, _ in res))   # state йўқ → топиклар яратилмаган

    def test_login_flow_phone_code_password_and_secrets_stay_local(self):
        calls = []

        class C:
            def __init__(s, *a): calls.append(("init", a))
            def connect(s): pass
            def is_user_authorized(s): return False
            def send_code_request(s, phone): calls.append(("send", phone)); return type("R", (), {"phone_code_hash": "h"})()
            def sign_in(s, phone=None, code=None, phone_code_hash=None, password=None):
                if password is None and code == "11111": 
                    class SessionPasswordNeededError(Exception): pass
                    raise SessionPasswordNeededError()
                if password is not None and password != "pw": raise ValueError("bad")
                calls.append(("signed", code, password))
            def disconnect(s): pass
        f = self.tga.LoginFlow(client_factory=lambda i, h: C(i, h), session_path=self.d / "s", env_path=self.d / ".env", state_path=self.d / "p.json")
        good = {"api_id": "12345", "api_hash": "a" * 32, "phone": "+998901234567", "consent": True}
        self.assertFalse(f.start(dict(good, consent=False))["ok"])                     # розиликсиз бошланмайди
        self.assertFalse(f.start(dict(good, api_hash="short"))["ok"])
        self.assertFalse(f.start(dict(good, phone="12345"))["ok"])
        self.assertFalse(f.start(dict(good, phone="+99890123"))["ok"])                 # узунлик нотўғри (+998 дан кейин 9 рақам)
        for raw, want in (("+998 90 123 45 67", "+998901234567"), ("998901234567", "+998901234567"),   # Ўзбекистон
                          ("+992-90-123-45-67", "+992901234567"), ("(+992) 901234567", "+992901234567"), ("00992901234567", "+992901234567"),  # Тожикистон
                          ("+7 701 123 45 67", "+77011234567"), ("87011234567", "+77011234567"), ("7011234567", "+77011234567"),               # Қозоғистон
                          ("\u200e+998901234567", "+998901234567")):                  # нусхадан келган кўринмас белги
            self.assertEqual(self.tga._clean_phone(raw), want, raw)
        self.assertEqual(f.start(good)["next"], "s2")
        self.assertEqual(f.code({"code": "11111"})["next"], "s3")                       # 2-босқичли парол талаби
        self.assertFalse(f.password({"password": "xx"})["ok"])
        r = f.password({"password": "pw"})
        self.assertTrue(r["done"])
        env = self.common.read_env(self.d / ".env")
        self.assertEqual((env["TELEGRAM_API_ID"], env["TELEGRAM_API_HASH"]), ("12345", "a" * 32))
        blob = (self.d / ".env").read_text(encoding="utf-8") + (self.d / "p.json").read_text(encoding="utf-8")
        for secret in ("+998901234567", "pw", "11111"):
            self.assertNotIn(secret, blob)                                               # телефон/код/парол файлларга ёзилмайди
        self.assertTrue(json.loads((self.d / "p.json").read_text(encoding="utf-8"))["consent"])

    def test_secure_window_is_local_token_protected(self):
        import urllib.request, urllib.error, threading
        flow = self.tga.LoginFlow(client_factory=lambda *a: None, session_path=self.d / "s", env_path=self.d / ".env", state_path=self.d / "p.json")
        out = {}
        buf = io.StringIO()
        old = sys.stdout; sys.stdout = buf
        th = threading.Thread(target=lambda: out.setdefault("r", self.tga.serve(flow, wait_s=6, open_browser=False)), daemon=True)
        th.start()
        for _ in range(50):
            if "http://127.0.0.1" in buf.getvalue(): break
            time.sleep(0.1)
        sys.stdout = old
        url = re.search(r"http://127\.0\.0\.1:\d+/[\w-]+", buf.getvalue()).group(0)
        base = url.rsplit("/", 1)[0]
        self.assertIn("Telegram", urllib.request.urlopen(url, timeout=5).read().decode("utf-8"))
        with self.assertRaises(urllib.error.HTTPError) as e:
            urllib.request.urlopen(base + "/wrongtoken", timeout=5)
        self.assertEqual(e.exception.code, 404)                                         # токенсиз кириб бўлмайди
        req = urllib.request.Request(url, headers={"Host": "evil.example"})
        with self.assertRaises(urllib.error.HTTPError):
            urllib.request.urlopen(req, timeout=5)                                       # DNS-rebinding рад этилади
        r = urllib.request.urlopen(urllib.request.Request(url + "/api/start", data=b"{}", headers={"Content-Type": "application/json"}), timeout=5)
        self.assertFalse(json.loads(r.read())["ok"])                                    # розиликсиз/бўш: рад
        th.join(8)

    def test_channel_post_needs_two_explicit_approvals(self):
        from aico import telegram_bot
        b = telegram_bot.MoonBot.__new__(telegram_bot.MoonBot)
        tg = FakeTG(); sent = []
        b.tg, b.group, b.owner = tg, -100555, 42
        b.state = {"videos": {"T-1": {"version": 1, "plan": {"caption": "Изоҳ", "hashtags": ["#a"]}, "path": "x.mp4"}}}
        b.send = lambda text, thread=None, buttons=None: sent.append((text, buttons))
        b.reload_keys = lambda *k: None; b.save_keys = lambda *k: None; b.log = lambda *a, **k: None
        telegram_bot.STATE_DIR = str(self.d); 
        cb = {"message": {"message_id": 77, "message_thread_id": 5}}
        b.video_callback(cb, "vch:T-1:1")
        self.assertEqual(tg.copied, [])                                                  # 1-босқичда ЖОЙЛАНМАЙДИ
        self.assertIn("vcy:T-1:1:77", json.dumps(sent[-1][1]))
        b.video_callback(cb, "vcn:T-1:1")
        self.assertEqual(tg.copied, [])
        b.video_callback(cb, "vcy:T-1:1:77")
        self.assertEqual(len(tg.copied), 1); self.assertEqual(tg.copied[0]["chat_id"], -100777)
        b.state["videos"]["T-1"]["version"] = 2
        b.video_callback(cb, "vcy:T-1:1:77")                                             # эски версия тугмаси ўтмайди
        self.assertEqual(len(tg.copied), 1)


def common_read(p):
    import common
    return common.read_env(p)


class SecretScan(unittest.TestCase):
    PATTERNS = {"Telegram токен": r"\b\d{8,10}:[A-Za-z0-9_-]{35}\b", "GitHub токен": r"\b(ghp|gho|ghs|github_pat)_[A-Za-z0-9_]{20,}",
                "Anthropic калит": r"\bsk-ant-[A-Za-z0-9_-]{20,}", "AWS": r"\bAKIA[0-9A-Z]{16}\b", "приват калит": r"-----BEGIN [A-Z ]*PRIVATE KEY-----",
                "Cloudflare токен": r"\bcfut_[A-Za-z0-9]{20,}", "имейл": r"(?!test\d+@example\.com|d@mail\.uz)[\w.+-]+@(?!users\.noreply\.github\.com|example\.com)[\w-]+\.(com|org|net|uz|ru)\b"}
    SKIP = {"node_modules", ".git", "__pycache__", ".wrangler", "runtime", "real"}

    def candidates(self):
        """Фақат репога тушадиган файллар (.gitignore'даги .env ва ҳ.к. — эганинг ҳақиқий калитлари — текширилмайди)."""
        try:
            r = subprocess.run(["git", "ls-files", "-co", "--exclude-standard"], cwd=str(REPO), capture_output=True, text=True, encoding="utf-8", timeout=60)
            if r.returncode == 0 and r.stdout.strip():
                return [REPO / x for x in r.stdout.splitlines() if x]
        except Exception:
            pass
        return list(REPO.rglob("*"))

    def files(self):
        for p in self.candidates():
            if p.is_file() and not (set(p.relative_to(REPO).parts) & self.SKIP) and p.suffix.lower() in (".py", ".md", ".json", ".toml", ".yml", ".yaml", ".mjs", ".js", ".ts", ".tsx", ".html", ".ps1", ".bat", ".example", ".txt", ""):
                if p.name == "package-lock.json" or p.stat().st_size > 2_000_000:
                    continue
                yield p

    def test_no_secrets_or_private_files_in_repo(self):
        hits = []
        for p in self.files():
            try:
                t = p.read_text(encoding="utf-8")
            except Exception:
                continue
            if p.name == "test_setup.py":
                continue
            for name, pat in self.PATTERNS.items():
                if re.search(pat, t):
                    hits.append("%s: %s" % (p.relative_to(REPO), name))
        self.assertEqual(hits, [])
        for private in (".env", "cloudflare_keys.env", "config/company.json", "setup/.state.json"):
            self.assertIn(private.split("/")[-1], (REPO / ".gitignore").read_text(encoding="utf-8"))

    def test_env_examples_have_empty_values(self):
        for f in (".env.example", "cloudflare_keys.env.example"):
            for ln in (REPO / f).read_text(encoding="utf-8").splitlines():
                if ln and not ln.startswith("#") and "=" in ln:
                    self.assertEqual(ln.split("=", 1)[1].strip(), "", f + ": " + ln.split("=")[0])


if __name__ == "__main__":
    unittest.main(verbosity=2)
