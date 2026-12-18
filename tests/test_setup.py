# -*- coding: utf-8 -*-
"""Ўрнатиш тизими тестлари: сирлар, қайта бошлаш, Telegram (сохта сервер), булут режаси, QR, овоз, махфийлик сканери.
Ҳақиқий хизматга уланмайди, пул сарфламайди."""
import hashlib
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
        self.assertEqual({t["agent"] for t in st["topics"].values()}, {"ceo", "marketing", "creator", "sales", "it", "qa", "ready"})
        self.assertEqual(sorted(FakeTelegram.topics), ["Creator", "Direktor", "IT", "Marketing", "QA", "Sales", "Tayyor ishlar"])
        # 3) қайта ишга туширилса, янги топик яратилмайди
        rc, out = run_py(SETUP / "telegram_setup.py", d, env=e)
        self.assertEqual(rc, 0); self.assertEqual(len(FakeTelegram.topics), 7)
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
        from aico import brand
        self.assertTrue(brand.COMPANY)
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
        c = json.loads((REPO / "config" / "company.example.json").read_text(encoding="utf-8"))
        for t in ("IT", "QA", "Tayyor ishlar"):
            self.assertIn(t, c["telegram_topics"])
        import telegram_setup
        self.assertEqual((telegram_setup.AGENT_OF["it"], telegram_setup.AGENT_OF["qa"], telegram_setup.AGENT_OF["tayyor ishlar"]), ("it", "qa", "ready"))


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
