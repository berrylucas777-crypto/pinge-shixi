from pathlib import Path
import subprocess
import secrets

import paramiko
from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parent.parent
REMOTE = "/opt/pingshixi"
HOST = "122.51.95.61"
UPLOAD = [
    "index.html",
    "about.html",
    "robots.txt",
    "sitemap.xml",
    "llms.txt",
    "styles.css",
    "app.js",
    "jobs.js",
    "assets/exchange.css",
    "assets/exchange.js",
    "assets/partners.js",
    "assets/product.css",
    "assets/product.js",
    "assets/demo-data.js",
    "assets/product-hero.webp",
    "server/intent.py",
    "server/project_tags.py",
    "assets/resume.js",
    "server/resumes.py",
    "server/resume_worker.py",
    "server/community.py",
    "server/employers.py",
    "server/community_contact.py",
    "server/relationships.py",
    "server/community_archive.json",
    "assets/project-tags.js",
    "assets/match-preview.js",
    "server/exchanges.py",
    "server/partners.py",
    "server/plaza.py",
    "jobs.css",
    "assets/lucide.min.js",
    "assets/lucide-LICENSE.txt",
    "server/jobs.py",
    "server/job_experiences.py",
    "server/sync_jobs.py",
    "server/job_sources.py",
    "server/job_catalog.py",
    "server/bytedance-index.json.gz",
    "requirements-jobs.txt",
    "review.html",
    "review.js",
    "imports.html",
    "imports.js",
    "requirements.txt",
    "assets/pingo-mascot.webp",
    "server/__init__.py",
    "server/db.py",
    "server/mailer.py",
    "server/matching.py",
    "server/jev.py",
    "server/seed.py",
    "server/main.py",
]

ENV_KEYS = (
    "DISABLE_DOCS",
    "ALLOW_SIMULATED_PAYMENT",
    "PINPIN_SALES_ENABLED",
    "MANUAL_PAYMENT_ENABLED",
    "MANUAL_PAYMENT_QR_URL",
    "MANUAL_PAYMENT_CONTACT",
    "PAYMENT_ADMIN_EMAILS",
    "DATA_ADMIN_EMAILS",
    "APP_RELEASE",
    "MATCH_HOUR",
    "MATCH_POOL_MIN",
    "JEV_API_KEY",
    "JEV_MODEL",
)


def run(client, command, timeout=180):
    stdin, stdout, stderr = client.exec_command(command, timeout=timeout)
    out = stdout.read().decode("utf-8", "replace")
    err = stderr.read().decode("utf-8", "replace")
    code = stdout.channel.recv_exit_status()
    print(out)
    if err.strip():
        print(err[:2000])
    if code != 0:
        raise SystemExit(f"remote failed ({code}): {command[:160]}")
    return out


def release_id() -> str:
    return subprocess.check_output(["git", "rev-parse", "--short=12", "HEAD"], cwd=ROOT, text=True).strip()


