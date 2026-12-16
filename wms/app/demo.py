# -*- coding: utf-8 -*-
"""
بيانات تجريبية للتعرّف على النظام: 6 أشهر من الحركات على أسطول آليات كاتربلر.
الأرقام والأسعار للتوضيح فقط. يمكن مسحها من الإعدادات ← إعادة ضبط النظام.
"""
import datetime
import random

from . import core
from .db import all_rows, one, scalar  # noqa
from . import getools as get_mod  # noqa: E402
from . import tires as tires_mod  # noqa: E402
from . import tyreflow  # noqa: E402

ITEMS = [
    # رقم القطعة، الاسم، الاسم الإنجليزي، الفئة، الوحدة، الموقع، حد الطلب، الحد الأعلى، التكلفة، الموديلات
    ('1R-0750', 'فلتر ديزل', 'Fuel Filter', 'فلاتر', 'حبة', 'A-01-01', 24, 80, 18.5, '777D, 777C, 775B, D9R, 992G'),
    ('1R-0716', 'فلتر زيت محرك', 'Engine Oil Filter', 'فلاتر', 'حبة', 'A-01-02', 20, 60, 21.75, '777D, 777C, 775B'),
    ('1R-1808', 'فلتر زيت محرك', 'Engine Oil Filter', 'فلاتر', 'حبة', 'A-01-03', 10, 36, 24.4, 'D9R, 16M'),
    ('1R-0739', 'فلتر زيت محرك', 'Engine Oil Filter', 'فلاتر', 'حبة', 'A-01-04', 8, 24, 27.9, '992G'),
    ('1R-0749', 'فلتر ديزل ثانوي', 'Secondary Fuel Filter', 'فلاتر', 'حبة', 'A-01-05', 10, 36, 19.6, '777D, 992G'),
    ('6I-2501', 'فلتر هواء رئيسي', 'Primary Air Filter', 'فلاتر', 'حبة', 'A-02-01', 5, 16, 138.0, '777D, 777C, 775B'),
    ('6I-2502', 'فلتر هواء ثانوي', 'Secondary Air Filter', 'فلاتر', 'حبة', 'A-02-02', 5, 16, 64.5, '777D, 777C, 775B'),
    ('1R-0777', 'فلتر هيدروليك', 'Hydraulic Filter', 'فلاتر', 'حبة', 'A-02-03', 5, 16, 46.0, '992G, D9R'),
    ('1R-0726', 'فلتر ناقل الحركة', 'Transmission Filter', 'فلاتر', 'حبة', 'A-02-04', 4, 14, 52.0, '777D, 777C, 775B'),
    ('DEO-15W40', 'زيت محرك DEO 15W-40', 'Engine Oil 15W-40', 'زيوت وشحوم وسوائل', 'لتر', 'OIL-01', 600, 2080, 3.45, 'كل الآليات'),
    ('TDTO-30', 'زيت ناقل حركة TDTO SAE 30', 'Transmission Oil SAE 30', 'زيوت وشحوم وسوائل', 'لتر', 'OIL-02', 250, 1040, 3.9, '777D, D9R, 992G'),
    ('HYDO-10', 'زيت هيدروليك HYDO 10W', 'Hydraulic Oil 10W', 'زيوت وشحوم وسوائل', 'لتر', 'OIL-03', 250, 1040, 3.6, '992G, D9R, 16M'),
    ('ELC-5050', 'سائل تبريد ELC جاهز 50/50', 'Coolant ELC Premix', 'زيوت وشحوم وسوائل', 'لتر', 'OIL-05', 200, 800, 2.85, 'كل الآليات'),
    ('GRS-3MOLY', 'شحم 3Moly متعدد الأغراض', 'Grease 3Moly', 'زيوت وشحوم وسوائل', 'كغم', 'OIL-06', 50, 180, 8.9, 'كل الآليات'),
    ('1U-3352', 'سن قادوس J350 طويل', 'Bucket Tip J350', 'أدوات القطع الأرضية (GET)', 'حبة', 'G-01-01', 10, 30, 92.0, '992G'),
    ('8E-6359', 'مسمار ومشبك سن J350', 'Pin & Retainer J350', 'أدوات القطع الأرضية (GET)', 'طقم', 'G-01-02', 10, 36, 14.5, '992G'),
    ('V39-TY', 'سن قادوس ESCO V39', 'ESCO V39 Tooth', 'أدوات القطع الأرضية (GET)', 'حبة', 'G-01-03', 10, 30, 78.0, '992G'),
    ('BIT-SV-171', 'بت حفر ثلاثي المخاريط 6¾ إنش', 'Tricone Bit 6-3/4"', 'أدوات القطع الأرضية (GET)', 'حبة', 'G-03-01', 2, 8, 1450.0, 'DM45'),
    ('BIT-VR-171', 'بت حفر ثلاثي المخاريط 6¾ إنش — Varel', 'Tricone Bit 6-3/4" Varel', 'أدوات القطع الأرضية (GET)', 'حبة', 'G-03-02', 2, 8, 1190.0, 'DM45'),
    ('BIT-SV-200', 'بت حفر ثلاثي المخاريط 7⅞ إنش', 'Tricone Bit 7-7/8"', 'أدوات القطع الأرضية (GET)', 'حبة', 'G-03-03', 2, 8, 1780.0, 'MD6200'),
    ('9W-1529', 'شفرة قطع للبلدوزر', 'Dozer Cutting Edge', 'أدوات القطع الأرضية (GET)', 'حبة', 'G-02-01', 2, 6, 415.0, 'D9R'),
    ('6Y-1937', 'زاوية شفرة End Bit', 'End Bit', 'أدوات القطع الأرضية (GET)', 'حبة', 'G-02-02', 2, 6, 268.0, 'D9R'),
    ('4T-4703', 'شفرة جريدر', 'Grader Cutting Edge', 'أدوات القطع الأرضية (GET)', 'حبة', 'G-02-03', 4, 12, 96.0, '16M'),
    ('8T-4136', 'برغي شفرة', 'Plow Bolt', 'براغي وعدد تثبيت', 'حبة', 'B-01-01', 40, 150, 2.8, 'D9R, 16M'),
    ('8T-4121', 'وردة صلبة', 'Hard Washer', 'براغي وعدد تثبيت', 'حبة', 'B-01-02', 60, 300, 0.45, 'عام'),
    ('TYR-2700R49', 'إطار 27.00R49 للشاحنة', 'Tire 27.00R49', 'إطارات وجنوط', 'حبة', 'T-01', 2, 6, 9650.0, '777D, 777C'),
    ('TYR-2400R35', 'إطار 24.00R35', 'Tire 24.00R35', 'إطارات وجنوط', 'حبة', 'T-02', 1, 4, 5200.0, '775B'),
    ('BAT-12V', 'بطارية 12 فولت', 'Battery 12V', 'كهرباء وحساسات', 'حبة', 'E-01-01', 4, 12, 158.0, 'كل الآليات'),
    ('LAMP-LED', 'كشاف LED عمل', 'LED Work Lamp', 'كهرباء وحساسات', 'حبة', 'E-01-02', 6, 20, 46.0, 'كل الآليات'),
    ('SNS-TEMP', 'حساس حرارة محرك', 'Engine Temp Sensor', 'كهرباء وحساسات', 'حبة', 'E-01-03', 3, 8, 72.0, '777D, D9R'),
    ('ALT-24V', 'دينمو شحن 24 فولت', 'Alternator 24V', 'كهرباء وحساسات', 'حبة', 'E-02-01', 1, 3, 640.0, '777D, 992G'),
    ('HOSE-HP12', 'خرطوم هيدروليك ضغط عالي 3/4 إنش', 'HP Hydraulic Hose 3/4"', 'سيور وخراطيم', 'متر', 'H-01-01', 25, 100, 18.0, '992G, D9R'),
    ('FAN-BELT', 'سير مروحة', 'Fan Belt', 'سيور وخراطيم', 'حبة', 'H-01-02', 4, 12, 38.0, '777D, 775B'),
    ('SEAL-KIT-CYL', 'طقم جلود جك هيدروليك', 'Cylinder Seal Kit', 'نظام هيدروليك', 'طقم', 'H-02-01', 2, 6, 185.0, '992G, D9R'),
    ('BRK-DISC', 'ديسك فرامل', 'Brake Disc', 'فرامل', 'حبة', 'K-01-01', 4, 12, 210.0, '777D, 777C'),
    ('INJ-ENG', 'بخاخ ديزل', 'Fuel Injector', 'قطع محرك', 'حبة', 'M-01-01', 2, 8, 520.0, '777D'),
    ('WP-ENG', 'طرمبة ماء محرك', 'Water Pump', 'قطع محرك', 'حبة', 'M-01-02', 1, 3, 780.0, '777D, 775B'),
    ('GSK-HEAD', 'جوان رأس محرك', 'Head Gasket', 'قطع محرك', 'حبة', 'M-01-03', 2, 6, 145.0, 'D9R, 992G'),
    ('RAG-KG', 'قماش تنظيف', 'Cleaning Rags', 'مواد استهلاكية', 'كغم', 'C-01', 20, 80, 1.6, 'عام'),
    ('WD40', 'بخاخ مزيل صدأ', 'Rust Remover Spray', 'مواد استهلاكية', 'حبة', 'C-02', 12, 48, 3.25, 'عام'),
    ('WELD-ROD', 'أسلاك لحام 3.2 ملم', 'Welding Rods 3.2mm', 'مواد استهلاكية', 'كغم', 'C-03', 10, 40, 4.8, 'عام'),
    ('OLD-GAUGE', 'عداد ضغط قديم (راكد)', 'Old Pressure Gauge', 'كهرباء وحساسات', 'حبة', 'Z-09-01', 0, 0, 85.0, '769C'),
    # عِدد الورشة — تُسلَّم كعهدة للفنيين
    ('TL-RING-SET', 'طقم مفاتيح رينغ 8–32 ملم', 'Ring Spanner Set 8-32mm', 'عِدد وأدوات الورشة', 'طقم', 'T-01-01', 2, 8, 65.0, 'عام'),
    ('TL-COMBO-SET', 'طقم مفاتيح شق رينغ 6–32 ملم', 'Combination Spanner Set 6-32mm', 'عِدد وأدوات الورشة', 'طقم', 'T-01-02', 2, 8, 58.0, 'عام'),
    ('TL-SOCK-34', 'طقم بوكسات 3/4 إنش', 'Socket Set 3/4"', 'عِدد وأدوات الورشة', 'طقم', 'T-01-03', 1, 4, 145.0, 'عام'),
    ('TL-SOCK-12', 'طقم بوكسات 1/2 إنش', 'Socket Set 1/2"', 'عِدد وأدوات الورشة', 'طقم', 'T-01-04', 2, 6, 72.0, 'عام'),
    ('TL-SCREW-SET', 'طقم مفكات', 'Screwdriver Set', 'عِدد وأدوات الورشة', 'طقم', 'T-02-01', 3, 10, 18.0, 'عام'),
    ('TL-PG-600', 'ساعة فحص ضغط هيدروليك 0–600 بار', 'Hydraulic Pressure Gauge 0-600 bar', 'عِدد وأدوات الورشة', 'حبة', 'T-02-02', 1, 4, 95.0, 'عام'),
    ('TL-TORQUE', 'مفتاح عزم 3/4 إنش', 'Torque Wrench 3/4"', 'عِدد وأدوات الورشة', 'حبة', 'T-02-03', 1, 3, 210.0, 'عام'),
    ('TL-MM', 'جهاز فحص كهرباء (ملتيميتر)', 'Multimeter', 'عِدد وأدوات الورشة', 'حبة', 'T-02-04', 1, 4, 35.0, 'عام'),
    # بدائل الفلاتر (أرقام تجريبية للتوضيح)
    ('FF-DEMO-0750', 'فلتر ديزل — بديل', 'Fuel Filter (equivalent)', 'فلاتر', 'حبة', 'A-01-06', 0, 0, 12.4, '777D, D9R'),
    ('P-DEMO-0750', 'فلتر ديزل — بديل', 'Fuel Filter (equivalent)', 'فلاتر', 'حبة', 'A-01-07', 0, 0, 13.1, '777D, D9R'),
    ('LF-DEMO-0716', 'فلتر زيت محرك — بديل', 'Engine Oil Filter (equivalent)', 'فلاتر', 'حبة', 'A-01-08', 0, 0, 14.9, '777D'),
    ('P-DEMO-2501', 'فلتر هواء رئيسي — بديل', 'Primary Air Filter (equivalent)', 'فلاتر', 'حبة', 'A-02-05', 0, 0, 96.0, '777D'),
    # مواد الآليات المساندة والسيارات
    ('OIL-10W40', 'زيت محرك 10W-40 للسيارات', 'Engine Oil 10W-40', 'زيوت وشحوم وسوائل', 'لتر', 'OIL-07', 60, 300, 2.9, 'سيارات ومساندة'),
    ('MB-OF-ACT', 'فلتر زيت شاحنة مرسيدس', 'Mercedes Truck Oil Filter', 'فلاتر', 'حبة', 'A-03-01', 4, 12, 16.5, 'Actros, Axor'),
    ('TY-OF-HLX', 'فلتر زيت تويوتا هايلكس/كوستر', 'Toyota Oil Filter', 'فلاتر', 'حبة', 'A-03-02', 6, 20, 6.8, 'Hilux, Coaster'),
    ('NS-OF-NAV', 'فلتر زيت نيسان نافارا', 'Nissan Navara Oil Filter', 'فلاتر', 'حبة', 'A-03-03', 4, 12, 7.2, 'Navara'),
    ('TYR-26570R16', 'إطار 265/70R16 للبك أب', 'Tire 265/70R16', 'إطارات وجنوط', 'حبة', 'T-03', 4, 12, 95.0, 'Hilux, Navara'),
    ('TYR-31580R225', 'إطار 315/80R22.5 للشاحنات', 'Tire 315/80R22.5', 'إطارات وجنوط', 'حبة', 'T-04', 4, 12, 310.0, 'Actros, Axor'),
]
EXTRA = {'FF-DEMO-0750': {'brand': 'Fleetguard', 'oem_ref': '1R-0750', 'open': 10},
         'P-DEMO-0750': {'brand': 'Donaldson', 'oem_ref': '1R-0750', 'open': 6},
         'LF-DEMO-0716': {'brand': 'Fleetguard', 'oem_ref': '1R-0716', 'open': 8},
         'P-DEMO-2501': {'brand': 'Donaldson', 'oem_ref': '6I-2501', 'open': 4}}
