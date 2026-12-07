# Защищённый шлюз для показа демостендов (Authelia + Nginx)

Единая точка входа, которая позволяет безопасно показывать внутренние демостенды внешним заказчикам и сейлам через обычный браузер — без настройки VPN для клиентов и без необходимости встраивать авторизацию в код каждого стенда.

- **Защита от ботов в интернете:** серверы со стендами остаются в закрытой внутренней сети, а снаружи любые попытки сканирования по IP или перебора адресов получают отказ (даже форма входа спрятана по непубличной ссылке).
- **Разделение прав по клиентам:** каждому заказчику выдаётся свой логин/пароль и прямая ссылка с доступом только к разрешённым ему стендам, а сейлам доступен общий список всех демо.
- **Готовность к видео и быстрым показам:** работает по стандартному HTTPS без задержек на потоковом видео, поддерживает загрузку больших файлов и запоминает вход клиента в браузере на месяц.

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
  - **Опционально — выпуск через Certbot** (требует проброса порта `80` снаружи для проверки Let's Encrypt; выполнять до включения нашего конфига Nginx):
    ```bash
    sudo apt install -y certbot python3-certbot-nginx
    sudo certbot certonly --nginx -d demo.yourdomain.com
    ```
- **Сеть:** убедитесь, что порты демостендов (`8001–8003` на `10.0.0.11–13`) доступны только из приватной сети прокси-сервера и не торчат напрямую в интернет.

## 2. Настройка домена, случайных путей, секретов и паролей

1. Заменить `demo.yourdomain.com` на свой реальный домен в двух файлах:
   - `nginx.conf` — `server_name` и пути к сертификату (`ssl_certificate` / `ssl_certificate_key`), плюс проверить IP/порты стендов в блоках `location /stand-.../`.
   - `authelia_config.yml` — `session.cookies[0].domain`, `session.cookies[0].authelia_url` и поле `domain` во всех правилах `access_control.rules`.
   ```bash
   sed -i 's/demo\.yourdomain\.com/ВАШ_ДОМЕН/g' nginx.conf authelia_config.yml
   ```
2. **Сменить примеры случайных путей** (`gate-7f3a9c4e`, `portal-8a2b`, `stand-9b1e4d-1`, `stand-3c8a2f-2`, `stand-6d5f1a-3` приведены только для примера — не используйте их как есть). Сгенерировать новые суффиксы можно через `openssl rand -hex 4` и синхронно заменить их в трёх файлах:
   - `gate-...` — в `nginx.conf`, `authelia_config.yml` (`server.address`, `authelia_url`) и `index.html` (ссылка `/logout`).
   - `portal-...` — в `nginx.conf` и `authelia_config.yml` (`access_control.rules`).
   - `stand-...` — в `nginx.conf`, `authelia_config.yml` (`access_control.rules`), `index.html` и во флаге `--root-path` при запуске FastAPI на стендах.
3. Сгенерировать **3 разные случайные строки** по 64 символа и вставить их в `authelia_config.yml` (`jwt_secret`, `session.secret`, `storage.encryption_key`):
   ```bash
   authelia crypto rand --length 64 --charset alphanumeric
   # или: openssl rand -hex 32
   ```
4. Сгенерировать `argon2id`-хэш пароля для каждого пользователя в `users_db.yml`:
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
```

## 5. Памятка для стендов (FastAPI / Flask)

- Имя вошедшего пользователя приходит в HTTP-заголовке `Remote-User` (в FastAPI: `request.headers.get("remote-user")`, во Flask: `request.headers.get("Remote-User")`).
- Чтобы у FastAPI корректно открывался `/docs` (`openapi.json`) и работали относительные пути внутри подпапки `/stand-.../`, запускайте Uvicorn с `--root-path`:
  ```bash
  uvicorn app:app --host 0.0.0.0 --port 8001 --root-path /stand-9b1e4d-1
  ```
