"""Kurallara dayali 'ogretmen' gurescinin taktik secimi.

Hem LLM yokken robotu yonetir, hem de LLM'in egitim verisini uretir
(model bu kararlari taklit etmeyi ogrenir).
"""

import random

UZAK = 0.6        # metre: bundan uzaksa yaklasma taktikleri
YAKIN = 0.35      # metre: bundan yakinsa her zaman it
KACMA_OLASILIGI = 0.4


def kural_taktigi(aci, mesafe, tarz, bolge, rakip_yerde=False):
    """aci > 0: rakip solda (derece). tarz: 'saldirgan' | 'kacak'. bolge: center | middle | edge.
    rakip_yerde: rakip dusmus (nakavt sayaci isliyor)."""
    # Rakip yerdeyken ustune gitmek bizi de dusurebilir; nakavt sayaci zaten isliyor.
    # Bu sirada ringde gezip alan puanini buyut (nakavt olmazsa kazanani alan puani belirler).
    if rakip_yerde:
        return 'explore'
    # Ring kenarindaysak ve rakip uzaktaysa once ortaya don
    if bolge == 'edge' and mesafe > UZAK:
        return 'go center'
    if mesafe > UZAK:
        if tarz == 'saldirgan':
            return 'charge'
        # kacak: rakibin yanina kavis cizerek gir (rakip hangi taraftaysa o yonden dolan)
        return 'flank left' if aci >= 0 else 'flank right'
    if mesafe > YAKIN and tarz == 'kacak' and random.random() < KACMA_OLASILIGI:
        return random.choice(['dodge left', 'dodge right'])
    return 'push'
