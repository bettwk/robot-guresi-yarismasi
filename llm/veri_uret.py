"""Egitim verisi uretici: kurallara dayali 'ogretmen' gurescinin TAKTIK kararlarini
(durum cumlesi -> taktik) metin olarak kaydeder. Model bu ornekleri taklit etmeyi ogrenir.

Dogrulama kumesi egitim kumesinden AYRIKTIR: egitimde gecen bir durum cumlesi dogrulamaya alinmaz.
(Ilk surumde iki kume ayni ureticiden ayrica cekiliyordu; durum uzayi kucuk oldugu icin dogrulama
satirlarinin 467/600'u egitimde aynen vardi ve olculen dogruluk yaniltici yuksekti.)
Egitim kumesi ilk surumle birebir aynidir (ayni tohum, ayni sira), egitilmis model gecerlidir.

Kullanim:  python veri_uret.py   ->  llm/train.txt ve llm/val.txt olusur
"""

import os
import random
import sys

BURASI = os.path.dirname(os.path.abspath(__file__))
sys.path.append(os.path.join(BURASI, '..', 'controllers', 'utils'))
from llm_beyin import AYIRAC, durum_metni  # noqa: E402
from taktik_kurallari import kural_taktigi  # noqa: E402


def ornek():
    tarz = random.choice(['saldirgan', 'kacak'])
    bolge = random.choice(['center', 'middle', 'edge'])
    if random.random() < 0.6:
        aci = random.gauss(0, 40)
    else:
        aci = random.uniform(-180, 180)
    aci = max(-180, min(180, aci))
    d = random.choice([random.uniform(0.1, 0.8), random.uniform(0.1, 2.5)])
    a10 = int(round(aci / 10.0)) * 10          # modelin gordugu yuvarlanmis degerlerle etiketle
    d1 = round(d, 1)
    yerde = random.random() < 0.15
    metin = durum_metni(a10, d1, tarz, bolge, yerde)
    return metin + ' ' + kural_taktigi(a10, d1, tarz, bolge, yerde) + '.'


if __name__ == '__main__':
    random.seed(42)
    egitim = [ornek() for _ in range(12000)]
    gorulen = {s.rsplit(AYIRAC, 1)[0] for s in egitim}
    dogrulama = []
    while len(dogrulama) < 600:
        s = ornek()
        if s.rsplit(AYIRAC, 1)[0] not in gorulen:      # egitimde gecen durumu dogrulamaya alma
            dogrulama.append(s)
    with open(os.path.join(BURASI, 'train.txt'), 'w') as f:
        f.write('\n'.join(egitim) + '\n')
    with open(os.path.join(BURASI, 'val.txt'), 'w') as f:
        f.write('\n'.join(dogrulama) + '\n')
    print('train.txt (%d) ve val.txt (%d, egitimle ortak durum yok) yazildi' % (len(egitim), len(dogrulama)))
