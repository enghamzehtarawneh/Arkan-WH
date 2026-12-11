حزمة مشروع نظام إدارة المستودع — للمتابعة في محادثة جديدة
wms/            الكود (نفس ما يُثبَّت)
tests/          اختبارات الخادم والنسخة الاحتياطية + tests/fixtures (ملفات Excel للاختبار)
tools/          اختبارات الواجهة (uitest.js, mcheck.js, pwatest.js للهاتف والانقطاع) واختبار التحديث (يولّد مفتاحاً تجريبياً، لا يحتاج المفتاح الحقيقي)
i18n/           أدوات الترجمة: python3 extract.py && python3 build.py
release-tools/  التوقيع — المفتاح الحقيقي غير موجود هنا عمداً، والتوقيع فقط عند رفعه من حمزة
handover/       HANDOVER-AR.md, PROJECT-INSTRUCTIONS.md, تقرير المراجعة
docs/           خطط مؤجلة (استيراد الحركات القديمة)
فكّ الحزمة في /home/claude:  cd /home/claude && unzip Arkan-Project-Pack-*.zip && cp -r Arkan-Project/* . 
