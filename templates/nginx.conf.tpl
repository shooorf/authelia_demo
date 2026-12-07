log_format audit '$remote_addr - $auth_user [$time_local] "$request" $status $body_bytes_sent';

limit_req_zone $binary_remote_addr zone=authelia_login:10m rate=5r/s;

map $http_upgrade $connection_upgrade {
    default upgrade;
    ''      close;
}

# Отсекаем сканеры по IP и неизвестным Host (блок с server_name на 80 порту нужен для автопродления Certbot)
server {
    listen 80 default_server;
    return 444;
}

server {
    listen 80;
    server_name {{DOMAIN}};

    location / {
        return 444;
    }
}

server {
    listen 443 ssl default_server;
    ssl_reject_handshake on;
}

server {
    # Для Nginx >= 1.25.1 вместо параметра http2 в listen используйте отдельную директиву: http2 on;
    listen 443 ssl http2;
    server_name {{DOMAIN}};

    ssl_certificate     {{SSL_CERTIFICATE}};
    ssl_certificate_key {{SSL_CERTIFICATE_KEY}};
    ssl_protocols       TLSv1.2 TLSv1.3;

    proxy_hide_header Referrer-Policy;
    proxy_hide_header X-Robots-Tag;
    add_header Strict-Transport-Security "max-age=31536000" always;
    add_header Referrer-Policy           "no-referrer" always;
    add_header X-Robots-Tag              "noindex, nofollow" always;

    access_log /var/log/nginx/demo_audit.log audit;

    # Полный запрет кэширования и буферизации на уровне Nginx
    proxy_cache          off;
    proxy_store          off;
    proxy_buffering      off;
    open_file_cache      off;

    # Лимиты под загрузку видео и долгие видеопотоки / WebSockets
    client_max_body_size {{MAX_UPLOAD_SIZE}};
    proxy_read_timeout   3600s;
    proxy_send_timeout   3600s;

    # Общие заголовки для всех стендов (корректный Host/HTTPS, username + поддержка WebSockets)
    proxy_http_version   1.1;
    proxy_set_header     Host              $host;
    proxy_set_header     X-Forwarded-Proto $scheme;
    proxy_set_header     X-Forwarded-For   $remote_addr;
    proxy_set_header     Remote-User       $auth_user;
    proxy_set_header     Upgrade           $http_upgrade;
    proxy_set_header     Connection        $connection_upgrade;

    auth_request     /internal/authelia/authz;
    auth_request_set $auth_user       $upstream_http_remote_user;
    auth_request_set $redirection_url $upstream_http_location;
    error_page       401 =302 $redirection_url;

    location / {
        auth_request off;
        return 403;
    }

    location = /internal/authelia/authz {
        internal;
        auth_request            off;
        proxy_pass              http://127.0.0.1:9091/api/authz/check;
        proxy_pass_request_body off;
        proxy_set_header        Content-Length "";
        proxy_set_header        X-Original-Method $request_method;
        proxy_set_header        X-Original-URL $scheme://$host$request_uri;
        proxy_set_header        X-Forwarded-For $remote_addr;
    }

    location ^~ /{{GATE_PATH}}/api/authz/ {
        auth_request off;
        return 403;
    }

    location = /{{GATE_PATH}}/api/firstfactor {
        auth_request         off;
        client_max_body_size 1m;
        limit_req            zone=authelia_login burst=20 nodelay;
        limit_req_status     429;
        proxy_pass           http://127.0.0.1:9091;
        proxy_set_header     Host              $host;
        proxy_set_header     X-Forwarded-Proto $scheme;
        proxy_set_header     X-Forwarded-For   $remote_addr;
    }

    location = /{{GATE_PATH}} {
        auth_request off;
        return 302 /{{GATE_PATH}}/;
    }

    location /{{GATE_PATH}}/ {
        auth_request         off;
        client_max_body_size 1m;
        proxy_pass           http://127.0.0.1:9091;
        proxy_set_header     Host              $host;
        proxy_set_header     X-Forwarded-Proto $scheme;
        proxy_set_header     X-Forwarded-For   $remote_addr;
    }

    location = /{{PORTAL_PATH}} {
        return 302 /{{PORTAL_PATH}}/;
    }

    location /{{PORTAL_PATH}}/ {
        alias /var/www/demo_portal/;
        index index.html;
        add_header Strict-Transport-Security "max-age=31536000" always;
        add_header Referrer-Policy           "no-referrer" always;
        add_header X-Robots-Tag              "noindex, nofollow" always;
        add_header Cache-Control             "no-store" always;
    }

{{STAND_LOCATIONS}}
}