VEHICLES = [
    # الرقم، النوع، الصانع، الموديل، اللوحة، السنة، العداد النهائي (كم)، كم/يوم، فلتر الزيت، لترات الزيت
    ('MB-01', 'شاحنة نقل', 'Mercedes-Benz', 'Actros 3340', '10-23456', 2015, 412000, 180, 'MB-OF-ACT', 32),
    ('MB-02', 'صهريج مياه', 'Mercedes-Benz', 'Axor 2628', '10-34521', 2013, 365000, 140, 'MB-OF-ACT', 30),
    ('PU-01', 'بك أب', 'Toyota', 'Hilux', '22-15873', 2019, 186000, 150, 'TY-OF-HLX', 7),
    ('PU-02', 'بك أب', 'Nissan', 'Navara', '22-40218', 2020, 142000, 130, 'NS-OF-NAV', 7),
    ('BUS-01', 'باص نقل عمال', 'Toyota', 'Coaster', '30-11745', 2017, 298000, 110, 'TY-OF-HLX', 8),
]
TIRE_BRANDS = ['Michelin XDR2', 'Bridgestone VRLS', 'Goodyear RL-4H']

MACHINES = [
    # الرقم، النوع، الموديل، التسلسلي، الموقع، السنة، العداد النهائي، معدل الساعات اليومي
    ('777D-01', 'شاحنة قلاب', '777D', 'AGC00412', 'خام 14', 2009, 38420, 16),
    ('777D-02', 'شاحنة قلاب', '777D', 'AGC00587', 'خام 14', 2010, 36150, 16),
    ('777D-03', 'شاحنة قلاب', '777D', '3PR01266', 'خام 14', 2004, 52870, 15),
    ('777C-04', 'شاحنة قلاب', '777C', '4XJ00933', 'خام 46', 1997, 71240, 13),
    ('775B-05', 'شاحنة قلاب', '775B', '', 'خام 46', 1996, 68310, 12),
    ('992G-01', 'لودر عجلات', '992G', '', 'خام 14', 2003, 41760, 15),
    ('D9R-01', 'بلدوزر', 'D9R', '', 'خام 14', 2005, 39880, 12),
    ('D9R-02', 'بلدوزر', 'D9R', '', 'خام 46', 2006, 37210, 11),
    ('16M-01', 'جريدر', '16M', '', 'خام 46', 2012, 21450, 8),
    ('DM45-01', 'دريل', 'DM45', '', 'خام 14', 2014, 18420, 10),
    ('MD6200-01', 'دريل', 'MD6200', '', 'خام 46', 2019, 9860, 11),
    ('WS-GEN', 'مركز كلفة', 'الورشة العامة', '', 'الحسا — الورشة', None, 0, 0),
]

