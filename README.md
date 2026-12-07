# Защищённый шлюз для показа демостендов (Authelia + Nginx)

Единая точка входа, которая позволяет безопасно показывать внутренние демостенды внешним заказчикам и сейлам через обычный браузер — без настройки VPN для клиентов и без необходимости встраивать авторизацию в код каждого стенда.

- **Защита от ботов в интернете:** серверы со стендами остаются в закрытой внутренней сети, а снаружи любые попытки сканирования по IP или перебора адресов получают отказ (даже форма входа спрятана по непубличной ссылке).
- **Разделение прав по клиентам:** каждому заказчику выдаётся свой логин/пароль и прямая ссылка с доступом только к разрешённым ему стендам, а сейлам доступен общий список всех демо.
- **Готовность к видео и быстрым показам:** работает по стандартному HTTPS без задержек на потоковом видео, поддерживает загрузку больших файлов и запоминает вход клиента в браузере на месяц (при отмеченной галочке *Remember me*, до перезапуска сервиса `authelia`).

---

## 1. Что установить (Ubuntu 24.04 / Debian 12+)

- **Nginx** (`>= 1.20`) и базовые утилиты:
  ```bash
  sudo apt update && sudo apt install -y ca-certificates curl nginx
  ```
- **Authelia** (из официального APT-репозитория):
  ```bash
  sudo curl -fsSL https://www.authelia.com/keys/authelia-security.gpg -o /usr/share/keyrings/authelia-security.gpg
  echo "deb [arch=$(dpkg --print-architecture) signed-by=/usr/share/keyrings/authelia-security.gpg] https://apt.authelia.com stable main" | sudo tee /etc/apt/sources.list.d/authelia.list > /dev/null
  sudo apt update && sudo apt install -y authelia
  ```
- **TLS-сертификат** (на выбор):
  - **Готовый сертификат** (снаружи достаточно пробросить только порт `443`): положите цепочку и ключ по путям из `nginx.conf` (`ssl_certificate` / `ssl_certificate_key`, права на приватный ключ `0600`) или укажите в `nginx.conf` свои пути.
  - **Опционально — выпуск через Certbot** (требует предварительного проброса порта `80` и настройки DNS `A`-записи из п. 2.1–2.2; команду `certbot` выполнять после привязки домена, но до включения нашего конфига Nginx):
    ```bash
    sudo apt install -y certbot python3-certbot-nginx
    sudo certbot certonly --nginx -d demo.yourdomain.com --deploy-hook "systemctl reload nginx"
    ```
- **Сеть:** убедитесь, что порты демостендов (`8001–8003` на `10.0.0.11–13`) доступны только из приватной сети прокси-сервера и не торчат напрямую в интернет.

## 2. Настройка сети, домена, случайных путей и секретов

1. **Узнать внешний IP и пробросить порт `443`:** посмотрите выделенный публичный IP в облачной консоли и через консоль облака пробросьте на локальный IP сервера порт `443/tcp` (а также `80/tcp`, если используете Certbot для сертификата).
2. **Получить домен и привязать его к внешнему IP:** зарегистрируйте домен (или выделите поддомен у существующего) и создайте в настройках DNS `A`-запись, указывающую на этот внешний IP *(если используете Certbot — после обновления DNS выпустите сертификат командой из раздела 1)*.
3. **Заменить `demo.yourdomain.com` на свой реальный домен** в двух файлах:
   - `nginx.conf` — `server_name` и пути к сертификату (`ssl_certificate` / `ssl_certificate_key`).
   - `authelia_config.yml` — `session.cookies[0].domain`, `session.cookies[0].authelia_url` и поле `domain` во всех правилах `access_control.rules`.
   ```bash
   sed -i 's/demo\.yourdomain\.com/ВАШ_ДОМЕН/g' nginx.conf authelia_config.yml
   ```
4. **Прописать реальные внутренние IP-адреса и порты демостендов** в конце `nginx.conf` (вместо примеров `10.0.0.11:8001` и т.д., обязательно сохраняя завершающий слэш `/` в `proxy_pass http://<IP>:<PORT>/;`), а также добавить или удалить строки `location` под фактическое количество стендов.
5. **Сменить примеры путей и настроить `index.html`** (`gate-7f3a9c4e`, `portal-8a2b`, `stand-9b1e4d-1` и др. приведены только для примера — не используйте их как есть):
   - Вместо безликих `stand-*` задайте **осмысленные названия стендов, но обязательно со случайным суффиксом в конце** (сгенерировать суффикс: `openssl rand -hex 3`), например: `ocr-a8f31c`, `ppe-control-4b92e1`, `face-id-7d20a9`.
   - Синхронно пропишите новые пути в конфигурациях:
     - `gate-<суффикс>` — в `nginx.conf`, `authelia_config.yml` (`server.address`, `authelia_url`) и `index.html` (ссылка `/logout`).
     - `portal-<суффикс>` — в `nginx.conf` и `authelia_config.yml` (`access_control.rules`).
     - `<имя-стенда>-<суффикс>` — в `nginx.conf`, `authelia_config.yml` (`access_control.rules`), `index.html` и во флаге `--root-path` при запуске FastAPI на стендах.
   - Отредактируйте `index.html` под актуальный список ваших демостендов (опционально можно добавить туда корпоративный дизайн/верстку, сохранив мета-теги `<meta name="referrer" content="no-referrer">`, `<meta name="robots" content="noindex, nofollow">` и ссылку выхода).
   - **Пример итоговых ссылок:**
     - Прямая ссылка на демостенд (отправляется клиенту): `https://demo.yourdomain.com/ppe-control-4b92e1/`
     - Ссылка на общий портал (для сейлов): `https://demo.yourdomain.com/portal-c4e91a/`
