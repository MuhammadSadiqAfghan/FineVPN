# چک‌لیست تست FineVPN قبل و بعد از استقرار

## تست استاتیک
- [ ] `python -m py_compile app.py entrypoint.py`
- [ ] `docker compose config` (در سیستمی که Docker Compose نصب است)
- [ ] `docker build -t finevpn:test .`

## تست پنل
- [ ] `/healthz` پاسخ 200 بدهد.
- [ ] با نام `Admin` و رمز تنظیم‌شده ورود انجام شود؛ دکمه نمایش/پنهان رمز کار کند.
- [ ] کاربر آزمایشی با حجم/اعتبار بسازید، ویرایش، تمدید، غیرفعال‌سازی و حذف را امتحان کنید.
- [ ] Audit Log، CSV و Backup را فقط با نشست مدیر باز کنید.
- [ ] بکاپ را دانلود کرده، رمزگذاری کنید و در مخزن عمومی قرار ندهید.

## تست لینک اشتراک و حجم
- [ ] URL تولیدشده `https://.../sub/<UUID>` باشد.
- [ ] مرورگر صفحه وب اشتراک را نمایش دهد.
- [ ] User-Agent کلاینت، feed متنی/Base64 و هدر `Subscription-Userinfo` را دریافت کند.
- [ ] پس از عبور ترافیک آزمایشی واقعی از Xray، مقدار upload/download در API و صفحه اشتراک افزایش یابد.
- [ ] پس از ۱۵ ثانیه صفحه اشتراک مقدار تازه را از API دریافت کند.
- [ ] در صورت خاموش بودن StatsService، UI وضعیت unavailable را نشان دهد.
- [ ] لینک‌های one-tap برای Hiddify و V2Box روی دستگاهی که اپ نصب دارد، آزمایش شود.

## تست میزبان
- [ ] Railway: Volume `/data`، یک replica، دامنه HTTPS و WebSocket Upgrade.
- [ ] VPS/AWS: پورت‌های 80/443 و گواهی TLS Caddy، پایداری Volume و راه‌اندازی مجدد.
- [ ] پس از redeploy/restart، ورود مدیر، users.db و شمارنده‌های ذخیره‌شده باقی بمانند.

**یادآوری:** تست واقعی روی دامنه، پلن Railway، شبکه موبایل و کلاینت‌ها باید در همان محیط انجام شود؛ تست استاتیک به‌تنهایی اتصال VPN را اثبات نمی‌کند.


## Final 1.0 release extras

- Confirm the original logo URL loads, or place the supplied PNG at `static/finevpn-logo-original.png` for a fully local asset.
- Check CSS and JS from `static/finevpn-premium.css` and `static/finevpn-3d.js`.
- Check Hiddify import with `hiddify://import/<https-subscription-url>#FineVPN`.
- Check V2Box import with the percent-encoded `v2box://install-sub?url=...#FineVPN` link.
- Confirm the V2Box / Hiddify client displays traffic and expiry from `Subscription-Userinfo`.
- Verify Docker Xray asset checksums for AMD64 and ARM64 during build.