def main():
    password = (dotenv_values(ROOT / ".env").get("Sever_Key") or "").strip()
    if not password:
        raise SystemExit("missing Sever_Key")
    prod = dotenv_values(ROOT / ".env.production")
    patch = {
        "DISABLE_DOCS": "true",
        "ALLOW_SIMULATED_PAYMENT": "false",
        "PINPIN_SALES_ENABLED": "false",
        "MANUAL_PAYMENT_ENABLED": "false",
        "MANUAL_PAYMENT_QR_URL": "",
        "MANUAL_PAYMENT_CONTACT": "",
        "PAYMENT_ADMIN_EMAILS": (prod.get("PAYMENT_ADMIN_EMAILS") or "").strip(),
        "DATA_ADMIN_EMAILS": (prod.get("DATA_ADMIN_EMAILS") or "").strip(),
        "APP_RELEASE": release_id(),
        "MATCH_HOUR": (prod.get("MATCH_HOUR") or "21").strip() or "21",
        "MATCH_POOL_MIN": (prod.get("MATCH_POOL_MIN") or "2").strip() or "2",
        "JEV_API_KEY": (prod.get("JEV_API_KEY") or "").strip(),
        "JEV_MODEL": (prod.get("JEV_MODEL") or "jev-latest").strip() or "jev-latest",
    }
    optional_keys = ("ARK_API_KEY", "ARK_RESUME_MODEL", "PLAZA_AUTHOR_EMAIL")
    for key in optional_keys:
        if (prod.get(key) or "").strip():
            patch[key] = prod[key].strip()
    if not patch["JEV_API_KEY"]:
        raise SystemExit("missing JEV_API_KEY")

    client = paramiko.SSHClient()
    client.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    client.connect(HOST, username="root", password=password, timeout=20, allow_agent=False, look_for_keys=False)
    sftp = client.open_sftp()

    run(client, f"mkdir -p {REMOTE}/server {REMOTE}/assets {REMOTE}/data")
    run(
        client,
        f"if [ -f {REMOTE}/data/pingo.db ]; then cp {REMOTE}/data/pingo.db {REMOTE}/data/pingo.db.predeploy-$(date +%Y%m%d%H%M%S); fi",
    )

    for rel in UPLOAD:
        local = ROOT / rel
        if not local.exists():
            raise SystemExit(f"missing local file: {rel}")
        remote = f"{REMOTE}/{rel.replace(chr(92), '/')}"
        print("upload", rel)
        sftp.put(str(local), remote)

    patch_path = "/tmp/pingo-env-" + secrets.token_hex(16)
    with sftp.file(patch_path, "wx") as handle:
        sftp.chmod(patch_path, 0o600)
        handle.write("\n".join(f"{key}={patch[key]}" for key in (*ENV_KEYS, *optional_keys) if key in patch) + "\n")
    sftp.close()

    run(
        client,
        "python3 - <<'PY'\n"
        "from pathlib import Path\n"
        "p = Path('/opt/pingshixi/.env')\n"
        f"patch_path = Path({patch_path!r})\n"
        "patch = {}\n"
        "for line in patch_path.read_text(encoding='utf-8').splitlines():\n"
        "    if '=' in line:\n"
        "        key, value = line.split('=', 1)\n"
        "        patch[key] = value\n"
        "text = p.read_text(encoding='utf-8') if p.exists() else ''\n"
        "lines = [line for line in text.splitlines()]\n"
        "keys = {}\n"
        "for idx, line in enumerate(lines):\n"
        "    if line.strip() and not line.lstrip().startswith('#') and '=' in line:\n"
        "        keys[line.split('=',1)[0]] = idx\n"
        "for key, value in patch.items():\n"
        "    rendered = f'{key}={value}'\n"
        "    if key in keys:\n"
        "        lines[keys[key]] = rendered\n"
        "    else:\n"
        "        lines.append(rendered)\n"
        "smtp_ok = any(line.startswith('SMTP_HOST=') and line.split('=',1)[1].strip() for line in lines)\n"
        "smtp_ok = smtp_ok and any(line.startswith('SMTP_USER=') and line.split('=',1)[1].strip() for line in lines)\n"
        "smtp_ok = smtp_ok and any(line.startswith('SMTP_PASSWORD=') and line.split('=',1)[1].strip() for line in lines)\n"
        "if not smtp_ok:\n"
        "    raise SystemExit('production SMTP incomplete')\n"
        "p.write_text('\\n'.join(lines).rstrip() + '\\n', encoding='utf-8')\n"
        "patch_path.unlink(missing_ok=True)\n"
        "print('env_upserted', ','.join(sorted(patch)))\n"
        "print('smtp_kept', True)\n"
        "PY",
    )
    run(client, f"{REMOTE}/.venv/bin/pip install -r {REMOTE}/requirements.txt")
    run(client, "rm -f '/opt/pingshixi/匹配池/群聊职业经历与供需数据库_OCR初版.json'")
    run(client, "systemctl restart pingshixi")
    run(client, "sleep 2; systemctl is-active pingshixi; curl -sS -m 8 http://127.0.0.1:8000/api/health; echo")
    run(
        client,
        f"{REMOTE}/.venv/bin/python - <<'PY'\n"
        "import sqlite3\n"
        "conn = sqlite3.connect('/opt/pingshixi/data/pingo.db')\n"
        "seed = conn.execute(\"SELECT COUNT(*) FROM users WHERE (IFNULL(is_seed,0)=1 OR email LIKE '%@pingo.local') AND email NOT LIKE 'import-%@pingo.local'\").fetchone()[0]\n"
        "live = conn.execute(\"SELECT COUNT(*) FROM users WHERE IFNULL(is_seed,0)=0 AND IFNULL(experience,'')!='' AND IFNULL(looking_for,'')!=''\").fetchone()[0]\n"
        "print('seed_left', seed, 'live_pool', live)\n"
        "if seed:\n"
        "    raise SystemExit('seed purge failed')\n"
        "PY",
    )
    run(client, "curl -sS -m 8 -o /dev/null -w '%{http_code} %{url_effective}\\n' https://shixi.seu-link.fit/api/health")
    run(client, "curl -sS -m 8 -o /dev/null -w '%{http_code} %{url_effective}\\n' https://shixi.seu-link.fit/")
    run(client, "curl -sS -m 8 -o /dev/null -w 'docs %{http_code}\\n' https://shixi.seu-link.fit/docs")
    run(client, "curl -sS -m 8 -o /dev/null -w 'review %{http_code}\\n' https://shixi.seu-link.fit/review")
    run(
        client,
        "python3 - <<'PY'\n"
        "import json, urllib.error, urllib.request\n"
        "home = urllib.request.urlopen('https://shixi.seu-link.fit/', timeout=8).read().decode('utf-8','replace')\n"
        "health = urllib.request.urlopen('https://shixi.seu-link.fit/api/health', timeout=8).read().decode('utf-8','replace')\n"
        "print('auth_dialog', 'id=\"loginDialog\"' in home)\n"
        "print('guest_browsing', 'id=\"jobsView\"' in home and 'id=\"communityGuest\"' in home)\n"
        "if 'id=\"loginDialog\"' not in home or 'id=\"loginView\"' in home or 'id=\"resendCode\"' not in home:\n"
        "    raise SystemExit('guest/auth UI check failed')\n"
        "if not json.loads(health).get('email_configured'):\n"
        "    raise SystemExit('SMTP configuration missing')\n"
        "def status(url):\n"
        "    try:\n"
        "        return urllib.request.urlopen(url, timeout=8).status\n"
        "    except urllib.error.HTTPError as exc:\n"
        "        return exc.code\n"
        "base = 'https://shixi.seu-link.fit'\n"
        "assert 'id=\"findPeopleForm\"' in home and 'id=\"talksView\"' in home, 'exchange UI missing'\n"
        "assert 'id=\"browseFilters\"' in home and 'id=\"guidesSection\"' in home, 'browse-first UI missing'\n"
        "assert 'id=\"joinCommunity\"' in home and 'id=\"chatDialog\"' in home, 'match or chat entry missing'\n"
        "assert status(base + '/assets/partners.js') == 200, 'partner UI asset missing'\n"
        "assert status(base + '/api/talk/activity') == 401, 'private activity endpoint missing or unprotected'\n"
        "assert status(base + '/api/talk/reading') == 200, 'public reading feed unavailable'\n"
        "assert status(base + '/api/talk/topics') == 200, 'public topics unavailable'\n"
        "assert status(base + '/api/talk/mine') == 401, 'exchange inbox not protected'\n"
        "assert status(base + '/api/jobs') == 200, 'guest jobs unavailable'\n"
        "assert status(base + '/api/me') == 401, 'private account endpoint not protected'\n"
        "assert status(base + '/docs') != 200, 'production docs exposed'\n"
        "assert status(base + '/review') == 200, 'historical review unavailable'\n"
        "PY",
    )
    client.close()
    print("UPDATE_OK")


if __name__ == "__main__":
    main()
