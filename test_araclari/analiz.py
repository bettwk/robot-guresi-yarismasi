"""Mac serisi analizi: logs/ klasorundeki mac kayitlarindan ozet tablo uretir.

Kullanim:  python analiz.py [etiket]
  etiket verilirse sadece 'mac_<etiket>_*.jsonl' dosyalari okunur (orn. v2, v3).
Cikti ekrana ve logs/ozet_<etiket>.txt dosyasina yazilir.
"""

import glob
import json
import os
import sys
from collections import Counter, defaultdict

KOK = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
LOGS = os.path.join(KOK, 'logs')
ROBOT = {'participant': 'kirmizi', 'opponent': 'mavi'}


def oku(yol):
    satirlar = []
    with open(yol, encoding='utf-8') as f:
        for s in f:
            s = s.strip()
            if s:
                try:
                    satirlar.append(json.loads(s))
                except json.JSONDecodeError:
                    pass
    return satirlar


def main():
    etiket = sys.argv[1] if len(sys.argv) > 1 else ''
    desen = 'mac_%s_*.jsonl' % etiket if etiket else 'mac_*.jsonl'
    dosyalar = sorted(glob.glob(os.path.join(LOGS, desen)))
    maclar = []
    for d in dosyalar:
        olaylar = oku(d)
        sonuc = next((o for o in olaylar if o.get('olay') == 'sonuc'), None)
        if sonuc is None:
            continue  # yarim kalmis mac
        maclar.append((os.path.basename(d), olaylar, sonuc))

    satir = []
    yaz = satir.append
    yaz('MAC SERISI OZETI  (etiket: %s)  -  tamamlanan mac: %d' % (etiket or 'hepsi', len(maclar)))
    if not maclar:
        yaz('Tamamlanmis mac bulunamadi.')
        print('\n'.join(satir))
        return

    kazanma = Counter((s['kazanan'], s['neden']) for _, _, s in maclar)
    yaz('')
    yaz('Sonuclar: ' + ', '.join('%s %s ile: %d' % (k, n, c) for (k, n), c in sorted(kazanma.items())))
    yaz('')
    yaz('%-4s %-26s %-9s %-7s %-6s %-6s %-7s %-9s %-7s %-6s' % (
        '#', 'mac', 'kazanan', 'neden', 'cov_K', 'cov_M', 'yerde_K', 'yerde_M', 'disK', 'disM'))
    for i, (ad, _, s) in enumerate(maclar, 1):
        yaz('%-4d %-26s %-9s %-7s %-6.2f %-6.2f %-7.1f %-9.1f %-7.1f %-6.1f' % (
            i, ad.replace('.jsonl', '')[-26:], s['kazanan'], s['neden'], s['coverage'][0], s['coverage'][1],
            s['en_uzun_yerde_kalma_sn'][0], s['en_uzun_yerde_kalma_sn'][1],
            s['ring_disi_sn'][0], s['ring_disi_sn'][1]))

    for robot, renk in ROBOT.items():
        dusme = []
        kalkma = []
        kalkamadi = 0
        kenar = []
        dusme_tipi = Counter()
        dusme_taktik = Counter()
        taktik = Counter()
        llm = []
        hayalet = 0          # 'kalkti' denmis ama hakeme gore kafa hala yerde
        tekrar = 0           # kalktiktan sonra 2 sn icinde yeniden dusme
        anahtar = 'kirmizi' if robot == 'participant' else 'mavi'
        for _, olaylar, _ in maclar:
            durum = {round(o['t']): o for o in olaylar if o.get('olay') == 'durum'}
            sira = [o for o in olaylar if o.get('robot') == robot and o['olay'] in ('dusme', 'kalkti')]
            for i, o in enumerate(sira):
                if o['olay'] != 'kalkti':
                    continue
                d = durum.get(round(o['t'] + 0.5))
                if d is not None and d[anahtar][2] < 0.4:
                    hayalet += 1
                if i + 1 < len(sira) and sira[i + 1]['olay'] == 'dusme' and sira[i + 1]['t'] - o['t'] < 2.0:
                    tekrar += 1
            o_r = [o for o in olaylar if o.get('robot') == robot]
            d = [o for o in o_r if o['olay'] == 'dusme']
            k = [o for o in o_r if o['olay'] == 'kalkti']
            dusme.append(len(d))
            kalkma += [o['sure'] for o in k]
            kalkamadi += max(0, len(d) - len(k))
            kenar.append(sum(1 for o in o_r if o['olay'] == 'kenar'))
            dusme_tipi.update(o['tip'] for o in d)
            dusme_taktik.update(o.get('taktik') for o in d)
            for o in o_r:
                if o['olay'] == 'ozet':
                    taktik.update(o.get('taktik_sn', {}))
                    if o.get('llm_ms') is not None:
                        llm.append(o['llm_ms'])
        n = len(maclar)
        top_t = sum(taktik.values()) or 1
        yaz('')
        yaz('--- %s (%s) ---' % (renk.upper(), robot))
        yaz('  mac basina dusme       : %.1f  (toplam %d)' % (sum(dusme) / n, sum(dusme)))
        yaz('  ortalama kalkma suresi : %s sn  (en uzun %s sn)' % (
            '%.1f' % (sum(kalkma) / len(kalkma)) if kalkma else '-', '%.1f' % max(kalkma) if kalkma else '-'))
        yaz('  hic kalkamadigi dusme  : %d' % kalkamadi)
        yaz('  yanlis "kalkti" tespiti: %d   (kafa hala yerdeyken)' % hayalet)
        yaz('  kalkinca 2 sn icinde tekrar dusme: %d' % tekrar)
        yaz('  mac basina kenar kacisi: %.1f' % (sum(kenar) / n))
        yaz('  dusme tipleri          : %s' % dict(dusme_tipi))
        yaz('  dusmeden onceki taktik : %s' % dict(dusme_taktik))
        yaz('  taktik dagilimi (%%)    : %s' % ', '.join(
            '%s %.0f' % (k, 100 * v / top_t) for k, v in taktik.most_common()))
        if llm:
            yaz('  LLM karar suresi       : %.0f ms ortalama' % (sum(llm) / len(llm)))

    metin = '\n'.join(satir)
    print(metin)
    os.makedirs(LOGS, exist_ok=True)
    with open(os.path.join(LOGS, 'ozet_%s.txt' % (etiket or 'hepsi')), 'w', encoding='utf-8') as f:
        f.write(metin + '\n')


if __name__ == '__main__':
    main()
