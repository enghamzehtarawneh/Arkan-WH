# Arkan WH — نظام إدارة المستودع (مشروع الحسا)

نظام محلي لإدارة مستودع مشروع الحسا (خام 14 وخام 46) — شركة أركان.
Python stdlib + SQLite، وواجهة Vanilla JS. بلا مكتبات خارجية.

| المجلد | المحتوى |
|---|---|
| `wms/` | الكود الذي يُثبَّت في الموقع |
| `tests/` | اختبارات الخادم (`python3 tests/test_*.py`) |
| `tools/` | اختبارات الواجهة (`node tools/uitest.js ar|en`، `mcheck.js`، `pwatest.js`) واختبار التحديث |
| `i18n/` | أدوات الترجمة و`tm.json` |
| `release-tools/` | التوقيع. **المفتاح الخاص لا يُرفع هنا أبداً** |
| `handover/` | `HANDOVER-AR.md` و`PROJECT-INSTRUCTIONS.md` |
| `docs/` | الخطط المؤجلة |

الإصدار وسجل التغييرات: `wms/CHANGELOG.txt`.