EMPLOYEES = [('إبراهيم', 'ميكانيكي'), ('سيد', 'ميكانيكي'), ('عمر', 'ميكانيكي'), ('زياد', 'ميكانيكي'),
             ('فادي', 'فني صيانة'), ('جمال', 'فني صيانة'), ('إسلام', 'فني صيانة'), ('أحمد', 'فني صيانة'),
             ('م. معتصم السحيمات', 'مهندس صيانة'), ('م. عون الخشمان', 'مهندس صيانة'), ('جمعة', 'فني بناشر'),
             ('Kumarsen', 'آمر الحفارات'), ('علي حسن', 'ميكانيكي حفارات'), ('ياسر', 'ميكانيكي حفارات'),
             ('سليمان', 'آمر اللوادر'), ('نبيل', 'آمر البلدوزرات'), ('رائد', 'آمر الجريدر')]

SUPPLIERS = [('الوكيل المعتمد لمعدات كاتربلر', 'قسم قطع الغيار', '06-5000000'),
             ('الشركة المتحدة للزيوت', 'المبيعات', '06-4000000'),
             ('مستودعات النخبة للإطارات', 'المبيعات', '06-3000000'),
             ('مؤسسة الأفق لقطع الغيار', 'المحاسبة', '06-2000000'),
             ('ورشة الدقة للخدمات الهيدروليكية', 'الإدارة', '079-0000000'),
             ('ورشة الكهرباء والتوربو الفنية', 'الإدارة', '079-1111111'),
             ('ورشة المحركات الحديثة', 'الإدارة', '079-2222222')]

CAT_SUPPLIER = {'زيوت وشحوم وسوائل': 1, 'إطارات وجنوط': 2, 'سيور وخراطيم': 3, 'مواد استهلاكية': 3}
from . import units as U  # noqa: E402

# الصيانة الدورية حسب نوع الآلية: (القطع كل 250 ساعة، إضافات كل 500، إضافات كل 1000)
PM = {
    '777D': ([('1R-0716', 2), ('1R-0750', 2), ('1R-0749', 1), ('DEO-15W40', 90), ('GRS-3MOLY', 3)],
             [('6I-2501', 1), ('6I-2502', 1)], [('1R-0726', 1), ('TDTO-30', 60), ('ELC-5050', 20)]),
    '777C': ([('1R-0716', 2), ('1R-0750', 2), ('DEO-15W40', 85), ('GRS-3MOLY', 3)],
             [('6I-2501', 1), ('6I-2502', 1)], [('1R-0726', 1), ('TDTO-30', 60)]),
    '775B': ([('1R-0716', 2), ('1R-0750', 2), ('DEO-15W40', 75), ('GRS-3MOLY', 3)],
             [('6I-2501', 1), ('6I-2502', 1)], [('1R-0726', 1), ('TDTO-30', 50)]),
    '992G': ([('1R-0739', 2), ('1R-0750', 2), ('1R-0749', 1), ('DEO-15W40', 95), ('GRS-3MOLY', 5)],
             [('1R-0777', 2), ('HYDO-10', 60)], [('TDTO-30', 80)]),
    'D9R': ([('1R-1808', 1), ('1R-0750', 2), ('DEO-15W40', 55), ('GRS-3MOLY', 4)],
            [('1R-0777', 1), ('HYDO-10', 40)], [('TDTO-30', 70)]),
    '16M': ([('1R-1808', 1), ('1R-0750', 1), ('DEO-15W40', 30), ('GRS-3MOLY', 2)], [('HYDO-10', 25)], []),
}

BREAKDOWNS = {
    'شاحنة قلاب': [('تسريب زيت هيدروليك من خرطوم القلاب', [('HOSE-HP12', 3)], 0),
                   ('عطل في حساس حرارة المحرك', [('SNS-TEMP', 1)], 0),
                   ('تآكل ديسكات الفرامل الخلفية', [('BRK-DISC', 2)], 0),
                   ('انقطاع سير المروحة', [('FAN-BELT', 1)], 0),
                   ('ضعف شحن البطاريات', [('BAT-12V', 2)], 0),
                   ('تلف كشاف العمل الأمامي', [('LAMP-LED', 2)], 0),
                   ('دخان أسود وضعف عزم — فحص البخاخات', [('INJ-ENG', 1)], 180),
                   ('ارتفاع حرارة المحرك — تغيير طرمبة الماء', [('WP-ENG', 1), ('ELC-5050', 40)], 0),
                   ('عطل الدينمو', [('ALT-24V', 1)], 0)],
    'لودر عجلات': [('انفجار خرطوم هيدروليك الذراع', [('HOSE-HP12', 4), ('HYDO-10', 30)], 0),
                   ('تسريب من جك الرفع', [('SEAL-KIT-CYL', 1), ('HYDO-10', 40)], 650),
                   ('تلف كشاف العمل', [('LAMP-LED', 1)], 0)],
    'بلدوزر': [('تسريب من جك الشفرة', [('SEAL-KIT-CYL', 1), ('HYDO-10', 30)], 480),
               ('انفجار خرطوم هيدروليك', [('HOSE-HP12', 2)], 0),
               ('عطل حساس الحرارة', [('SNS-TEMP', 1)], 0),
               ('ضعف البطاريات', [('BAT-12V', 2)], 0)],
    'جريدر': [('تلف كشاف العمل', [('LAMP-LED', 1)], 0), ('ضعف البطاريات', [('BAT-12V', 2)], 0)],
}



def _no_wo(data):
    """أُلغيت وحدة أوامر العمل (1.0.2): تُحسب القيم العشوائية كما كانت ليبقى العرض التجريبي ثابتاً، ولا يُنشأ شيء"""
    return {'id': None}

