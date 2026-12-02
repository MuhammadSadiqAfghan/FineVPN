# Railway

راهنمای کامل و متغیرها در [deploy/railway.md](deploy/railway.md) است.

این نسخه برای Railway از Dockerfile استفاده می‌کند و وب‌پنل، Subscription API و ورودی VLESS over WebSocket را از طریق دامنه HTTPS عمومی ارائه می‌دهد. Railway edge اتصال WebSocket روی HTTP/1.1 را پشتیبانی می‌کند؛ بنابراین این معماری با TCP Proxy خام یکی نیست.

الزامات استقرار: یک Railway Domain معتبر، Volume پایدار روی `/data`، متغیرهای `PUBLIC_BASE_URL` و `VPN_HOST`، و فقط یک replica برای SQLite و شمارنده‌های محلی Xray. پس از Deploy باید لینک `/sub/<UUID>`، WebSocket Upgrade و آمار Xray را با ترافیک واقعی آزمایش کنید.

هیچ تضمین مطلقی برای همه پلن‌ها/حساب‌ها وجود ندارد؛ محدودیت CPU/RAM، شبکه و سیاست‌های سرویس میزبان بر نتیجه اثر دارد.

`PUBLIC_BASE_URL` باید با `https://` شروع شود. لینک‌های عمومی اشتراک در این نسخه به HTTPS محدود شده‌اند؛ `ALLOW_HTTP_PUBLIC_URL=1` فقط برای تست محلی و هرگز برای سرویس عمومی است.
