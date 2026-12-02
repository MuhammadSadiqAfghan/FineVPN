# FineVPN Subscription API · ᵛ¹·⁰

تمام لینک‌های عمومی اشتراک باید با HTTPS منتشر شوند. روی Railway مقدار `PUBLIC_BASE_URL=https://<service>.up.railway.app` و `VPN_HOST=<service>.up.railway.app` را تنظیم کنید. روی VPS نیز دامنه‌ای که TLS آن توسط Caddy صادر شده است در همین متغیرها قرار می‌گیرد.

## 1. Client-compatible feed

`GET /sub/<UUID>`

برای Hiddify و V2Box پاسخ متن ساده‌ی لینک‌های share به صورت Base64 برگردانده می‌شود. برای دریافت خام می‌توان `?format=raw` اضافه کرد. UUID توکن خصوصی اشتراک است.

هدرهای اشتراک: 

- `Subscription-Userinfo: upload=<bytes>; download=<bytes>; total=<bytes>; expire=<unix_timestamp>`
- `Profile-Title: base64:<UTF-8 Base64 title>`
- `profile-update-interval: 12`
- `support-url: https://t.me/sadiq_AFG1`
- `profile-web-page-url: <HTTPS subscription page>`
- `announce: base64:<UTF-8 Base64 announcement>`

`upload` و `download` از شمارنده‌های مجزای Xray StatsService جمع می‌شوند؛ `used_bytes` مجموع این دو است. Xray هر ۱۵ ثانیه خوانده و اختلاف شمارنده تجمعی در SQLite ذخیره می‌شود. مقدار صفحه اشتراک هر ۱۵ ثانیه از API تازه‌سازی می‌شود. اگر StatsService در دسترس نباشد، صفحه وضعیت «منبع آمار در دسترس نیست» را نشان می‌دهد و داده ذخیره‌شده را به‌عنوان آمار زنده جا نمی‌زند.

نمایش حجم و انقضا در V2Box و Hiddify به پشتیبانی نسخه کلاینت از هدرهای Subscription بستگی دارد. مستندات رسمی: [V2Box subscription headers](https://v2box.app/developers/subscriptions) و [Hiddify app guide](https://hiddify.com/app/How-to-install-Hiddify-app/).

## 2. JSON API

`GET /api/sub/<UUID>`

خروجی شامل نام/نسخه FineVPN، مالک، پشتیبانی، وضعیت، کانفیگ فعال، وضعیت منبع آمار و حجم‌ها است.

نمونه‌ی شکل پاسخ (مقادیر صرفاً نمونه‌اند):

```json
{
  "name": "𝑭𝒊𝒏𝒆𝑽𝑷𝑵",
  "version": "ᵛ¹·⁰",
  "owner": "مـحـمـدصـادق افغان",
  "support": "@sadiq_AFG1",
  "is_active": true,
  "stats_source": "xray",
  "traffic": {
    "upload_bytes": 1073741824,
    "download_bytes": 5368709120,
    "used_bytes": 6442450944,
    "total_bytes": 53687091200,
    "remaining_bytes": 47185911808,
    "days_remaining": 12
  },
  "configs": ["vless://..."]
}
```

## 3. Live status

`GET /api/subscription-status/<UUID>`

صفحه‌ی وب اشتراک این endpoint را هر ۱۵ ثانیه برای تازه‌کردن حجم، تاریخ/روز باقی‌مانده و وضعیت منبع آمار فراخوانی می‌کند.

## 4. Import links

- Hiddify: `hiddify://import/<HTTPS_SUBSCRIPTION_URL>#FineVPN`
- V2Box: `v2box://install-sub?url=<URL-ENCODED_HTTPS_SUBSCRIPTION_URL>#FineVPN`

برای V2Box باید URL داخلی percent-encode شود. لینک یک‌لمسی در صفحه اشتراک همین کار را انجام می‌دهد.

## 5. Security

UUID لینک اشتراک، توکن دسترسی است؛ آن را در مخزن عمومی، اسکرین‌شات یا پیام عمومی قرار ندهید. endpointهای مدیریتی به نشست مدیر نیاز دارند. برای استقرار عمومی `ADMIN_PASS` و `SECRET_KEY` یکتا تنظیم و `/data` را روی Volume پایدار نگه دارید.