def load(conn, admin):
    rnd = random.Random(2026)
    real_now = core.now
    end = real_now().date()
    start = end - datetime.timedelta(days=182)
    sim = {'dt': datetime.datetime.combine(start, datetime.time(7, 30))}
    core.now = lambda: sim['dt']

    def at(d, h, m=0):
        sim['dt'] = datetime.datetime.combine(d, datetime.time(h, m))
        return d.isoformat(), '%02d:%02d' % (h, m)

    try:
        def mk_user(username, pw, name, role):
            uid = core.save_user(conn, admin, {'username': username, 'password': pw, 'full_name': name, 'role': role}, demo=True)['id']
            return one(conn, 'SELECT * FROM users WHERE id=?', (uid,))
        mk_user('sysadmin', 'sysadmin123', 'مدير النظام', 'admin')
        store = mk_user('store', 'store123', 'حسن القطاونة', 'storekeeper')
        mk_user('manager', 'manager123', 'م. محمود الموالي', 'manager')
        mk_user('acc', 'acc123', 'قسم المحاسبة', 'accountant')
        mk_user('helper', 'helper123', 'خالد الطراونة', 'store_assistant')
        for un, nm in (('faisal', 'فيصل العساسفة'), ('ali', 'علي الكفاوين'), ('abdullah', 'عبدالله العساسفة')):
            mk_user(un, un + '123', nm, 'store_assistant')
        maint = mk_user('maint', 'maint123', 'م. معتصم السحيمات', 'maintenance')
        mk_user('maint2', 'maint2123', 'م. عون الخشمان', 'maintenance')
        core.ensure_default_categories(conn)
        sup_ids = [core.save_simple(conn, admin, 'suppliers', {'name': n, 'contact': c, 'phone': p})['id'] for n, c, p in SUPPLIERS]
        emp_ids = [core.save_simple(conn, admin, 'employees', {'name': n, 'job_title': j, 'department': 'الصيانة'})['id']
                   for n, j in EMPLOYEES]
        emps = list(zip(emp_ids, [e[0] for e in EMPLOYEES]))
        days = (end - start).days
        machines = {}
        for code, typ, model, sn, site, year, final_h, rate in MACHINES:
            start_h = max(final_h - days * rate * 6 / 7.0, 0)
            mid = core.save_machine(conn, admin, {'code': code, 'type': typ, 'model': model, 'serial_no': sn, 'site': site,
                                                  'year': year or '', 'hour_meter': round(start_h),
                                                  'fleet': 'cost_center' if typ == 'مركز كلفة' else 'heavy',
                                                  'make': '' if typ == 'مركز كلفة' else ('Atlas Copco' if model == 'DM45' else 'Caterpillar')})['id']
            machines[code] = {'id': mid, 'type': typ, 'model': model, 'h': start_h, 'rate': rate, 'final': final_h,
                              'next_pm': (int(start_h // 250) + 1) * 250}
        vehicles = {}
        for code, typ, make, model, plate, year, final_km, rate, of, oil in VEHICLES:
            start_km = max(final_km - days * rate * 6 / 7.0, 0)
            mid = core.save_machine(conn, admin, {'code': code, 'type': typ, 'model': model, 'make': make, 'plate_no': plate,
                                                  'year': year, 'hour_meter': round(start_km), 'fleet': 'support', 'meter_unit': 'km',
                                                  'site': 'الحسا'})['id']
            vehicles[code] = {'id': mid, 'km': start_km, 'rate': rate, 'final': final_km, 'filter': of, 'oil': oil,
                              'next': (int(start_km // 10000) + 1) * 10000, 'type': typ}
        items = {}
        for pn, name, en, cat, unit, loc, mn, mx, cost, models in ITEMS:
            iid = core.create_item(conn, admin, {'part_no': pn, 'name': name, 'name_en': en, 'category': cat, 'unit': unit,
                                                 'location': loc, 'min_qty': mn, 'max_qty': mx, 'models': models,
                                                 'brand': '' if cat in ('مواد استهلاكية', 'عِدد وأدوات الورشة') else 'Caterpillar',
                                                 'notes': 'صنف تجريبي'})['id']
            items[pn] = {'id': iid, 'cost': cost, 'min': mn, 'max': mx, 'cat': cat}
            if pn in EXTRA:
                conn.execute('UPDATE items SET brand=?, oem_ref=?, group_key=norm(?) WHERE id=?',
                             (EXTRA[pn]['brand'], EXTRA[pn]['oem_ref'], EXTRA[pn]['oem_ref'], iid))
        # الأرصدة الافتتاحية
        d0, t0 = at(start, 8)
        lines = []
        for pn, it in items.items():
            q = rnd.randint(int(it['min'] * 1.6) + 1, max(int(it['min'] * 1.6) + 2, int(it['max'] * 0.9))) if it['max'] else 3
            if pn.startswith('TYR'):
                q = it['min'] + 2
            if pn in EXTRA:
                q = EXTRA[pn]['open']
            lines.append({'item_id': it['id'], 'qty': q, 'unit_cost': it['cost']})
        core.create_voucher(conn, admin, {'type': 'OPEN', 'date': d0, 'time': t0, 'lines': lines,
                                          'notes': 'أرصدة افتتاحية عند بدء استخدام النظام'})

        def stock(pn):
            return scalar(conn, 'SELECT qty FROM items WHERE id=?', (items[pn]['id'],))

        maint_user = None
        sizes = {'777D-01': '27.00R49', '777D-02': '27.00R49', '777D-03': '27.00R49', '777C-04': '27.00R49', '775B-05': '24.00R35'}
        tire_item = {'27.00R49': 'TYR-2700R49', '24.00R35': 'TYR-2400R35'}
        sn_seq = [41200]
        at(start, 8, 30)
        for code, size in sizes.items():
            for k, pos in enumerate(U.TIRE_POSITIONS[:6]):
                sn_seq[0] += rnd.randint(7, 90)
                r = U.register(conn, admin, {'kind': 'tire', 'origin': 'other', 'part_no': tire_item[size], 'size': size,
                                             'brand': TIRE_BRANDS[(k + len(code)) % 3], 'mfg_year': str(rnd.choice([2022, 2023, 2023, 2024])),
                                             'serial_no': 'SN%d' % sn_seq[0], 'cost': items[tire_item[size]]['cost'] * 0.95,
                                             'notes': 'إطار مركّب قبل بدء استخدام النظام'})
                U.mount(conn, admin, r['id'], {'machine_id': machines[code]['id'], 'position': pos, 'date': start.isoformat(),
                                               'hour_meter': round(machines[code]['h'] - rnd.randint(150, 2400)), 'person': 'جمعة'})

        # إطارات اللودر والجريدر بمواقعها حسب نوع الآلية
        for code, size, brand, poss in (('992G-01', '45/65R45', 'Bridgestone VSDL', ['أمامي يمين', 'أمامي يسار', 'خلفي يمين', 'خلفي يسار']),
                                        ('16M-01', '23.5R25', 'Triangle TB598', ['أمامي يمين', 'أمامي يسار', 'خلفي يمين أمامي', 'خلفي يمين خلفي', 'خلفي يسار أمامي', 'خلفي يسار خلفي'])):
            for k, pos in enumerate(poss):
                sn_seq[0] += rnd.randint(7, 90)
                r = U.register(conn, admin, {'kind': 'tire', 'origin': 'other', 'description': 'إطار ' + size, 'size': size, 'brand': brand,
                                             'mfg_year': str(rnd.choice([2022, 2023, 2024])), 'serial_no': 'SN%d' % sn_seq[0], 'cost': 9800 if size.startswith('45') else 2100,
                                             'notes': 'إطار مركّب قبل بدء استخدام النظام'})
                U.mount(conn, admin, r['id'], {'machine_id': machines[code]['id'], 'position': pos, 'date': start.isoformat(),
                                               'hour_meter': round(machines[code]['h'] - rnd.randint(300, 2600)), 'person': 'جمعة'})
        # مواصفات المداس لكل مقاس (قيم تجريبية يعدّلها مسؤول الإطارات)
        TSPEC = {'27.00R49': (75, 12, 1.0), '24.00R35': (60, 10, 1.1), '45/65R45': (113, 15, 1.6), '23.5R25': (45, 8, 0.45)}
        for sz, (nd, md, _r) in TSPEC.items():
            conn.execute('INSERT OR REPLACE INTO tire_specs(size_key, size, new_depth, min_depth, updated_at) VALUES (?,?,?,?,?)',
                         (tires_mod.size_key(sz), sz, nd, md, core.now_ts()))
        tdepth = {}

        def tire_inspect(d):
            """فحص دوري لعمق المداس لكل الإطارات المركّبة (يقوم به فني البناشر)"""
            ds, _ = at(d, 7, 40)
            for u in all_rows(conn, "SELECT u.*, m.code FROM units u JOIN machines m ON m.id=u.machine_id WHERE u.kind='tire' AND u.status='mounted'"):
                if u['code'] not in machines:      # إطارات المركبات الخفيفة: لا فحص دوري للمداس في البيانات التجريبية
                    continue
                nd, md, rate = TSPEC.get(u['size'], (60, 10, 1.0))
                h = round(machines[u['code']]['h'])
                if u['id'] not in tdepth:
                    ran = max(0, h - (u['mount_hour_meter'] or h))
                    fresh = u['mount_date'] != start.isoformat()
                    tdepth[u['id']] = [nd if fresh else max(md + 1.5, nd - rate * ran / 100 - rnd.uniform(0, nd * 0.55)), h]
                else:
                    dep, h0 = tdepth[u['id']][:2]
                    if len(tdepth[u['id']]) > 2 and tdepth[u['id']][2] != u['machine_id']:
                        h0 = h   # نُقل لآلية أخرى: لا يُحسب فرق عدادين مختلفين
                    tdepth[u['id']] = [max(md - 2, dep - rate * max(0, h - h0) / 100 * rnd.uniform(0.8, 1.25)), h]
                tdepth[u['id']] = tdepth[u['id']][:2] + [u['machine_id']]
                conn.execute('INSERT INTO tire_depths(unit_id, date, depth, machine_id, position, hour_meter, notes, user_id, created_at) VALUES (?,?,?,?,?,?,?,?,?)',
                             (u['id'], ds, round(tdepth[u['id']][0], 1), u['machine_id'], u['position'], h, 'فحص دوري — جمعة', store['id'], core.now_ts()))

        tire_inspect(start)

        def tire_change(d, code, pos, reason, cond):
            size = sizes[code]
            pn = tire_item[size]
            if stock(pn) < 1:
                return
            cur = one(conn, "SELECT * FROM units WHERE machine_id=? AND position=? AND status='mounted' AND kind='tire'",
                      (machines[code]['id'], pos))
            ds, _ = at(d, 10, 5)
            hm = round(machines[code]['h'])
            if cur:
                U.dismount(conn, admin, cur['id'], {'date': ds, 'hour_meter': hm, 'reason': reason, 'condition': cond,
                                                     'person': 'جمعة'})
            sn_seq[0] += rnd.randint(30, 400)
            r = U.register(conn, admin, {'kind': 'tire', 'origin': 'new', 'item_id': items[pn]['id'], 'size': size,
                                         'brand': rnd.choice(TIRE_BRANDS), 'mfg_year': '2025', 'serial_no': 'SN%d' % sn_seq[0],
                                         'date': ds})
            at(d, 10, 40)
            U.mount(conn, store, r['id'], {'machine_id': machines[code]['id'], 'position': pos, 'date': ds, 'hour_meter': hm,
                                           'person': 'جمعة'})
            return cur

        def issue(d, hh, mm, mcode, receiver, parts, reason, wo_id=None, hm=None, user=store):
            ln = []
            for pn, q in parts:
                avail = stock(pn)
                q = min(q, avail)
                if q > 0:
                    ln.append({'item_id': items[pn]['id'], 'qty': q})
            if not ln:
                return None
            ds, ts = at(d, hh, mm)
            return core.create_voucher(conn, user, {'type': 'OUT', 'date': ds, 'time': ts, 'machine_id': machines[mcode]['id'],
                                                    'employee_id': receiver[0], 'wo_id': wo_id, 'reason': reason,
                                                    'hour_meter': round(hm) if hm else None, 'lines': ln})

        pending = []      # (date, supplier_idx, [(pn, qty)], pr_id, inv_no)
        ordered = set()
        inv_seq = [5100]

        def plan_restock(d):
            low = [pn for pn, it in items.items() if it['min'] > 0 and stock(pn) <= it['min'] and pn not in ordered]
            groups = {}
            for pn in low:
                groups.setdefault(CAT_SUPPLIER.get(items[pn]['cat'], 0), []).append(pn)
            for si, pns in groups.items():
                lines_pr = [{'item_id': items[pn]['id'], 'qty': max(items[pn]['max'] - stock(pn), items[pn]['min']),
                             'est_price': items[pn]['cost']} for pn in pns]
                ds, _ = at(d, 16, rnd.randint(0, 25))
                pr = core.create_pr(conn, store, {'date': ds, 'requested_by': 'حسن القطاونة', 'supplier_id': sup_ids[si],
                                                  'priority': 'urgent' if any(stock(p) <= 0 for p in pns) else 'normal',
                                                  'notes': 'إعادة تعبئة الأصناف التي وصلت حد الطلب', 'lines': lines_pr})
                at(d, 16, 45)
                core.set_pr_status(conn, admin, pr['id'], 'approved', 'معتمد')
                nd = d + datetime.timedelta(days=1)
                if nd <= end:
                    at(nd, 9, 15)
                    core.set_pr_status(conn, store, pr['id'], 'ordered', 'أُرسل أمر الشراء للمورد')
                lead = rnd.randint(3, 9) if si != 2 else rnd.randint(7, 14)
                pending.append((d + datetime.timedelta(days=lead), si, [(pn, l['qty']) for pn, l in zip(pns, lines_pr)], pr['id'], None))
                ordered.update(pns)

        def receive(d, si, plines, pr_id, inv_no):
            months = (d - start).days / 30.0
            partial = rnd.random() < 0.18 and len(plines) > 1 and inv_no is None
            got, rest = [], []
            for pn, q in plines:
                if partial and rnd.random() < 0.5:
                    rest.append((pn, q))
                    continue
                price = round(items[pn]['cost'] * (1 + 0.012 * months) * rnd.uniform(0.98, 1.03), 3)
                got.append({'item_id': items[pn]['id'], 'qty': q, 'unit_cost': price})
            if not got:
                got, rest = [{'item_id': items[plines[0][0]]['id'], 'qty': plines[0][1], 'unit_cost': items[plines[0][0]]['cost']}], plines[1:]
            inv_seq[0] += rnd.randint(3, 40)
            inv = inv_no or ('INV-%d' % inv_seq[0])
            ds, ts = at(d, 7, rnd.randint(0, 25))
            core.create_voucher(conn, store, {'type': 'IN', 'date': ds, 'time': ts, 'supplier_id': sup_ids[si], 'pr_id': pr_id,
                                              'invoice_no': inv, 'invoice_date': ds, 'lines': got,
                                              'notes': 'استلام جزئي' if rest else ''})
            for l in got:
                pn = [k for k, v in items.items() if v['id'] == l['item_id']][0]
                ordered.discard(pn)
            if rest:
                pending.append((d + datetime.timedelta(days=rnd.randint(4, 9)), si, rest, pr_id, None))

        reps = {}

        def scripted(day, d):
            hm = lambda c: round(machines[c]['h'])  # noqa: E731
            if day == 30 and stock('ALT-24V') >= 1:
                ds, ts = at(d, 12, 15)
                wo = _no_wo({'machine_id': machines['777D-02']['id'], 'date_open': ds, 'type': 'إصلاح عطل',
                                                  'description': 'عطل الدينمو — لا يشحن', 'technician': 'فادي', 'status': 'done',
                                                  'date_done': ds, 'done_notes': 'تم تركيب دينمو جديد وفحص الشحن', 'hour_meter': hm('777D-02'),
                                                  'labor_hours': 3, 'labor_cost': 21, 'downtime_hours': 6})
                core.create_voucher(conn, store, {'type': 'OUT', 'date': ds, 'time': ts, 'machine_id': machines['777D-02']['id'],
                                                  'employee_id': emps[2][0], 'wo_id': wo['id'], 'reason': 'إصلاح عطل', 'hour_meter': hm('777D-02'),
                                                  'lines': [{'item_id': items['ALT-24V']['id'], 'qty': 1, 'old_part': True,
                                                             'old_condition': 'repair', 'old_serial': 'ALT-77812'}]})
            if day == 34:
                u = one(conn, "SELECT id FROM units WHERE serial_no='ALT-77812'")
                if u:
                    at(d, 9, 0)
                    reps['alt'] = U.send_repair(conn, store, u['id'], {'supplier_id': sup_ids[5], 'date': d.isoformat(),
                                                                       'expected_date': (d + datetime.timedelta(days=10)).isoformat(),
                                                                       'reason': 'إعادة لف وتغيير البيليات والفحمات', 'person': 'حسن القطاونة'})
            if day == 46 and reps.get('alt'):
                at(d, 10, 0)
                U.receive_repair(conn, store, reps['alt']['id'], {'result': 'returned', 'date': d.isoformat(), 'cost': 185,
                                                                 'job_no': 'JW-2215', 'invoice_no': 'EL-5521', 'warranty': '3 أشهر'})
            if day == 70:
                u = one(conn, "SELECT id FROM units WHERE serial_no='ALT-77812' AND status='in_stock'")
                if u:
                    ds, _ = at(d, 11, 30)
                    U.register(conn, store, {'kind': 'part', 'origin': 'used', 'part_no': 'ALT-24V', 'serial_no': 'ALT-66120',
                                             'machine_id': machines['777C-04']['id'], 'date': ds, 'hour_meter': hm('777C-04'),
                                             'reason': 'عطل الدينمو', 'condition': 'scrap', 'person': 'فادي'})
                    U.mount(conn, store, u['id'], {'machine_id': machines['777C-04']['id'], 'date': ds, 'hour_meter': hm('777C-04'),
                                                  'person': 'فادي', 'notes': 'تركيب دينمو مُصلّح'})
            if day == 72:
                u = one(conn, "SELECT id FROM units WHERE serial_no='ALT-66120'")
                if u:
                    at(d, 13, 0)
                    U.scrap(conn, store, u['id'], {'date': d.isoformat(), 'reason': 'تلف الملفات — غير قابل للإصلاح'})
            if day == 140:
                u = one(conn, "SELECT id FROM units WHERE serial_no='ALT-77812' AND status='mounted'")
                if u:
                    at(d, 12, 40)
                    U.dismount(conn, store, u['id'], {'date': d.isoformat(), 'hour_meter': hm('777C-04'), 'reason': 'عاد العطل — ضعف الشحن',
                                                      'condition': 'repair', 'person': 'فادي'})
                    at(d, 15, 0)
                    reps['alt2'] = U.send_repair(conn, store, u['id'], {'supplier_id': sup_ids[5], 'date': d.isoformat(),
                                                                        'reason': 'فحص بعد عودة العطل ضمن الكفالة'})
            if day == 150 and reps.get('alt2'):
                at(d, 10, 0)
                U.receive_repair(conn, store, reps['alt2']['id'], {'result': 'failed', 'date': d.isoformat(), 'cost': 0,
                                                                  'job_no': 'JW-2398', 'notes': 'غير قابل للإصلاح — تلف الجسم'})
            if day == 55 and stock('WP-ENG') >= 1:
                ds, ts = at(d, 12, 45)
                core.create_voucher(conn, store, {'type': 'OUT', 'date': ds, 'time': ts, 'machine_id': machines['777D-03']['id'],
                                                  'employee_id': emps[1][0], 'reason': 'إصلاح عطل', 'hour_meter': hm('777D-03'),
                                                  'lines': [{'item_id': items['WP-ENG']['id'], 'qty': 1, 'old_part': True,
                                                             'old_condition': 'repair', 'old_serial': 'WP-30917'}]})
            if day == 60:
                u = one(conn, "SELECT id FROM units WHERE serial_no='WP-30917'")
                if u:
                    at(d, 9, 30)
                    reps['wp'] = U.send_repair(conn, store, u['id'], {'supplier_id': sup_ids[6], 'date': d.isoformat(),
                                                                      'reason': 'تغيير الميكانيكال سيل والريش', 'job_no': 'ENG-884'})
            if day == 75 and reps.get('wp'):
                at(d, 10, 30)
                U.receive_repair(conn, store, reps['wp']['id'], {'result': 'returned', 'date': d.isoformat(), 'cost': 210,
                                                                'job_no': 'ENG-884', 'invoice_no': 'MW-1043', 'warranty': '6 أشهر'})
            if day == 121 and stock('INJ-ENG') >= 1:
                ds, ts = at(d, 12, 5)
                core.create_voucher(conn, store, {'type': 'OUT', 'date': ds, 'time': ts, 'machine_id': machines['777D-01']['id'],
                                                  'employee_id': emps[1][0], 'reason': 'إصلاح عطل', 'hour_meter': hm('777D-01'),
                                                  'lines': [{'item_id': items['INJ-ENG']['id'], 'qty': 1, 'old_part': True,
                                                             'old_condition': 'repair', 'old_serial': 'INJ-55120'}]})
            if day == 41:
                tire_change(d, '777D-03', U.TIRE_POSITIONS[2], 'تآكل طبيعي', 'scrap')
            if day == 97:
                old = tire_change(d, '777C-04', U.TIRE_POSITIONS[0], 'قطع / جرح', 'repair')
                if old:
                    at(d, 14, 0)
                    reps['tire'] = U.send_repair(conn, store, old['id'], {'supplier_id': sup_ids[2], 'date': d.isoformat(),
                                                                          'reason': 'معالجة القطع (فلكنة)'})
            if day == 109 and reps.get('tire'):
                at(d, 10, 0)
                U.receive_repair(conn, store, reps['tire']['id'], {'result': 'returned', 'date': d.isoformat(), 'cost': 380,
                                                                  'job_no': 'TR-551', 'invoice_no': 'TN-7781'})
            if day == 151:
                cur = one(conn, "SELECT * FROM units WHERE machine_id=? AND position=? AND status='mounted'",
                          (machines['777D-01']['id'], U.TIRE_POSITIONS[1]))
                rep = one(conn, "SELECT u.id FROM units u WHERE u.kind='tire' AND u.status='in_stock' AND u.condition='good' AND u.size='27.00R49'")
                if cur and rep:
                    ds, _ = at(d, 10, 20)
                    U.dismount(conn, store, cur['id'], {'date': ds, 'hour_meter': hm('777D-01'), 'reason': 'انفجار', 'condition': 'scrap',
                                                         'person': 'جمعة'})
                    U.mount(conn, store, rep['id'], {'machine_id': machines['777D-01']['id'], 'position': U.TIRE_POSITIONS[1],
                                                     'date': ds, 'hour_meter': hm('777D-01'), 'person': 'جمعة'})
            if day == 125:
                tire_change(d, '775B-05', U.TIRE_POSITIONS[4], 'تلف جانبي', 'scrap')

        last_get = {'992G-01': -40, 'D9R-01': 5, 'D9R-02': 12, '16M-01': 3}
        stocktake_day = days - 62
        cancelled_done = False
        prev_day = 0
        for day in range(1, days + 1):
            d = start + datetime.timedelta(days=day)
            if d.weekday() == 4:   # الجمعة عطلة
                continue
            # أحداث الأيام المحددة التي وقعت يوم جمعة تُنفَّذ في يوم العمل التالي (حتى لا تختلف البيانات التجريبية حسب تاريخ الإعداد)
            span = range(prev_day + 1, day + 1)
            prev_day = day
            for p in [p for p in pending if p[0] <= d]:
                pending.remove(p)
                receive(d, p[1], p[2], p[3], p[4])
            for code, m in machines.items():
                if m['rate']:
                    m['h'] += m['rate'] * rnd.uniform(0.75, 1.15)
            if any(x % 28 == 0 for x in span):
                tire_inspect(d)
            for code, v in vehicles.items():
                v['km'] += v['rate'] * rnd.uniform(0.6, 1.3)
                if v['km'] >= v['next']:
                    ds, ts = at(d, 9, rnd.randint(0, 40))
                    ln = [{'item_id': items[v['filter']]['id'], 'qty': 1},
                          {'item_id': items['OIL-10W40' if v['oil'] < 20 else 'DEO-15W40']['id'], 'qty': v['oil']}]
                    ln = [x for x in ln if stock([k for k, it in items.items() if it['id'] == x['item_id']][0]) >= x['qty']]
                    if ln:
                        core.create_voucher(conn, store, {'type': 'OUT', 'date': ds, 'time': ts, 'machine_id': v['id'], 'employee_id': emps[4][0],
                                                          'reason': 'صيانة دورية %d كم' % v['next'], 'hour_meter': round(v['km']), 'lines': ln})
                    v['next'] += 10000
                if v['type'] == 'بك أب' and (66 in span or 133 in span):
                    ds, ts = at(d, 11, 20)
                    if stock('TYR-26570R16') >= 2:
                        sn_seq[0] += rnd.randint(7, 90)
                        tv = core.create_voucher(conn, store, {'type': 'OUT', 'date': ds, 'time': ts, 'machine_id': v['id'], 'employee_id': emps[7][0],
                                                               'reason': 'استبدال إطارات', 'hour_meter': round(v['km']),
                                                               'lines': [{'item_id': items['TYR-26570R16']['id'], 'qty': 2, 'notes': 'الأماميان',
                                                                          'tyres': [{'serial_no': 'PU%d' % (sn_seq[0] + k), 'brand': 'Bridgestone Dueler',
                                                                                     'size': '265/70R16', 'spec': '112S'} for k in range(2)]}]})
                        # المهندس يؤكد التركيب على الموقعين الأماميين (حسب يد السائق)
                        for uid, pos in zip([r['unit_id'] for r in all_rows(conn, "SELECT unit_id FROM unit_events WHERE type='issue' AND voucher_id=? ORDER BY id", (tv['id'],))],
                                            ('أمامي يسار', 'أمامي يمين')):
                            tyreflow.fit(conn, admin, uid, {'confirm': 1, 'date': ds, 'hour_meter': round(v['km']), 'position': pos, 'depth': 9,
                                                            'reason': 'بديل لإطار مفكوك', 'replace': {'reason': 'تآكل طبيعي', 'condition': 'scrap', 'depth': 2}})
            # مواد الورشة العامة أسبوعياً
            if d.weekday() == 6:
                issue(d, 7, 45, 'WS-GEN', emps[5], [('RAG-KG', 6), ('WD40', 3), ('WELD-ROD', 4)], 'مواد استهلاكية للورشة')
            # الصيانة الدورية
            for code, m in machines.items():
                if not m['rate'] or m['h'] < m['next_pm'] or m['model'] not in PM:
                    continue
                level = m['next_pm']
                base, p500, p1000 = PM[m['model']]
                parts = list(base) + (list(p500) if level % 500 == 0 else []) + (list(p1000) if level % 1000 == 0 else [])
                tech = emps[rnd.choice([1, 4])]
                ds, _ = at(d, 7, rnd.randint(30, 50))
                wo = _no_wo({'machine_id': m['id'], 'date_open': ds, 'type': 'صيانة وقائية (PM)',
                                                  'description': 'صيانة دورية %d ساعة' % (250 if level % 500 else 500 if level % 1000 else 1000),
                                                  'technician': tech[1], 'hour_meter': round(m['h']), 'status': 'done',
                                                  'date_done': ds, 'done_notes': 'تم تغيير الزيوت والفلاتر حسب الجدول، تشحيم كامل، فحص التسريبات والسيور',
                                                  'labor_hours': 4 if level % 500 else 6, 'labor_cost': 28 if level % 500 else 42,
                                                  'downtime_hours': 5 if level % 500 else 8})
                v = issue(d, 8, rnd.randint(0, 50), code, tech, parts, 'صيانة دورية', wo['id'], m['h'])
                if v and rnd.random() < 0.07:
                    first = parts[0]
                    nd = d + datetime.timedelta(days=1)
                    if nd <= end and nd.weekday() != 4 and core.net_issued(conn, m['id'], items[first[0]]['id']) >= 1:
                        ds2, ts2 = at(nd, 9, 5)
                        core.create_voucher(conn, store, {'type': 'RET', 'date': ds2, 'time': ts2, 'machine_id': m['id'],
                                                          'employee_id': tech[0], 'notes': 'قطعة زائدة لم تُستخدم',
                                                          'lines': [{'item_id': items[first[0]]['id'], 'qty': 1}]})
                m['next_pm'] += 250
            # الأعطال
            for code, m in machines.items():
                if not m['rate'] or rnd.random() > 0.028 or m['type'] not in BREAKDOWNS:
                    continue
                desc, parts, ext = rnd.choice(BREAKDOWNS[m['type']])
                if any(p[0].startswith(('INJ', 'WP', 'ALT')) for p in parts) and rnd.random() < 0.5:
                    continue
                tech = emps[rnd.choice([1, 2, 3, 4])]
                ds, _ = at(d, rnd.randint(9, 12), rnd.randint(0, 59))
                dur = rnd.choice([0, 0, 1, 1, 2, 3])
                dd = d + datetime.timedelta(days=dur)
                done = dd <= end - datetime.timedelta(days=2)
                wo = _no_wo({
                    'machine_id': m['id'], 'date_open': ds, 'type': 'إصلاح عطل', 'description': desc, 'technician': tech[1],
                    'priority': rnd.choice(['normal', 'urgent', 'urgent', 'emergency']), 'hour_meter': round(m['h']),
                    'status': 'done' if done else rnd.choice(['in_progress', 'waiting_parts']),
                    'date_done': dd.isoformat() if done else '', 'done_notes': ('تم الإصلاح والتجربة: ' + desc) if done else '',
                    'labor_hours': rnd.choice([2, 3, 4, 6, 8]), 'labor_cost': rnd.choice([14, 21, 28, 42, 56]),
                    'external_cost': ext, 'external_desc': 'ورشة الدقة للخدمات الهيدروليكية' if ext else '',
                    'downtime_hours': rnd.choice([3, 4, 6, 10, 16, 24])})
                issue(d, rnd.randint(12, 14), rnd.randint(0, 59), code, tech, parts, 'إصلاح عطل', wo['id'], m['h'])
            # أدوات القطع الأرضية: تُصرف بسند إخراج وتُسجَّل كتركيب بعداد الآلية (يُغلق الطقم السابق تلقائياً)
            for code, every, parts, who in (('992G-01', 34, [(('1U-3352', 'V39-TY')[(day // 34) % 2], 9), ('8E-6359', 9)], 14),
                                            ('D9R-01', 38, [('9W-1529', 2), ('6Y-1937', 2), ('8T-4136', 16), ('8T-4121', 16)], 15),
                                            ('D9R-02', 41, [('9W-1529', 2), ('6Y-1937', 2), ('8T-4136', 16), ('8T-4121', 16)], 15),
                                            ('16M-01', 27, [('4T-4703', 2), ('8T-4136', 10), ('8T-4121', 10)], 16),
                                            ('DM45-01', 11, [(('BIT-SV-171', 'BIT-VR-171')[(day // 11) % 2], 1)], 12 + (day // 11) % 2),
                                            ('MD6200-01', 13, [('BIT-SV-200', 1)], 12 + (day // 13) % 2)):
                if day - last_get.get(code, -999) >= every:
                    last_get[code] = day
                    gv = issue(d, 11, rnd.randint(0, 50), code, emps[who], parts, 'استبدال أدوات قطع أرضية', None, machines[code]['h'])
                    if gv:
                        prevs = [r['id'] for r in all_rows(conn, "SELECT id FROM get_sets WHERE machine_id=? AND status='installed' AND full_set=1", (machines[code]['id'],))]
                        get_mod.install_from_voucher(conn, store, gv['id'])
                        for sid in prevs:   # البتات: الأمتار المحفورة عند الفك
                            g = one(conn, 'SELECT * FROM get_sets WHERE id=?', (sid,))
                            if g and g['kind'] == 'bit' and g['life_hours']:
                                rate = (24 if 'VR' in g['part_no'] else 29) if g['part_no'].endswith('171') else 33
                                conn.execute('UPDATE get_sets SET meters=? WHERE id=?', (round(g['life_hours'] * rate * rnd.uniform(0.85, 1.15)), sid))
                            if g and rnd.random() < 0.12:
                                conn.execute("UPDATE get_sets SET remove_reason='كسر' WHERE id=?", (sid,))
            # استبدال جزئي للأظافر بين الأطقم
            if day % 34 == 17:
                gv = issue(d, 14, 5, '992G-01', emps[14], [('1U-3352', 2), ('8E-6359', 2)], 'استبدال ظفرين مكسورين', None, machines['992G-01']['h'])
                if gv:
                    get_mod.install_from_voucher(conn, store, gv['id'])
            # إطارات (برقمها التسلسلي) وقطع مستعملة وإصلاحات
            for sd in span:
                scripted(sd, d)
            # سند صُرف بالخطأ ثم أُلغي
            if 60 in span and not cancelled_done:
                v = issue(d, 15, 10, '777D-02', emps[1], [('BAT-12V', 2)], 'استبدال')
                if v:
                    at(d, 15, 40)
                    core.cancel_voucher(conn, admin, v['id'], 'صُرف بالخطأ على آلية أخرى')
                    cancelled_done = True
            # جرد الفلاتر
            if stocktake_day in span:
                ds, _ = at(d, 16, 0)
                cid = scalar(conn, "SELECT id FROM categories WHERE name='فلاتر'")
                st = core.create_stocktake(conn, store, {'date': ds, 'category_id': cid, 'notes': 'جرد دوري لفئة الفلاتر'})
                lines = conn.execute('SELECT id, item_id, system_qty FROM stocktake_lines WHERE stocktake_id=?', (st['id'],)).fetchall()
                counts = []
                for i, l in enumerate(lines):
                    diff = {1: -1, 4: -2, 6: 1}.get(i, 0)
                    counts.append({'line_id': l[0], 'counted_qty': max(l[2] + diff, 0), 'note': 'فرق عند العد' if diff else ''})
                core.save_counts(conn, store, st['id'], counts)
                at(d, 17, 30)
                core.approve_stocktake(conn, admin, st['id'])
            if day < days - 16 or (day < days - 3 and rnd.random() < 0.3):
                plan_restock(d)

        # ---- الوضع في نهاية الفترة: أصناف تحت حد الطلب، طلبات شراء بحالات مختلفة، أوامر عمل مفتوحة
        trucks = ['777D-01', '777D-02', '777D-03', '777C-04', '775B-05']
        targets = {pn: items[pn]['min'] * r for pn, r in (('6I-2501', 0.6), ('6I-2502', 0.5), ('BRK-DISC', 0.5),
                                                              ('SNS-TEMP', 0.4), ('1R-0726', 0.5))}
        k = 0
        while any(stock(pn) > t for pn, t in targets.items()) and k < 12:
            code = trucks[k % len(trucks)]
            parts = [(pn, 2 if stock(pn) - t >= 2 else 1) for pn, t in targets.items() if stock(pn) > t]
            issue(end, 15, k * 4, code, emps[1 + k % 4], parts, 'استبدال قطع', None, machines[code]['h'])
            k += 1
        ds, _ = at(end, 16, 5)
        pr_a = core.create_pr(conn, store, {'date': ds, 'requested_by': 'حسن القطاونة', 'supplier_id': sup_ids[0], 'priority': 'urgent',
                                            'notes': 'فلاتر هواء للشاحنات — الرصيد تحت حد الطلب',
                                            'lines': [{'item_id': items['6I-2501']['id'], 'qty': 12, 'est_price': 140},
                                                      {'item_id': items['6I-2502']['id'], 'qty': 12, 'est_price': 66}]})
        at(end, 16, 20)
        core.set_pr_status(conn, admin, pr_a['id'], 'approved', 'معتمد — يُطلب من الوكيل')
        ds, _ = at(end, 16, 30)
        pr_b = core.create_pr(conn, store, {'date': ds, 'requested_by': 'م. معتصم السحيمات', 'supplier_id': sup_ids[0], 'priority': 'emergency',
                                            'machine_id': machines['777D-02']['id'], 'notes': 'ديسكات فرامل — الشاحنة متوقفة',
                                            'lines': [{'item_id': items['BRK-DISC']['id'], 'qty': 8, 'est_price': 215}]})
        at(end, 16, 35)
        core.set_pr_status(conn, admin, pr_b['id'], 'approved', 'معتمد')
        at(end, 16, 40)
        core.set_pr_status(conn, store, pr_b['id'], 'ordered', 'أُرسل للوكيل — التوريد خلال أسبوع')
        ds, _ = at(end, 16, 45)
        pr_c = core.create_pr(conn, store, {'date': ds, 'requested_by': 'حسن القطاونة', 'supplier_id': sup_ids[0],
                                            'lines': [{'item_id': items['1R-0726']['id'], 'qty': 10, 'est_price': 53}]})
        at(end, 16, 50)
        core.set_pr_status(conn, admin, pr_c['id'], 'approved', 'معتمد')
        core.set_pr_status(conn, store, pr_c['id'], 'ordered', '')
        ds, ts = at(end, 17, 10)
        core.create_voucher(conn, store, {'type': 'IN', 'date': ds, 'time': ts, 'supplier_id': sup_ids[0], 'pr_id': pr_c['id'],
                                          'invoice_no': 'INV-%d' % (inv_seq[0] + 7), 'invoice_date': ds, 'notes': 'استلام جزئي',
                                          'lines': [{'item_id': items['1R-0726']['id'], 'qty': 4, 'unit_cost': 54.2}]})
        ds, _ = at(end, 17, 20)
        _no_wo({'machine_id': machines['777D-02']['id'], 'date_open': ds, 'type': 'إصلاح عطل',
                                     'description': 'تآكل ديسكات الفرامل الأمامية — الشاحنة متوقفة', 'technician': 'إبراهيم',
                                     'priority': 'emergency', 'status': 'waiting_parts', 'hour_meter': round(machines['777D-02']['h']),
                                     'downtime_hours': 9})
        _no_wo({'machine_id': machines['992G-01']['id'], 'date_open': ds, 'type': 'إصلاح عطل',
                                     'description': 'تسريب زيت من جك الإمالة', 'technician': 'سامر الحداد', 'priority': 'urgent',
                                     'status': 'in_progress', 'hour_meter': round(machines['992G-01']['h'])})

        # الدفعات على الفواتير
        for inv in conn.execute("SELECT id, date, total FROM invoices WHERE status<>'cancelled' ORDER BY id").fetchall():
            age = (end - datetime.date.fromisoformat(inv[1])).days
            if inv[2] <= 0:
                continue
            if age > 50 or (age > 25 and rnd.random() < 0.4):
                pdate = min(datetime.date.fromisoformat(inv[1]) + datetime.timedelta(days=rnd.randint(18, 40)), end)
                ds, _ = at(pdate, 11)
                core.add_payment(conn, admin, inv[0], {'date': ds, 'amount': round(inv[2], 3), 'method': rnd.choice(['تحويل بنكي', 'شيك']),
                                                       'ref': 'PAY-%d' % (1000 + inv[0])})
            elif age > 15 and rnd.random() < 0.5:
                pdate = min(datetime.date.fromisoformat(inv[1]) + datetime.timedelta(days=12), end)
                ds, _ = at(pdate, 11)
                core.add_payment(conn, admin, inv[0], {'date': ds, 'amount': round(inv[2] * 0.5, 3), 'method': 'شيك',
                                                       'ref': 'PAY-%d' % (1000 + inv[0])})
        # طلب شراء بانتظار الاعتماد وآخر مرفوض
        yd = end - datetime.timedelta(days=1)
        ds, _ = at(yd, 12, 10)
        core.create_pr(conn, store, {'date': ds, 'requested_by': 'م. معتصم السحيمات', 'machine_id': machines['777D-03']['id'],
                                     'priority': 'urgent', 'notes': 'مطلوب لإصلاح تسريب زيت المحرك',
                                     'lines': [{'part_no': '', 'description': 'حساس ضغط زيت محرك 777D', 'qty': 2, 'est_price': 95},
                                               {'item_id': items['GSK-HEAD']['id'], 'qty': 1, 'est_price': 145}]})
        od = end - datetime.timedelta(days=40)
        ds, _ = at(od, 9, 0)
        pr = core.create_pr(conn, store, {'date': ds, 'requested_by': 'إبراهيم', 'notes': 'طقم عدد ورشة',
                                          'lines': [{'description': 'طقم مفكات عزم هيدروليكي', 'qty': 1, 'est_price': 2400}]})
        at(od, 13, 0)
        core.set_pr_status(conn, admin, pr['id'], 'rejected', 'السعر مرتفع — يُعاد الطلب بعرضي سعر')
        # تثبيت العدادات النهائية
        at(end, 7, 0)
        for code, m in machines.items():
            if m['rate']:
                conn.execute('UPDATE machines SET hour_meter=? WHERE id=?', (m['final'] if m['h'] < m['final'] else round(m['h']), m['id']))
        conn.execute("UPDATE machines SET status='متوقفة للصيانة' WHERE id=?", (machines['777C-04']['id'],))
        for code, v in vehicles.items():
            conn.execute('UPDATE machines SET hour_meter=? WHERE id=?', (max(v['final'], round(v['km'])), v['id']))
        # عهد العِدد: تُسلَّم للفنيين بسند تسليم عهدة
        dc = end - datetime.timedelta(days=20)
        while dc.weekday() == 4:
            dc += datetime.timedelta(days=1)
        ds, ts = at(dc, 8, 10)
        for who, tl_lines, why in ((0, [('TL-RING-SET', 1), ('TL-COMBO-SET', 1), ('TL-SOCK-34', 1), ('TL-SCREW-SET', 1)], 'عِدد فك وتركيب — ورشة الميكانيك'),
                                   (4, [('TL-PG-600', 1), ('TL-SOCK-12', 1), ('TL-TORQUE', 1)], 'فحص ضغط الأنظمة الهيدروليكية'),
                                   (10, [('TL-COMBO-SET', 1), ('TL-SCREW-SET', 1)], 'عِدد البناشر')):
            core.create_voucher(conn, store, {'type': 'CUS', 'date': ds, 'time': ts, 'employee_id': emps[who][0], 'reason': why,
                                              'lines': [{'item_id': items[pn]['id'], 'qty': q} for pn, q in tl_lines]})
        # الماركات والموردون لأدوات القطع (للمقارنة)
        for pn, br in (('V39-TY', 'ESCO'), ('BIT-SV-171', 'Sandvik'), ('BIT-SV-200', 'Sandvik'), ('BIT-VR-171', 'Varel')):
            conn.execute('UPDATE items SET brand=? WHERE part_no=?', (br, pn))
        for br, sup in (('ESCO', 'الشركة الفنية للأدوات التعدينية'), ('Sandvik', 'مؤسسة الحفر الحديثة'), ('Varel', 'مؤسسة الحفر الحديثة')):
            conn.execute('UPDATE get_sets SET brand=?, supplier=? WHERE item_id IN (SELECT id FROM items WHERE brand=?)', (br, sup, br))
        conn.execute("UPDATE get_sets SET supplier='الوكيل المعتمد لمعدات كاتربلر' WHERE supplier=''")
        from . import pm as pm_mod
        pm_mod.seed_demo(conn, admin, PM)    # برامج الصيانة الوقائية وعدادات وعينات زيت تجريبية
        from . import fleet as fleet_mod
        fleet_mod.seed_demo(conn, admin, rnd, end)    # تشغيل يومي بورديتين وأعطال تجريبية لبوابة الأسطول
    finally:
        core.now = real_now
    return True
