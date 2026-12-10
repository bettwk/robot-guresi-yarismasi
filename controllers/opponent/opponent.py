"""MAVI guresci (opponent) - sadece kendi bilgisayarindaki deneme maclari icin.

Asil kod controllers/utils/guresci.py dosyasinda; iki robot ayni kodu kullanir,
sadece asagidaki ayarlar farklidir.
"""

import sys
sys.path.append('..')
from utils.guresci import Guresci  # noqa: E402

# ======================= AYARLAR =======================
LLM_KULLAN = True             # True: taktikleri egitilmis BabyLM secer | False: sadece kurallar
TARZ = 'kacak'                # 'saldirgan': ustune gider | 'kacak': yandan dolanir, yakinda yana kacar
RAKIP_DEF = 'WRESTLER_RED'    # rakibin sahne agacindaki DEF adi (KONUM modu)
RAKIP_RENGI = 'kirmizi'       # rakibin rengi (KAMERA modu)
# =======================================================

Guresci(RAKIP_DEF, RAKIP_RENGI, TARZ, LLM_KULLAN).run()
