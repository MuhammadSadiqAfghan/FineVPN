<div align="center">
  <img src="https://i.ibb.co/23qKBjNv/copilot-image-1793563203439.png" alt="FineVPN original logo" width="150" />
  <h1>𝑭𝒊𝒏𝒆𝑽𝑷𝑵</h1>
  <p><strong>ᵛ¹·⁰ · Borderless Connections</strong></p>
  <p>مدیریت پنل VPN، اشتراک کاربران و API سابسکریپشن</p>
</div>

**مالک و نگهدارنده پروژه:** مـحـمـدصـادق افغان  
**پشتیبانی کاربران:** `@sadiq_AFG1` (لینک تماس در صفحه اشتراک نمایش داده می‌شود)  
**مجوز:** MIT License (متن کامل در `LICENSE`)

> پروژه برای مدیریت قانونی سرویس و کاربران طراحی شده است. امنیت، مجوزهای شبکه و قوانین میزبان را رعایت کنید. سازگاری با هر سرویس میزبانی تضمین مطلق نیست؛ محدودیت‌های هر پلتفرم در راهنماها توضیح داده شده.

## امکانات

- داشبورد مدیریتی با وضعیت واقعی منابع سیستم (CPU load، RAM، دیسک، uptime و سلامت processها)
- جمع‌آوری تفکیکی آپلود/دانلود از Xray StatsService و ذخیره اختلاف شمارنده‌ها در SQLite پایدار
- به‌روزرسانی صفحه عمومی اشتراک هر ۱۵ ثانیه از API بدون cache؛ نشان‌دادن هشدار وقتی منبع Xray در دسترس نیست
- گزارش رخدادهای مدیریتی (Audit Log)، خروجی CSV کاربران و بکاپ کامل دیتابیس/تنظیمات
- ساخت، ویرایش، تمدید، غیرفعال‌سازی و حذف کاربر
- تعیین سقف حجم و اعتبار زمانی
- لینک اختصاصی اشتراک و صفحه وضعیت کاربر
- هدرهای سازگار Subscription و API JSON برای ادغام اپ‌ها
- نام پروفایل FineVPN، نسخه ᵛ¹·⁰، مشخصات مالک و لینک پشتیبانی
- ربات تلگرام اختیاری برای اعلان‌ها و بررسی اشتراک
- رابط واکنش‌گرا برای موبایل، آیفون، تبلت و لپ‌تاپ؛ هویت بصری سه‌بعدی یکپارچه با کارت‌های شیشه‌ای عمق‌دار، نورپردازی، دکمه‌های برجسته، افکت Tilt دسکتاپ و چیدمان سازگار با موبایل/تبلت/لپ‌تاپ
- لوگوی اصلی ارسالی مالک در هدر، صفحه ورود، پنل ساب، صفحات مدیریت و favicon از URL مرکزی؛ SVG محلی fallback است. با قرار دادن PNG در `static/finevpn-logo-original.png`، سیستم خودکار از فایل محلی استفاده می‌کند
- لینک نصب رسمی Hiddify و V2Box برای Android و iOS و Hiddify برای Windows؛ همراه با لینک ورود یک‌لمسی به اشتراک
- Docker و راهنمای استقرار برای VPS و سرویس‌های ابری
- ذخیره‌سازی قابل انتقال با `DATA_DIR` و endpoint سلامت `/healthz`

## شروع سریع روی VPS با HTTPS خودکار

1. `.env.example` را به `.env` کپی کنید و `DOMAIN`، `PUBLIC_BASE_URL=https://DOMAIN`، `VPN_HOST=DOMAIN`، `ADMIN_PASS` و `SECRET_KEY` را تنظیم کنید.
2. رکورد DNS را به سرور وصل و پورت‌های 80/443 را در firewall باز کنید.
3. اجرا:

```bash
docker compose up -d --build
```

4. پنل و لینک اشتراک از `https://DOMAIN` ارائه می‌شوند؛ پورت داخلی 8080 عمومی نیست. برای Railway به راهنمای جداگانه مراجعه کنید.

## طراحی نهایی

- `static/finevpn-premium.css` — لایه مشترک سه‌بعدی و واکنش‌گرا
- `static/finevpn-3d.js` — Tilt دسکتاپ و بازخورد لمسی دکمه‌ها
- لوگوی اصلی در حال حاضر از URL مالک بارگیری می‌شود؛ اگر PNG را در `static/finevpn-logo-original.png` بگذارید، به‌صورت خودکار محلی می‌شود.

