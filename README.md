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
| `project-files/` | نسخة من ملفات مشروع Claude غير الكود: التدريب، والمراجعات، والمعاينات، والصور |

الإصدار وسجل التغييرات: `wms/CHANGELOG.txt`.

## التطابق مع ملفات المشروع
- `python3 tools/sync_project_files.py`: ينسخ `main` إلى ملفات المشروع (الكود في `Arkan-WH/`، و`project-files/` إلى جذرها).
- `python3 tools/sync_project_files.py --collect`: يجمع ما أُنشئ في ملفات المشروع إلى `project-files/` ليُضاف بـ commit.
- الحزم (zip) والـ patches محفوظة أيضاً داخل `project-files/` بنفس مساراتها في ملفات المشروع.
