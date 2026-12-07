#!/usr/bin/env python3
"""Генератор конфигов Nginx, Authelia и HTML-портала из portal.toml (Python 3.11+)."""

from __future__ import annotations

import argparse
import html
import os
from pathlib import Path
import re
import secrets
import shlex
import stat
import sys
import tomllib
from urllib.parse import urlsplit

DOMAIN_RE = re.compile(r"^[a-z0-9]([a-z0-9-]*[a-z0-9])?(\.[a-z0-9]([a-z0-9-]*[a-z0-9])?)+$")
SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9_-]*$")
SIZE_RE = re.compile(r"^\d+[kKmMgG]?$")
SECRET_KEYS = ("jwt_secret", "session_secret", "storage_key")


def fail(msg: str) -> None:
    sys.exit(f"ОШИБКА: {msg}")


def yaml_sq(val: str) -> str:
    return val.replace("'", "''")


def get_str(mapping: dict, key: str, default: str = "") -> str:
    val = mapping.get(key, default)
    if not isinstance(val, str):
        fail(f"Поле '{key}' должно быть строкой.")
    return val.strip()


def require_slug(mapping: dict, key: str, default: str | None = None, label: str = "") -> str:
    val = get_str(mapping, key, default or "") if default is not None else get_str(mapping, key)
    name = label or key
    if not val or not SLUG_RE.match(val):
        fail(f"Поле '{name}' = '{val}' некорректно (допустимы только a-z, 0-9, '-' и '_').")
    return val


def check_tls_files(cert_path: str, key_path: str, domain: str, is_certbot: bool) -> list[str]:
    """Проверяет наличие TLS-сертификата и ключа с учётом прав 0700 на /etc/letsencrypt/live."""
    notes: list[str] = []
    renewal_checked = False

    for label, p in (("ssl_certificate", cert_path), ("ssl_certificate_key", key_path)):
        try:
            mode = Path(p).stat().st_mode
        except (FileNotFoundError, NotADirectoryError):
            hint = (
                f"Выпустите сертификат Certbot для '{domain}' или укажите свои пути в portal.toml."
                if is_certbot
                else "Проверьте пути ssl_certificate / ssl_certificate_key в portal.toml."
            )
            fail(f"Файл {label} не найден: {p}\n  {hint}")
        except PermissionError:
            if is_certbot and not renewal_checked:
                renewal = Path(f"/etc/letsencrypt/renewal/{domain}.conf")
                if not renewal.is_file():
                    fail(f"Сертификат Let's Encrypt для '{domain}' не найден (нет {renewal}).")
                notes.append(f"Сертификат Let's Encrypt подтверждён через {renewal}.")
                renewal_checked = True
            elif not is_certbot:
                notes.append(f"Нет прав без sudo для проверки '{p}' (проверит 'sudo nginx -t').")
        else:
            if not stat.S_ISREG(mode):
                fail(f"Путь {label} не является обычным файлом: {p}")

    return notes


def patch_toml(raw: str, kv_updates: dict[str, str], stand_updates: dict[int, str]) -> str:
    """Вписывает сгенерированные суффиксы и секреты в portal.toml, сохраняя комментарии."""
    parts = re.split(r"(?m)^(?=[ \t]*\[\[\s*stands\s*\]\]\s*(?:#.*)?$)", raw)
    head, blocks = parts[0], parts[1:]

    for idx, suffix in stand_updates.items():
        block, n = re.subn(
            r'(?m)^([ \t]*suffix[ \t]*=[ \t]*)(?:""|\'\')([ \t]*(?:#.*)?)$',
            rf'\g<1>"{suffix}"\2',
            blocks[idx],
            count=1,
        )
        if n == 0:
            block, n = re.subn(
                r"(?m)^([ \t]*)(short_name[ \t]*)=.*$",
                lambda m: f'{m.group(0)}\n{m.group(1)}{"suffix".ljust(len(m.group(2)))}= "{suffix}"',
                blocks[idx],
                count=1,
            )
        if n == 0:
            fail(f"Не удалось записать suffix в блок [[stands]] #{idx + 1}.")
        blocks[idx] = block

    text = head + "".join(blocks)
    for key, val in kv_updates.items():
        text, n = re.subn(
            rf'(?m)^([ \t]*{re.escape(key)}[ \t]*=[ \t]*)(?:""|\'\')([ \t]*(?:#.*)?)$',
            rf'\g<1>"{val}"\2',
            text,
            count=1,
        )
        if n == 0:
            fail(f"В portal.toml не найдено пустое поле '{key} = \"\"' для автозаполнения.")
    return text


