"""KIRMIZI guresci (participant).

Asil kod controllers/utils/guresci.py dosyasinda; iki robot ayni kodu kullanir,
sadece asagidaki ayarlar farklidir.
"""

import sys
sys.path.append('..')
from utils.guresci import Guresci  # noqa: E402

# ======================= AYARLAR =======================
LLM_KULLAN = True             # True: taktikleri egitilmis BabyLM secer | False: sadece kurallar
TARZ = 'saldirgan'            # 'saldirgan': ustune gider | 'kacak': yandan dolanir, yakinda yana kacar
RAKIP_DEF = 'WRESTLER_BLUE'   # rakibin sahne agacindaki DEF adi (KONUM modu)
RAKIP_RENGI = 'mavi'          # rakibin rengi (KAMERA modu)
# =======================================================

Guresci(RAKIP_DEF, RAKIP_RENGI, TARZ, LLM_KULLAN).run()
