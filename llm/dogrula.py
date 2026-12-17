"""Egitilmis modeli, egitim verisinde HIC bulunmayan durumlarda olcer ve kararlarini gosterir.

Neden: llm/val.txt ilk surumde egitim verisiyle ayni ureticiden ayrica cekilmisti; durum uzayi kucuk
oldugu icin (11.100 farkli durum cumlesi) 600 dogrulama satirinin 467'si egitimde aynen vardi.
Bu betik dogrulama durumlarini egitimde gecen her durum cumlesini disarida birakarak secer.

Kullanim:  python llm/dogrula.py      ->  llm/dogrulama_sonucu.txt
"""
import collections
import math
import os
import random
import sys
import time

BURASI = os.path.dirname(os.path.abspath(__file__))
sys.path.append(os.path.join(BURASI, '..', 'controllers', 'utils'))
from llm_beyin import AYIRAC, EYLEMLER, Beyin, durum_metni, model_uyumlu_mu, modeli_hazirla  # noqa: E402
from taktik_kurallari import UZAK, YAKIN, kural_taktigi  # noqa: E402

ORNEK_SAYISI = 500
satirlar = []


def yaz(s=''):
    print(s)
    satirlar.append(s)


def deterministik_mi(d, tarz, yerde):
    """Ogretmen bu durumda rastgele mi seciyor? (kacak tarz, orta mesafe: %60 it, %40 yana kac)"""
    return not (tarz == 'kacak' and not yerde and YAKIN < d <= UZAK)


def durum_uzayi():
    """Robotun uretebilecegi butun durum cumleleri (aci 10 derece, mesafe 0.1 m adimli)."""
    for tarz in ('saldirgan', 'kacak'):
        for bolge in ('center', 'middle', 'edge'):
            for aci in range(-180, 181, 10):
                for d10 in range(1, 26):
                    for yerde in (False, True):
                        yield aci, d10 / 10.0, tarz, bolge, yerde


def olasiliklar(beyin, prompt):
    puan = beyin.puanla(prompt)
    m = max(puan)
    e = [math.exp(p - m) for p in puan]
    t = sum(e)
    return [x / t for x in e]


