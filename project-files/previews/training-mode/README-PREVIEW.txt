معاينة: «بيئة التدريب» بقاعدة منفصلة — تصميم فقط، لا تغيير على wms/.
mock.js / mock.css تُحقن في النظام الحقيقي أثناء التصوير. shots.js يلتقط: 1-settings (بطاقة الإعدادات)، 2-login (دخول بيئة التدريب)، 3-training-app (الشريط الأصفر داخل البيئة)، 4-real-menu (رابط البيئة في قائمة الجولات بالنظام الحقيقي).
التشغيل: NODE_PATH=/opt/node22/lib/node_modules node training-preview/shots.js ar|en