def render(tpl_path: Path, **params: str) -> str:
    text = tpl_path.read_text("utf-8")
    for k, v in params.items():
        text = text.replace(f"{{{{{k}}}}}", v)
    return text


def save_file(path: Path, content: str, secret: bool = False) -> None:
    path.write_text(content, encoding="utf-8", newline="\n")
    if secret and os.name == "posix":
        path.chmod(0o600)


def main() -> None:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")

    base_dir = Path(__file__).resolve().parent
    parser = argparse.ArgumentParser(description="Генератор конфигов портала демостендов.")
    parser.add_argument("--config", type=Path, default=base_dir / "portal.toml")
    parser.add_argument("--out-dir", type=Path, default=base_dir / "build")
    parser.add_argument("--skip-cert-check", action="store_true")
    args = parser.parse_args()

    config_path: Path = args.config.resolve()
    out_dir: Path = args.out_dir.resolve()
    tpl_dir = base_dir / "templates"

    if not config_path.is_file():
        fail(f"Файл {config_path} не найден. Создайте его: cp portal.toml.template portal.toml")

    raw_toml = config_path.read_text("utf-8")
    try:
        data = tomllib.loads(raw_toml)
    except tomllib.TOMLDecodeError as exc:
        fail(f"Ошибка синтаксиса в {config_path.name}: {exc}")

    domain = get_str(data, "domain").lower()
    if not DOMAIN_RE.match(domain):
        fail(f"Некорректный domain: '{domain}'.")

    warnings = (
        ["Указан тестовый домен 'demo.yourdomain.com' — замените на реальный."]
        if domain == "demo.yourdomain.com"
        else []
    )

    raw_cert, raw_key = get_str(data, "ssl_certificate"), get_str(data, "ssl_certificate_key")
    if bool(raw_cert) != bool(raw_key):
        fail("Укажите оба поля ssl_certificate и ssl_certificate_key, либо оставьте оба пустыми.")
    ssl_cert = raw_cert or f"/etc/letsencrypt/live/{domain}/fullchain.pem"
    ssl_key = raw_key or f"/etc/letsencrypt/live/{domain}/privkey.pem"
    if any(c in ssl_cert + ssl_key for c in ';\n\r"\''):
        fail("Пути к сертификатам содержат недопустимые символы.")

    if args.skip_cert_check:
        warnings.append(f"Проверка сертификатов пропущена (--skip-cert-check): {ssl_cert}")
    else:
        warnings.extend(check_tls_files(ssl_cert, ssl_key, domain, is_certbot=not raw_cert))

    gate_name = require_slug(data, "gate_name", "gate")
    portal_name = require_slug(data, "portal_name", "portal")
    sales_group = require_slug(data, "sales_group", "sales")
    portal_title = get_str(data, "portal_title", "Демостенды")
    if not portal_title:
        fail("Поле 'portal_title' не может быть пустым.")
    max_upload_size = get_str(data, "max_upload_size", "500m")
    if not SIZE_RE.match(max_upload_size):
        fail(f"Некорректный max_upload_size: '{max_upload_size}' (примеры: 500m, 2g).")

    kv_updates: dict[str, str] = {}
    generated_log: list[str] = []

    def resolve_suffix(key: str, nbytes: int) -> str:
        if get_str(data, key):
            return require_slug(data, key)
        val = secrets.token_hex(nbytes)
        kv_updates[key] = val
        generated_log.append(f'{key} = "{val}"')
        return val

    gate_path = f"{gate_name}-{resolve_suffix('gate_suffix', 4)}"
    portal_path = f"{portal_name}-{resolve_suffix('portal_suffix', 3)}"

    sec_table = data.get("secrets", {})
    if not isinstance(sec_table, dict):
        fail("Секция [secrets] должна быть таблицей.")
    sec_vals: dict[str, str] = {}
    for k in SECRET_KEYS:
        val = get_str(sec_table, k)
        if val:
            if len(val) < 20 or "\n" in val or "\r" in val:
                fail(f"Некорректный секрет secrets.{k} (нужно >= 20 символов без переносов строк).")
        else:
            val = secrets.token_hex(32)
            kv_updates[k] = val
            generated_log.append(f"secrets.{k}")
        sec_vals[k] = val

    raw_stands = data.get("stands", [])
    if not isinstance(raw_stands, list) or not raw_stands:
        fail("Добавьте хотя бы один блок [[stands]] в portal.toml.")

    stand_updates: dict[int, str] = {}
    stands: list[dict[str, str]] = []
    seen_names: set[str] = set()
    seen_paths: set[str] = {"internal", gate_path, portal_path}
    if gate_path == portal_path:
        fail("Пути gate и portal совпадают.")

    for idx, item in enumerate(raw_stands):
        if not isinstance(item, dict):
            fail(f"Блок [[stands]] #{idx + 1} должен быть таблицей.")
        name = require_slug(item, "short_name", label=f"stands[{idx + 1}].short_name")
        if name in seen_names:
            fail(f"Дублирующийся short_name '{name}'.")
        if name == sales_group:
            fail(f"short_name '{name}' не должен совпадать с sales_group ('{sales_group}').")
        seen_names.add(name)

        if get_str(item, "suffix"):
            suf = require_slug(item, "suffix", label=f"stands[{name}].suffix")
        else:
            suf = secrets.token_hex(3)
            stand_updates[idx] = suf
            generated_log.append(f'stands[{name}].suffix = "{suf}"')

        full_path = f"{name}-{suf}"
        if full_path in seen_paths:
            fail(f"Конфликт совпадающих URL-путей: '/{full_path}/'.")
        seen_paths.add(full_path)

        url = get_str(item, "url")
        parsed = urlsplit(url)
        if parsed.scheme not in ("http", "https") or not parsed.netloc or parsed.query or parsed.fragment:
            fail(f"Некорректный url '{url}' у стенда '{name}'.")
        stands.append({
            "short_name": name,
            "suffix": suf,
            "full_path": full_path,
            "url": url.rstrip("/") + "/",
            "title": get_str(item, "title") or name,
        })

    if kv_updates or stand_updates:
        patched = patch_toml(raw_toml, kv_updates, stand_updates)
        reparsed = tomllib.loads(patched)
        assert all(reparsed["stands"][i]["suffix"] == s["suffix"] for i, s in enumerate(stands))
        save_file(config_path, patched, secret=True)
    elif os.name == "posix":
        config_path.chmod(0o600)

    pad = max(len(s["full_path"]) for s in stands)
    nginx_conf = render(
        tpl_dir / "nginx.conf.tpl",
        DOMAIN=domain,
        SSL_CERTIFICATE=ssl_cert,
        SSL_CERTIFICATE_KEY=ssl_key,
        MAX_UPLOAD_SIZE=max_upload_size,
        GATE_PATH=gate_path,
        PORTAL_PATH=portal_path,
        STAND_LOCATIONS="\n".join(
            f"    location /{s['full_path']}/{' ' * (pad - len(s['full_path']))} {{ proxy_pass {s['url']}; }}"
            for s in stands
        ),
    )

    stand_rules = "\n".join(
        f"\n    # Стенд: {s['short_name']}\n"
        f"    - domain: '{yaml_sq(domain)}'\n"
        f"      resources:\n"
        f"        - '^/{yaml_sq(s['full_path'])}([/?].*)?$'\n"
        f"      subject:\n"
        f"        - 'group:{yaml_sq(sales_group)}'\n"
        f"        - 'group:{yaml_sq(s['short_name'])}'\n"
        f"      policy: 'one_factor'"
        for s in stands
    )
    authelia_conf = render(
        tpl_dir / "authelia_config.yml.tpl",
        DOMAIN=yaml_sq(domain),
        GATE_PATH=yaml_sq(gate_path),
        PORTAL_PATH_REGEX=yaml_sq(portal_path),
        JWT_SECRET=yaml_sq(sec_vals["jwt_secret"]),
        SESSION_SECRET=yaml_sq(sec_vals["session_secret"]),
        STORAGE_KEY=yaml_sq(sec_vals["storage_key"]),
        STAND_RULES=stand_rules,
    )

    index_html = render(
        tpl_dir / "index.html.tpl",
        PORTAL_TITLE=html.escape(portal_title),
        GATE_PATH=html.escape(gate_path, quote=True),
        STAND_LINKS="\n".join(
            f'      <li><a href="/{html.escape(s["full_path"], quote=True)}/">{html.escape(s["title"])}</a></li>'
            for s in stands
        ),
    )

    out_dir.mkdir(parents=True, exist_ok=True)
    outputs = [
        (out_dir / "demo.conf", nginx_conf, False),
        (out_dir / "configuration.yml", authelia_conf, True),
        (out_dir / "index.html", index_html, False),
    ]
    had_prev = all(p.is_file() for p, _, _ in outputs)
    changed = {p.name: (not p.is_file() or p.read_text("utf-8") != txt) for p, txt, _ in outputs}
    for p, txt, is_secret in outputs:
        save_file(p, txt, secret=is_secret)

    try:
        rel_out = out_dir.relative_to(Path.cwd().resolve()).as_posix()
    except ValueError:
        rel_out = out_dir.as_posix()
    q_conf, q_demo, q_html = (
        shlex.quote(f"{rel_out}/{name}") for name in ("configuration.yml", "demo.conf", "index.html")
    )

    print(f"Готовые конфиги записаны в {rel_out}/ (demo.conf, configuration.yml, index.html)")
    if generated_log:
        print("Сгенерировано и сохранено в portal.toml: " + ", ".join(generated_log))
    for w in warnings:
        print(f"[!] {w}")

    print(f"\nПортал для сейлов (группа '{sales_group}'): https://{domain}/{portal_path}/")
    print(f"Страница входа Authelia:                   https://{domain}/{gate_path}/\n")
    for s in stands:
        print(
            f"  * {s['title']}  [группа: {s['short_name']}]\n"
            f"      URL клиента : https://{domain}/{s['full_path']}/\n"
            f"      Upstream    : {s['url']}  (--root-path /{s['full_path']})"
        )

    print("\n--- Команды для применения на сервере ---")
    first_deploy = os.name == "posix" and not Path("/etc/nginx/sites-enabled/demo.conf").exists()
    cp_conf = f"sudo install -m 600 -o authelia -g authelia {q_conf} /etc/authelia/configuration.yml"
    cp_users = "sudo install -m 600 -o authelia -g authelia users_db.yml /etc/authelia/users_database.yml"
    cp_html = f"sudo install -D -m 644 {q_html} /var/www/demo_portal/index.html"
    cp_demo = f"sudo install -m 644 {q_demo} /etc/nginx/sites-available/demo.conf"

    if first_deploy:
        cmds = [
            "sudo install -d -m 750 -o authelia -g authelia /etc/authelia /var/lib/authelia /var/log/authelia",
            cp_conf,
            cp_users,
            cp_html,
            cp_demo,
            "sudo rm -f /etc/nginx/sites-enabled/default",
            "sudo ln -sf /etc/nginx/sites-available/demo.conf /etc/nginx/sites-enabled/demo.conf",
            "sudo -u authelia authelia config validate --config /etc/authelia/configuration.yml",
            "sudo systemctl enable --now authelia",
            "sudo nginx -t && sudo systemctl reload nginx",
        ]
    elif had_prev and not changed["configuration.yml"] and any(changed.values()):
        cmds = ["# Конфиг Authelia не изменился — рестарт authelia не нужен (сессии сохранятся):"]
        if changed["index.html"]:
            cmds.append(cp_html)
        if changed["demo.conf"]:
            cmds.extend([cp_demo, "sudo nginx -t && sudo systemctl reload nginx"])
    else:
        cmds = []
        if had_prev and not any(changed.values()):
            cmds.append("# Файлы в build/ не изменились с прошлого запуска (команды на случай, если ещё не скопированы):")
        cmds.extend([
            cp_conf,
            cp_html,
            cp_demo,
            "sudo -u authelia authelia config validate --config /etc/authelia/configuration.yml",
            "sudo nginx -t && sudo systemctl restart authelia && sudo systemctl reload nginx",
        ])
    print("\n".join(cmds))

    if not first_deploy and (base_dir / "users_db.yml").is_file():
        print(f"\n# Если менялся users_db.yml (подхватывается на лету без рестарта):\n{cp_users}")


if __name__ == "__main__":
    main()