def main():
    egitim = set()
    with open(os.path.join(BURASI, 'train.txt')) as f:
        for s in f:
            if s.strip():
                egitim.add(s.strip().rsplit(AYIRAC, 1)[0] + AYIRAC)

    uzay = list(durum_uzayi())
    gorulmemis = [u for u in uzay if durum_metni(*u) not in egitim]
    det = [u for u in gorulmemis if deterministik_mi(u[1], u[2], u[4])]
    rastgele = [u for u in gorulmemis if not deterministik_mi(u[1], u[2], u[4])]
    rng = random.Random(2026)
    # Durum uzayinin yarisi 'rakip yerde' durumlari (egitimde %15); orneklem robotun karsilastigi
    # dagilima yakin olsun diye 400 'rakip ayakta' + 100 'rakip yerde' durumu secilir.
    ayakta = [u for u in det if not u[4]]
    yerde = [u for u in det if u[4]]
    secilen = rng.sample(ayakta, min(400, len(ayakta))) + rng.sample(yerde, min(100, len(yerde)))

    yaz('LLM DOGRULAMASI - egitimde hic gecmeyen durumlar')
    yaz('=' * 60)
    yaz('Durum uzayi: %d farkli durum cumlesi; egitim verisinde gecen: %d; hic gecmeyen: %d'
        % (len(uzay), len(egitim), len(gorulmemis)))
    yaz('Ogretmenin deterministik oldugu gorulmemis durumlardan rastgele %d tanesi secildi (tohum 2026):'
        % len(secilen))
    yaz('%d rakip ayakta + %d rakip yerde.' % (min(400, len(ayakta)), min(100, len(yerde))))
    val = [s.strip() for s in open(os.path.join(BURASI, 'val.txt')) if s.strip()]
    yaz('llm/val.txt: %d satirdan egitimde aynen gecen: %d  (ilk surumde 467/600 idi; veri_uret.py artik'
        % (len(val), sum(1 for s in val if s.rsplit(AYIRAC, 1)[0] + AYIRAC in egitim)))
    yaz('dogrulama kumesini egitimde gecen durumlari disarida birakarak uretir)')
    yaz()

    modeli_hazirla()
    if not model_uyumlu_mu():
        yaz('HATA: egitilmis model bulunamadi (models/babylm-gures).')
        return
    beyin = Beyin()

    dogru = 0
    taktik_say = collections.Counter()
    taktik_dogru = collections.Counter()
    hatalar = []
    bas = time.perf_counter()
    for u in secilen:
        prompt = durum_metni(*u)
        beklenen = kural_taktigi(u[0], u[1], u[2], u[3], u[4])
        secim = beyin.sec(prompt)
        taktik_say[beklenen] += 1
        if secim == beklenen:
            dogru += 1
            taktik_dogru[beklenen] += 1
        else:
            hatalar.append((prompt, beklenen, secim))
    sure = time.perf_counter() - bas

    yaz('SONUC: %d / %d dogru  ->  dogruluk %%%.1f   (karar basina %.0f ms)'
        % (dogru, len(secilen), 100.0 * dogru / len(secilen), 1000 * sure / len(secilen)))
    yaz()
    yaz('Taktik basina (ogretmenin secimi -> modelin isabeti):')
    for t in EYLEMLER:
        if taktik_say[t]:
            yaz('  %-12s %3d / %3d' % (t, taktik_dogru[t], taktik_say[t]))
    yaz()
    if hatalar:
        yaz('Yanlis kararlar (ilk 15):')
        for p, b, s in hatalar[:15]:
            yaz('  %s  beklenen: %-11s model: %s' % (p, b, s))
        yaz()

    # Ogretmenin rastgele oldugu durumlar: model bu rastgeleligi olasilik olarak ogrenmis mi?
    ort = [0.0] * len(EYLEMLER)
    ornek = rng.sample(rastgele, min(100, len(rastgele)))
    for u in ornek:
        for i, p in enumerate(olasiliklar(beyin, durum_metni(*u))):
            ort[i] += p / len(ornek)
    yaz('Ogretmenin rastgele sectigi durumlar (kacak tarz, 0.4-0.6 m; ogretmen: push %60, dodge left %20,')
    yaz('dodge right %%20). Modelin %d gorulmemis durumdaki ortalama olasiliklari:' % len(ornek))
    yaz('  ' + '  '.join('%s %%%.0f' % (t, 100 * p) for t, p in zip(EYLEMLER, ort) if p >= 0.01))
    yaz()

    # Modeli calisirken goster: birkac durum icin her taktigin olasiligi
    yaz('MODELIN KARARLARI - egitimde hic gecmeyen durumlar (en olasi 3 taktik; en yuksegi secilir)')
    yaz('-' * 60)
    # Her taktikten bir tane, egitimde hic gecmeyen durumlardan; artı ogretmenin rastgele oldugu bir durum
    gosterim = []
    for t in EYLEMLER:
        for u in secilen:
            if kural_taktigi(*u) == t:
                gosterim.append(u)
                break
    gosterim += ornek[:2]
    for u in gosterim:
        prompt = durum_metni(*u)
        p = olasiliklar(beyin, prompt)
        sira = sorted(zip(EYLEMLER, p), key=lambda x: -x[1])
        yaz(prompt)
        yaz('    -> ' + ', '.join('%s %%%.1f' % (t, 100 * q) for t, q in sira[:3])
            + ('   | ogretmen: %s' % kural_taktigi(*u) if deterministik_mi(u[1], u[2], u[4])
               else '   | ogretmen: rastgele (push %60, dodge %40)'))
    with open(os.path.join(BURASI, 'dogrulama_sonucu.txt'), 'w', encoding='utf-8') as f:
        f.write('\n'.join(satirlar) + '\n')
    print('\nllm/dogrulama_sonucu.txt yazildi.')


if __name__ == '__main__':
    main()
