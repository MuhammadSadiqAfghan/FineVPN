# راهنمای انتشار در GitHub

1. در GitHub یک مخزن جدید بسازید و فایل‌های پروژه را در آن قرار دهید.
2. قبل از Commit، فایل `.gitignore` را بررسی کنید؛ دیتابیس، رمزها، کلید نشست و فایل تنظیمات خصوصی نباید وارد مخزن شوند.
3. مقادیر واقعی `ADMIN_PASS` و `SECRET_KEY` را فقط در بخش Secrets/Variables سرویس مقصد وارد کنید؛ هرگز در README یا کد قرار ندهید.
4. برای Railway مخزن را به سرویس وصل کنید و مراحل `RAILWAY.md` را دنبال کنید.
5. برای VPS یا Amazon EC2 از `VPS_AMAZON.md` و فایل `docker-compose.yml` به‌عنوان نقطه شروع استفاده کنید.
6. پس از Deploy، ورود مدیر، ایجاد کاربر آزمایشی، به‌روزرسانی ترافیک و لینک Subscription را تست کنید.

لوگوی اصلی با URL ارائه‌شده مالک در هدرهای اصلی بارگذاری می‌شود و `static/finevpn-logo.svg` نسخه جایگزین در صورت در دسترس نبودن تصویر خارجی است.

راهنمای کلاینت‌های سازگار و لینک‌های رسمی دانلود در `docs/CLIENTS.md` قرار دارد. صفحه اشتراک نیز دکمه‌های دریافت Hiddify و V2Box برای Android/iOS و Hiddify برای Windows دارد.

برای Railway، متغیرهای HTTPS و WSS را مطابق `docs/deploy/railway.md` تعریف کنید. برای VPS/EC2 از Caddy Compose استفاده کنید؛ فایل `.env` واقعی نباید Commit شود.

## مجوز و مستندات

- مجوز پروژه: `LICENSE` (MIT)
- صفحه مجوز در پنل: `/license`
- راهنمای داخل پنل: `/guide`
- راهنمای لوگو/برند: `docs/ui/branding.md`
- راهنمای Subscription API: `docs/api/subscription.md`
