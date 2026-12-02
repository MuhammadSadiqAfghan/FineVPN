# Railway deployment · FineVPN ᵛ¹·⁰

این پروژه به‌صورت Dockerfile deploy می‌شود. Railway برای Public Networking دامنه HTTPS و گواهی TLS خودکار دارد و طبق مستندات فعلی، WebSocket روی HTTP/1.1 را می‌پذیرد. این نسخه از **VLESS WebSocket** پشت دامنه وب استفاده می‌کند؛ قرار نیست پورت خام TCP/UDP را از طریق HTTP domain در دسترس فرض کنیم. [Railway Public Networking](https://docs.railway.com/networking/public-networking) · [Specs and limits](https://docs.railway.com/networking/public-networking/specs-and-limits)

## مراحل

1. ریشه همین مخزن را به GitHub بفرستید و در Railway یک Project از GitHub Repo بسازید.
2. Builder را روی Dockerfile بگذارید و Deploy کنید. فایل `railway.toml` مسیر healthcheck یعنی `/healthz` را تعریف می‌کند.
3. در Settings → Networking یک Railway Domain بسازید. دامنه باید HTTPS معتبر داشته باشد.
4. در Variables این مقادیر را تنظیم کنید:

```env
ADMIN_USER=Admin
ADMIN_PASS=یک-رمز-قوی-و-منحصربه-فرد
SECRET_KEY=یک-کلید-تصادفی-طولانی-و-منحصربه-فرد
DATA_DIR=/data
COOKIE_SECURE=1
PUBLIC_BASE_URL=https://YOUR-SERVICE.up.railway.app
VPN_HOST=YOUR-SERVICE.up.railway.app
VPN_PORT=443
VPN_TLS=1
STATS_POLL_SECONDS=15
```

جایگزین `YOUR-SERVICE` را با دامنه واقعی Railway کنید. `PORT` را خود Railway تزریق می‌کند؛ آن را روی یک مقدار ثابت بازنویسی نکنید.

5. یک Volume به سرویس متصل کنید و Mount Path را دقیقاً `/data` بگذارید. بدون Volume پایدار، SQLite، رمز اولیه مدیر و تنظیمات با حذف/تعویض کانتینر از بین می‌روند.
6. برای SQLite و شمارنده‌های محلی Xray فعلاً فقط **یک replica** اجرا کنید؛ چند replica مستقل، دیتابیس و شمارنده یکسانی ندارند.
7. پس از Deploy، `/healthz`، ورود Admin، ساخت کاربر آزمایشی، لینک `https://.../sub/<UUID>` و اتصال WebSocket را بررسی کنید.

## لینک اشتراک HTTPS

در صفحه کاربر باید `https://YOUR-SERVICE.up.railway.app/sub/<UUID>` دیده شود. اگر لینک `http://` است، `PUBLIC_BASE_URL` را اصلاح کنید. لینک `/sub` و API از همین آدرس ساخته می‌شوند. Railway در edge، `X-Forwarded-Proto: https` و `X-Forwarded-Host` می‌فرستد؛ ProxyFix و Nginx این اطلاعات را نگه می‌دارند.

## مواردی که باید در محیط واقعی تست شوند

- مجازبودن اجرای Xray و Nginx به‌عنوان processهای کانتینر و مصرف منابع در پلن شما.
- رسیدن WebSocket Upgrade از دامنه Railway تا Nginx داخلی.
- فعال بودن Xray StatsService و به‌روزرسانی ارقام بعد از ایجاد ترافیک واقعی.
- persistence حجم و SQLite پس از redeploy.

Railway HTTPS و WebSocket را در edge پشتیبانی می‌کند، اما کارکرد نهایی VPN به deploy واقعی، پلن، محدودیت‌های حساب، منابع و اتصال آزمایش‌شده بستگی دارد. این راهنما جایگزین تست روی دامنه شما نیست.
