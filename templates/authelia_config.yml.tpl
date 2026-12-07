server:
  address: 'tcp://127.0.0.1:9091/{{GATE_PATH}}'
  endpoints:
    authz:
      check:
        implementation: 'AuthRequest'
        authn_strategies:
          - name: 'CookieSession'

log:
  level: 'info'
  format: 'json'
  file_path: '/var/log/authelia/authelia.json'
  keep_stdout: false

totp:
  disable: true

webauthn:
  disable: true

identity_validation:
  reset_password:
    jwt_secret: '{{JWT_SECRET}}'

authentication_backend:
  password_reset:
    disable: true
  file:
    path: '/etc/authelia/users_database.yml'
    watch: true

regulation:
  modes:
    - 'ip'
    - 'user'
  max_retries: 15
  find_time: '2m'
  ban_time: '5m'

session:
  secret: '{{SESSION_SECRET}}'
  cookies:
    - name: 'sid'
      domain: '{{DOMAIN}}'
      authelia_url: 'https://{{DOMAIN}}/{{GATE_PATH}}'
      same_site: 'lax'
      expiration: '8h'
      inactivity: '1h'

storage:
  encryption_key: '{{STORAGE_KEY}}'
  local:
    path: '/var/lib/authelia/db.sqlite3'

notifier:
  filesystem:
    filename: '/var/lib/authelia/notification.txt'

access_control:
  default_policy: 'deny'
  rules:
    # Портал со списком стендов: неявно доступен любому залогиненному пользователю, знающему ссылку
    - domain: '{{DOMAIN}}'
      resources:
        - '^/{{PORTAL_PATH_REGEX}}([/?].*)?$'
      policy: 'one_factor'
{{STAND_RULES}}
