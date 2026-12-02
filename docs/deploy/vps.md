# VPS / Linux / سرور Amazon EC2

برای میزبانی کامل پنل و نود VPN از یک Linux VPS یا Amazon EC2 استفاده کنید. این Compose از Caddy برای HTTPS و تمدید خودکار TLS استفاده می‌کند.

1. یک دامنه تهیه کنید و رکورد `A` آن را به IPv4 سرور (و در صورت استفاده رکورد `AAAA` را به IPv6 واقعی سرور) وصل کنید.
2. Docker Engine و Docker Compose را نصب کنید.
3. مخزن را clone کنید و `.env.example` را به `.env` کپی کنید.
4. مقدارهای `DOMAIN`، `PUBLIC_BASE_URL` و `VPN_HOST` را با دامنه خودتان جایگزین کنید. `PUBLIC_BASE_URL` باید `https://` داشته باشد.
5. `ADMIN_PASS` و `SECRET_KEY` را به رشته‌های تصادفی منحصربه‌فرد تغییر دهید.
6. در firewall / Security Group پورت‌های TCP `80` و `443` و در صورت استفاده HTTP/3، UDP `443` را باز کنید. پورت `8080` را عمومی نکنید؛ فقط Caddy باید به FineVPN برسد.
7. اجرای سرویس‌ها:

```bash
cp .env.example .env
# edit .env and set real domain/secrets
docker compose up -d --build
docker compose ps
docker compose logs -f finevpn caddy
```

8. پنل را از `https://DOMAIN` باز کنید؛ لینک اشتراک نیز `https://DOMAIN/sub/<UUID>` خواهد بود.
9. از Volumeهای `finevpn-data`، `caddy-data` و `caddy-config` محافظت کنید. `finevpn-data` شامل دیتابیس و اطلاعات حساس کاربران است.

## معماری شبکه

Caddy روی 80/443 TLS را خاتمه می‌دهد و ترافیک HTTP/WebSocket را به Nginx داخلی FineVPN روی 8080 می‌فرستد. Nginx درخواست‌های `/ws/...` را به Xray محلی می‌فرستد. در این نسخه endpoint فعال سرور VLESS over WebSocket است؛ سایر پروتکل‌های داخل کلاینت الزاماً روی این سرور فعال نیستند.