6. **Сгенерировать и автоматически подставить 3 секрета** в `authelia_config.yml` (вместо плейсхолдеров `__AUTHELIA_*__`):
   ```bash
   sed -i "s/__AUTHELIA_JWT_SECRET__/$(authelia crypto rand --length 64 --charset alphanumeric | awk '{print $NF}')/" authelia_config.yml
   sed -i "s/__AUTHELIA_SESSION_SECRET__/$(authelia crypto rand --length 64 --charset alphanumeric | awk '{print $NF}')/" authelia_config.yml
   sed -i "s/__AUTHELIA_STORAGE_KEY__/$(authelia crypto rand --length 64 --charset alphanumeric | awk '{print $NF}')/" authelia_config.yml
   ```
7. **Сгенерировать `argon2id`-хэш пароля** для каждого пользователя в `users_db.yml`:
   ```bash
   authelia crypto hash generate argon2 --password 'ПАРОЛЬ_КЛИЕНТА'
   ```
   *(Благодаря `watch: true` правки в `users_database.yml` подхватываются на лету без перезапуска Authelia.)*

## 3. Куда положить файлы и какие права выставить

| Файл в репозитории | Куда положить на сервере | Владелец и права |
|---|---|---|
| `authelia_config.yml` | `/etc/authelia/configuration.yml` | `authelia:authelia`, `0600` |
| `users_db.yml` | `/etc/authelia/users_database.yml` | `authelia:authelia`, `0600` |
| `index.html` | `/var/www/demo_portal/index.html` | `root:root`, `0644` |
| `nginx.conf` | `/etc/nginx/sites-available/demo.conf` | `root:root`, `0644` |

Команды подготовки директорий и прав:
```bash
sudo mkdir -p /etc/authelia /var/lib/authelia /var/log/authelia /var/www/demo_portal

sudo cp authelia_config.yml /etc/authelia/configuration.yml
sudo cp users_db.yml        /etc/authelia/users_database.yml
sudo cp index.html          /var/www/demo_portal/index.html
sudo cp nginx.conf          /etc/nginx/sites-available/demo.conf

sudo chown -R authelia:authelia /etc/authelia /var/lib/authelia /var/log/authelia
sudo chmod 750 /etc/authelia /var/lib/authelia /var/log/authelia
sudo chmod 600 /etc/authelia/configuration.yml /etc/authelia/users_database.yml
sudo chmod 755 /var/www/demo_portal && sudo chmod 644 /var/www/demo_portal/index.html

# Убираем дефолтный сайт Nginx (чтобы не конфликтовал default_server) и включаем наш
sudo rm -f /etc/nginx/sites-enabled/default
sudo ln -sf /etc/nginx/sites-available/demo.conf /etc/nginx/sites-enabled/demo.conf
```

## 4. Проверка и запуск

```bash
sudo -u authelia authelia config validate --config /etc/authelia/configuration.yml
sudo systemctl enable --now authelia

sudo nginx -t
sudo systemctl reload nginx

# Если сертификат выпускался через Certbot — проверить автопродление:
sudo certbot renew --dry-run

# После первого входа снаружи убедиться, что проброс порта 443 сохраняет реальный внешний IP клиента
# (если вместо него в логе локальный IP шлюза 10.x.x.x — уберите '- ip' из regulation.modes в configuration.yml):
sudo tail -n 5 /var/log/nginx/demo_audit.log
```

## 5. Памятка для стендов (FastAPI / Flask)

- Имя вошедшего пользователя приходит в HTTP-заголовке `Remote-User` (в FastAPI: `request.headers.get("remote-user")`, во Flask: `request.headers.get("Remote-User")`).
- Чтобы у FastAPI корректно открывался `/docs` (`openapi.json`), работали редиректы и формировались внешние `https://`-ссылки внутри подпапки `/stand-.../`, запускайте Uvicorn с `--root-path` и `--forwarded-allow-ips '*'`:
  ```bash
  uvicorn app:app --host 0.0.0.0 --port 8001 --root-path /stand-9b1e4d-1 --forwarded-allow-ips '*'
  ```
