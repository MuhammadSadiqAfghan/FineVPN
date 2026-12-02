# برنامه‌های سازگار با FineVPN

لینک‌ها مستقیماً به فروشگاه یا مخزن رسمی سازنده می‌روند؛ FineVPN فایل نصب تغییریافته یا غیررسمی توزیع نمی‌کند.

| دستگاه | Hiddify | V2Box |
|---|---|---|
| Android | [Google Play](https://play.google.com/store/apps/details?id=app.hiddify.com) · [GitHub Releases](https://github.com/hiddify/hiddify-app/releases/latest) | [Google Play](https://play.google.com/store/apps/details?id=dev.hexasoftware.v2box) |
| iPhone / iPad | [App Store](https://apps.apple.com/app/hiddify-proxy-vpn/id6596777532) | [App Store](https://apps.apple.com/af/app/v2box-v2ray-client/id6446814690) |
| Windows 10/11 (64-bit) | [Hiddify Windows Releases](https://github.com/hiddify/hiddify-app/releases/latest) | نسخه رسمی Windows برای V2Box فهرست نشده است. |

## افزودن اشتراک

- **Hiddify:** دکمه «افزودن به Hiddify» را در صفحه اشتراک بزنید. لینک رسمی `hiddify://import/<subscription-url>#<name>` است. در صورت باز نشدن، URL کامل HTTPS را از Clipboard یا گزینه افزودن دستی وارد کنید.
- **V2Box:** دکمه «افزودن به V2Box» را بزنید. لینک رسمی `v2box://install-sub?url=<URL-encoded-subscription-url>#FineVPN` است. در صورت نیاز URL را در بخش Subscription به‌صورت دستی اضافه کنید.

## نمایش حجم و انقضا

Hiddify و V2Box هدر `Subscription-Userinfo` را می‌خوانند و اطلاعات آپلود، دانلود، مجموع، سقف و زمان انقضا را نمایش می‌دهند. هدرهای دقیق و قابلیت‌ها به نسخه برنامه وابسته‌اند. مستندات رسمی:

- [Hiddify URL Scheme and Subscription Headers](https://hiddify.com/app/URL-Scheme/)
- [V2Box Subscription Headers](https://v2box.app/developers/subscriptions)
- [V2Box URL Schemes](https://v2box.app/developers/url-schemes)

حجم فقط برای ترافیکی واقعی است که از Xray همین سرور FineVPN عبور می‌کند. مصرف کانفیگ خارجی یا اشتراک روی سرور شخص ثالث در این پنل قابل محاسبه نیست.

## پروتکل این سرور

این نسخه در سمت سرور **VLESS over WebSocket** را ارائه می‌کند و TLS در دامنه عمومی Railway یا Caddy خاتمه می‌یابد. اینکه یک کلاینت پروتکل‌های بیشتری را می‌شناسد به معنی فعال بودن همه آن پروتکل‌ها روی سرور FineVPN نیست.
