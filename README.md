# gold-news

صفحة أخبار الدهب + بوت تيليجرام بيفكّرك قبل الأخبار القوية (NFP وCPI وFOMC وPCE) بـ30 و5 دقايق.

**تذكير بالمواعيد بس، مش توصية شراء أو بيع.**

- `index.html`: الصفحة. المواعيد في `EVENTS`، والبوت بيقرا منها.
- `alerts.py`: البوت. الإعدادات في أول الملف.
- `.github/workflows/alerts.yml`: بيشغّل البوت كل نص ساعة.

الأسرار في Settings > Secrets and variables > Actions: `TELEGRAM_TOKEN` و`TELEGRAM_CHAT_ID`. ما تكتبهمش في أي ملف هنا.
