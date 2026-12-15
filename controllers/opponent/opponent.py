"""MAVI guresci (opponent) - sadece kendi bilgisayarindaki deneme maclari icin.

Robotun beyni bir LLM'dir: BabyLM (GPT-2 mimarisi, ~98M parametre) gures taktikleri uzerine
ince ayar yapilarak egitildi (llm/ klasoru). Her 0.5 sn'de robotun durumu Ingilizce bir cumleye
cevrilir, LLM 7 taktikten birini secer (charge, flank left/right, push, dodge left/right, go center),
yuruyus kontrolcusu (GaitManager) bu taktigi adim adim uygular.
  - LLM kodu       : controllers/utils/llm_beyin.py
  - Robot kodu     : controllers/utils/guresci.py (iki robot ayni kodu kullanir)
  - Egitilmis model: models/babylm-gures (yoksa GitHub Releases'ten otomatik indirilir)
Asagidaki ayarlar iki robot arasinda farkli olan tek kisimdir.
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
