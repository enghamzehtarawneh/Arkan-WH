# -*- coding: utf-8 -*-
"""إنشاء مفتاح توقيع جديد للمبرمج (عند الحاجة لتغيير المفتاح).

    python new_key.py new-release.key
ثم ضع المفتاح العام المطبوع في app/guard.py (PUBLIC_KEY) ووقّع ذلك الإصدار بالمفتاح القديم مرة أخيرة،
فتقبله الأجهزة المثبتة، وبعدها وقّع كل الإصدارات بالمفتاح الجديد."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'ArkanWarehouse'))
from app import ed25519  # noqa

if len(sys.argv) != 2 or os.path.exists(sys.argv[1]):
    print(__doc__)
    sys.exit(2)
sk = os.urandom(32)
with open(sys.argv[1], 'w', encoding='ascii') as f:
    f.write(sk.hex() + '\n')
print('PUBLIC_KEY =', ed25519.public_key(sk).hex())
