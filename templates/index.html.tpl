<!doctype html>
<html lang="ru">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <meta name="referrer" content="no-referrer">
  <meta name="robots" content="noindex, nofollow">
  <title>{{PORTAL_TITLE}}</title>
  <style>
    * { box-sizing: border-box; }
    body {
      margin: 0;
      padding: 32px 24px;
      font-family: system-ui, -apple-system, "Segoe UI", Roboto, sans-serif;
      background: #f4f6f9;
      color: #1e293b;
    }
    .container { max-width: 1120px; margin: 0 auto; }
    header {
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 16px;
      margin-bottom: 24px;
      padding-bottom: 16px;
      border-bottom: 1px solid #e2e8f0;
    }
    h1 { margin: 0; font-size: 22px; font-weight: 600; }
    .logout {
      padding: 8px 14px;
      font-size: 14px;
      color: #475569;
      background: #fff;
      border: 1px solid #cbd5e1;
      border-radius: 8px;
      text-decoration: none;
      transition: background .15s, color .15s, border-color .15s;
    }
    .logout:hover { background: #fee2e2; border-color: #fca5a5; color: #b91c1c; }
    ul {
      list-style: none;
      margin: 0;
      padding: 0;
      display: flex;
      flex-wrap: wrap;
      gap: 16px;
    }
    li { flex: 1 1 240px; max-width: 340px; display: flex; }
    li a {
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 12px;
      width: 100%;
      padding: 20px 22px;
      background: #fff;
      color: #0f172a;
      font-size: 16px;
      font-weight: 500;
      line-height: 1.4;
      text-decoration: none;
      border: 1px solid #e2e8f0;
      border-radius: 10px;
      box-shadow: 0 1px 2px rgba(15, 23, 42, .04);
      transition: transform .15s, box-shadow .15s, border-color .15s;
    }
    li a::after { content: "→"; color: #94a3b8; font-size: 18px; transition: transform .15s, color .15s; }
    li a:hover {
      border-color: #3b82f6;
      box-shadow: 0 6px 16px rgba(37, 99, 235, .10);
      transform: translateY(-1px);
    }
    li a:hover::after { color: #2563eb; transform: translateX(3px); }
    @media (max-width: 560px) { li { max-width: none; } }
  </style>
</head>
<body>
  <div class="container">
    <header>
      <h1>{{PORTAL_TITLE}}</h1>
      <a class="logout" href="/{{GATE_PATH}}/logout">Выйти</a>
    </header>
    <ul>
{{STAND_LINKS}}
    </ul>
  </div>
</body>
</html>
