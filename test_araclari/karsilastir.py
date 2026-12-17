"""Kendi iki robotumuzun test serilerini (v2, v3, ...) tek tabloda karsilastirir.

Kullanim:  python test_araclari/karsilastir.py
Girdi   :  logs/mac_<etiket>_<tarih>_<NN>.jsonl  (hakem_test ve robotlarin olay kayitlari)
           logs/ozet_<seri>.txt                  (analiz.py ciktisi; yanlis kalkti / tekrar dusme sayilari)
Cikti   :  ekrana ve logs/karsilastirma.txt dosyasina tablo
"""
import collections
import glob
import json
import os
import re

KLASOR = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'logs')


def seri_adi(yol):
    # mac_v7_1217_1728_03.jsonl -> v7_1217_1728
    return os.path.basename(yol)[4:].rsplit('_', 1)[0]


def ozetten_say(seri, etiket):
    yol = os.path.join(KLASOR, 'ozet_%s.txt' % seri)
    if not os.path.exists(yol):
        return None
    metin = open(yol, encoding='utf-8', errors='ignore').read()
    sayilar = [int(x) for x in re.findall(re.escape(etiket) + r'\s*:\s*(\d+)', metin)]
    return sum(sayilar)


def main():
    seriler = collections.OrderedDict()
    for yol in sorted(glob.glob(os.path.join(KLASOR, 'mac_*.jsonl'))):
        if os.path.basename(yol).startswith(('mac_rakip-', 'mac_kayit_')):
            continue              # hazir rakip maclari rakip_analiz.py ile ayri ozetlenir
        seriler.setdefault(seri_adi(yol), []).append(yol)

    satirlar = []
    for seri, dosyalar in seriler.items():
        sureler, kazananlar = [], collections.Counter()
        dusme = kalkti = 0
        kalkma_sureleri = []
        tip_d, tip_k = collections.Counter(), collections.Counter()
        for yol in dosyalar:
            olaylar = [json.loads(s) for s in open(yol, encoding='utf-8') if s.strip()]
            sonuc = [o for o in olaylar if o.get('olay') == 'sonuc']
            if not sonuc:
                continue                      # yarim kalmis mac
            sureler.append(sonuc[0]['sure_sn'])
            kazananlar[sonuc[0]['kazanan']] += 1
            for robot in ('participant', 'opponent'):
                acik = None
                for o in olaylar:
                    if o.get('robot') != robot:
                        continue
                    if o['olay'] == 'dusme':
                        dusme += 1
                        tip_d[o['tip']] += 1
                        acik = o
                    elif o['olay'] == 'kalkti' and acik:
                        kalkti += 1
                        tip_k[acik['tip']] += 1
                        kalkma_sureleri.append(o['sure'])
                        acik = None
        if not sureler:
            continue
        dakika = sum(sureler) / 60.0
        hayalet = ozetten_say(seri, 'yanlis "kalkti" tespiti')
        tekrar = ozetten_say(seri, 'kalkinca 2 sn icinde tekrar dusme')
        satirlar.append(dict(
            seri=seri, mac=len(sureler),
            sure=sum(sureler) / len(sureler),
            dusme_dk=dusme / dakika / 2,
            kalkma=100.0 * kalkti / max(dusme, 1),
            ort_kalkma=sum(kalkma_sureleri) / max(len(kalkma_sureleri), 1),
            hayalet='-' if hayalet is None else hayalet,
            tekrar='-' if tekrar is None else tekrar,
            sonuc='K %d - M %d' % (kazananlar['kirmizi'], kazananlar['mavi']),
            tipler=', '.join('%s %d/%d' % (t, tip_k[t], tip_d[t]) for t in sorted(tip_d)),
        ))

    baslik = '%-14s %4s %8s %9s %8s %8s %8s %8s  %-10s %s' % (
        'seri', 'mac', 'sure_sn', 'dusme/dk', 'kalkma%', 'kalk_sn', 'hayalet', 'tekrar', 'kazanan', 'tip: kalkti/dusme')
    cikti = [baslik, '-' * len(baslik)]
    for s in satirlar:
        cikti.append('%-14s %4d %8.0f %9.2f %8.0f %8.1f %8s %8s  %-10s %s' % (
            s['seri'], s['mac'], s['sure'], s['dusme_dk'], s['kalkma'], s['ort_kalkma'],
            s['hayalet'], s['tekrar'], s['sonuc'], s['tipler']))
    cikti += ['',
              'sure_sn  : ortalama mac suresi (mac nakavtla erken bitebilir, en fazla 180 sn)',
              'dusme/dk : robot basina dakikadaki dusme sayisi',
              'kalkma%  : dusmelerin kacinda robot kendi basina ayaga kalkti (mac sonu dusmeleri dahil)',
              'kalk_sn  : basarili kalkislarin ortalama suresi',
              'hayalet  : kafa hala yerdeyken "kalktim" sanma (iki robot toplami)',
              'tekrar   : kalktiktan sonra 2 sn icinde yeniden dusme (iki robot toplami)']
    metin = '\n'.join(cikti)
    print(metin)
    with open(os.path.join(KLASOR, 'karsilastirma.txt'), 'w', encoding='utf-8') as f:
        f.write(metin + '\n')


if __name__ == '__main__':
    main()