## راهنماهای جداگانه

- [یادداشت‌های نسخه نهایی](docs/FINAL-RELEASE.md)

- [پنل اصلی و داشبورد](docs/ui/main-panel.md)
- [پنل کاربران و مدیریت اشتراک](docs/ui/users-panel.md)
- [صفحه ورود و امنیت رمز](docs/ui/login.md)
- [صفحه Subscription و اطلاعات حجم](docs/ui/subscription.md)
- [راهنمای لوگو و برند](docs/ui/branding.md)
- [Subscription API و هدرهای Hiddify/V2Box](docs/api/subscription.md)
- [دانلود و راهنمای کلاینت‌های Android/iPhone/Windows](docs/CLIENTS.md)
- [چک‌لیست تست قبل و بعد از Deploy](docs/TESTING.md)
- [استقرار Railway](docs/deploy/railway.md)
- [استقرار VPS و سرور اختصاصی](docs/deploy/vps.md)
- [استقرار AWS](docs/deploy/aws.md)
- [امنیت، بکاپ و مجوز](docs/security/README.md)

## پلتفرم‌ها

| محیط | پنل/API | اجرای سرویس VPN و WebSocket |
|---|---|---|
| Docker روی Linux VPS | مناسب | مناسب با پورت‌ها، DNS و TLS صحیح |
| Railway | پنل/API و WebSocket روی دامنه HTTPS | این نسخه از VLESS WebSocket استفاده می‌کند؛ WebSocket در edge پشتیبانی می‌شود، اما اجرای نهایی باید با دامنه و پلن واقعی آزمایش شود |
| AWS EC2 | مناسب | مناسب، با Security Group و تنظیم DNS/TLS |
| سایر VPSها | مناسب | مناسب، اگر Docker و شبکه لازم پشتیبانی شوند |
| ARM64 VPS | با Dockerfile چندمعماری | نسخه Xray و معماری میزبان باید سازگار باشد |

**نکته:** Railway WebSocket را از طریق HTTPS پشتیبانی می‌کند و همین نسخه برای VLESS از WebSocket استفاده می‌کند؛ این موضوع با پورت خام TCP/UDP تفاوت دارد. محدودیت‌های حساب و منابع سرویس را بررسی و اتصال را پس از Deploy واقعی آزمایش کنید.

## اطلاعات ورود اولیه

- Username: `Admin`
- اگر `ADMIN_PASS` در محیط تعیین شده باشد، همان رمز استفاده می‌شود.
- اگر `ADMIN_PASS` تعیین نشده باشد: در اجرای اول رمز تصادفی ۲۲ کاراکتری ساخته می‌شود و در فایل `initial_admin_password.txt` داخل `DATA_DIR` قرار می‌گیرد.

رمز را فوراً از بخش تنظیمات تغییر دهید. `ADMIN_PASS` برای مقداردهی اولیه است؛ پس از ذخیره تغییر از پنل، اطلاعات فایل تنظیمات پایدار اولویت می‌گیرد. `SECRET_KEY` را اختصاصی تنظیم کنید. رمزهای جدید با hash نگهداری می‌شوند؛ تنظیمات قدیمی plaintext پس از ورود موفق به hash تبدیل می‌شوند. تلاش ورود ناموفق در هر IP محدود می‌شود و فایل رمز اولیه پس از تغییر رمز حذف خواهد شد. دکمه نمایش/پنهان رمز در صفحه ورود فعال است.

## API پایه

- Subscription: `/sub/<USER_UUID>`
- JSON API: `/api/sub/<USER_UUID>`
- Health: `/healthz`

UUID لینک اشتراک، توکن دسترسی خصوصی است. آن را در اسکرین‌شات، مخزن عمومی یا پیام عمومی منتشر نکنید.

## Separate guides
- `docs/GITHUB.md` — GitHub upload and secrets
- `docs/USAGE.md` — panel and subscription usage
- `docs/RAILWAY.md` — Railway deployment
- `docs/VPS_AMAZON.md` — VPS / Amazon EC2
- `docs/COMPATIBLE_HOSTING.md` — shared-hosting compatibility checklist

> لینک‌های عمومی Subscription به‌صورت پیش‌فرض فقط با HTTPS ساخته می‌شوند. متغیر `ALLOW_HTTP_PUBLIC_URL=1` صرفاً برای توسعه محلی است و نباید در استقرار عمومی فعال شود.
