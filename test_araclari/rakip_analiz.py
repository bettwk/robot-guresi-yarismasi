"""Hazir rakiplere karsi test serisinin ozeti (rakip_testi.bat sonunda calisir).

Kullanim:  python test_araclari/rakip_analiz.py [damga ...]
           damga verilmezse logs/ altindaki butun rakip maclari ozetlenir; birden fazla damga verilebilir.
Cikti   :  ekrana ve logs/rakip_ozet[_damga].txt dosyasina tablo
"""
import collections
import glob
import json
import os
import sys

KLASOR = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'logs')
SIRA = ['alice', 'bob', 'charlie', 'david', 'eve', 'fatima']


def oku(yol):
    return [json.loads(s) for s in open(yol, encoding='utf-8') if s.strip()]


def main():
    damgalar = sys.argv[1:]
    damga = ' + '.join(damgalar)
    desenler = ['mac_rakip-*_%s_*.jsonl' % d for d in damgalar] or ['mac_rakip-*.jsonl']
    gruplar = collections.defaultdict(list)
    for desen in desenler:
        for yol in sorted(glob.glob(os.path.join(KLASOR, desen))):
            ad = os.path.basename(yol)[len('mac_rakip-'):]          # konum-fatima_1217_1900_01.jsonl
            mod, rakip = ad.split('_')[0].split('-', 1)
            gruplar[(mod.replace('\u0131', 'i').upper(), rakip)].append(yol)

    satirlar = []
    toplam = collections.Counter()
    for (mod, rakip), dosyalar in sorted(gruplar.items(), key=lambda x: (['KONUM', 'KAMERA', 'RESMI'].index(x[0][0]) if x[0][0] in ('KONUM', 'KAMERA', 'RESMI') else 9, SIRA.index(x[0][1]) if x[0][1] in SIRA else 99)):
        mac = kazandi = nakavt = alan = 0
        sureler, dusme, kalkti, kalkma_sn = [], 0, 0, []
        arama_sn = toplam_sn = 0.0
        llm_hesap = llm_onbellek = 0
        for yol in dosyalar:
            olaylar = oku(yol)
            sonuc = [o for o in olaylar if o.get('olay') == 'sonuc']
            if not sonuc:
                continue
            s = sonuc[-1]
            mac += 1
            sureler.append(s['sure_sn'])
            if s['kazanan'] == 'kirmizi':
                kazandi += 1
                if s['neden'] == 'nakavt':
                    nakavt += 1
                else:
                    alan += 1
            biz = [o for o in olaylar if o.get('robot') == 'participant']
            acik = False
            for o in biz:
                if o['olay'] == 'dusme':
                    dusme += 1
                    acik = True
                elif o['olay'] == 'kalkti' and acik:
                    kalkti += 1
                    kalkma_sn.append(o['sure'])
                    acik = False
                elif o['olay'] == 'ozet':
                    for taktik, sn in o.get('taktik_sn', {}).items():
                        toplam_sn += sn
                        if taktik == 'search':
                            arama_sn += sn
            ozetler = [o for o in biz if o['olay'] == 'ozet' and 'llm_hesaplama' in o]
            if ozetler:
                llm_hesap += ozetler[-1]['llm_hesaplama']
                llm_onbellek += ozetler[-1]['llm_onbellek']
        if not mac:
            continue
        toplam[mod, 'mac'] += mac
        toplam[mod, 'kazandi'] += kazandi
        satirlar.append('%-7s %-8s %3d   %d/%d  (nakavt %d, alan %d)   %5.0f   %4d   %5s   %5s   %4.0f%%   %s' % (
            mod, rakip, mac, kazandi, mac, nakavt, alan, sum(sureler) / mac, dusme,
            '%d/%d' % (kalkti, dusme), '%.1f' % (sum(kalkma_sn) / len(kalkma_sn)) if kalkma_sn else '-',
            100 * arama_sn / toplam_sn if toplam_sn else 0,
            '%%%d' % round(100 * llm_onbellek / (llm_onbellek + llm_hesap)) if llm_hesap + llm_onbellek else '-'))

    baslik = '%-7s %-8s %3s   %-26s %5s   %4s   %5s   %5s   %5s   %s' % (
        'mod', 'rakip', 'mac', 'kazandik', 'sn', 'dus', 'kalk', 'kalk_sn', 'arama', 'llm_onbellek')
    cikti = ['HAZIR RAKIPLERE KARSI (biz kirmizi, LLM)' + ('  seri: ' + damga if damga else ''), '',
             baslik, '-' * len(baslik)] + satirlar + ['']
    for mod in ('KONUM', 'KAMERA', 'RESMI'):
        if toplam[mod, 'mac']:
            cikti.append('%s toplam: %d/%d mac kazanildi' % (mod, toplam[mod, 'kazandi'], toplam[mod, 'mac']))
    cikti += ['',
              'sn          : ortalama mac suresi',
              'dus / kalk  : bizim robotun dusme sayisi / kendi basina kalktigi dusme',
              'arama       : rakibi goremeyip aradigi surenin orani',
              'llm_onbellek: LLM kararlarinin onbellekten (yeniden hesaplamadan) gelen orani']
    metin = '\n'.join(cikti)
    print(metin)
    ad = 'rakip_ozet_%s.txt' % '_ve_'.join(damgalar) if damgalar else 'rakip_ozet.txt'
    with open(os.path.join(KLASOR, ad), 'w', encoding='utf-8') as f:
        f.write(metin + '\n')


if __name__ == '__main__':
    main()
