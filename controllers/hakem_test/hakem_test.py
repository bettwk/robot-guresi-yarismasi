"""Test hakemi: resmi hakemle (controllers/referee/referee.py) AYNI kurallarla maci yonetir,
ama sonucu logs/ klasorune kaydeder ve mac bitince simulasyonu kapatir.
Sadece otomatik mac serileri (mac_testi.bat) icin kullanilir; yarismada resmi hakem calisir.

Kurallar (resmi hakemden):
  - Mac 3 dakika surer.
  - Basi 0.45 m'nin altinda (dusmus) ya da ring disinda olan ve basi rakibinden alcakta olan robotun
    nakavt sayaci isler; basi tekrar 0.45 m'nin ustune cikinca sifirlanir. 10 sn dolarsa nakavt.
  - Nakavt yoksa ring icinde gezilen alanin kosegeni (coverage) buyuk olan kazanir (esitlikte mavi).

Ortam degiskenleri (test_araclari/*.ps1 ayarlar):
  MAC_ID     : kayit dosyasinin adi (logs/mac_<MAC_ID>.jsonl)
  RAKIP      : mavi robotun kontrolcusu (orn. rakip_fatima), sadece kayda yazilir
  TEST_MODU  : kirmizinin algilama modu (KONUM / KAMERA), sadece kayda yazilir
  TOHUM      : doluysa baslangic kaymasi MAC_ID yerine bununla uretilir (ayni maci baska ayarla tekrar oynamak icin)
  KAYIT      : doluysa maci tarayicida izlenebilir 3B animasyon olarak docs/<KAYIT>.html dosyasina kaydeder

Testlerin istatistiksel olarak anlamli olmasi icin (fizik motoru deterministik oldugundan ayni
baslangic hep ayni maci uretir) robotlarin baslangic konumu +-5 cm, yonu +-10 derece rastgele kaydirilir.
"""

import json
import math
import os
import random
import time as zaman

from controller import Supervisor

KOK = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..')
LOG_KLASORU = os.path.join(KOK, 'logs')
MAC_ID = os.environ.get('MAC_ID', 'manuel_' + zaman.strftime('%Y%m%d_%H%M%S'))
SURE_MS = 3 * 60 * 1000
KAYIT = os.environ.get('KAYIT', '').strip()


def kaydet(veri):
    os.makedirs(LOG_KLASORU, exist_ok=True)
    veri['mac'] = MAC_ID
    with open(os.path.join(LOG_KLASORU, 'mac_%s.jsonl' % MAC_ID), 'a', encoding='utf-8') as f:
        f.write(json.dumps(veri, ensure_ascii=False) + '\n')


class HakemTest(Supervisor):
    def run(self):
        ts = int(self.getBasicTimeStep())
        rng = random.Random(os.environ.get('TOHUM') or MAC_ID)   # TOHUM: ayni baslangici baska seride tekrarla
        kayma = {}
        for d in ('WRESTLER_RED', 'WRESTLER_BLUE'):
            robot = self.getFromDef(d)
            tf, rf = robot.getField('translation'), robot.getField('rotation')
            t0, r0 = tf.getSFVec3f(), rf.getSFRotation()
            yaw = r0[3] if r0[2] >= 0 else -r0[3]
            dx, dy, da = rng.uniform(-0.05, 0.05), rng.uniform(-0.05, 0.05), rng.uniform(-0.17, 0.17)
            tf.setSFVec3f([t0[0] + dx, t0[1] + dy, t0[2]])
            rf.setSFRotation([0, 0, 1, yaw + da])
            kayma[d] = [round(dx, 3), round(dy, 3), round(math.degrees(da), 1)]
        self.step(ts)
        kafa = [self.getFromDef('WRESTLER_RED').getFromProtoDef('HEAD_SLOT'),
                self.getFromDef('WRESTLER_BLUE').getFromProtoDef('HEAD_SLOT')]
        mn = [list(k.getPosition()) for k in kafa]
        mx = [list(k.getPosition()) for k in kafa]
        coverage = [0.0, 0.0]
        ko = [0, 0]
        en_uzun_ko = [0, 0]
        ring_disi_ms = [0, 0]
        t = 0
        kayit_yolu = None
        if KAYIT:
            os.makedirs(os.path.join(KOK, 'docs'), exist_ok=True)
            kayit_yolu = os.path.abspath(os.path.join(KOK, 'docs', KAYIT + '.html'))
            if not self.animationStartRecording(kayit_yolu):
                print('Animasyon kaydi baslatilamadi:', kayit_yolu)
                kayit_yolu = None
        kaydet({'olay': 'hakem_basla', 'baslangic_kaymasi': kayma, 'rakip': os.environ.get('RAKIP', 'opponent'),
                'mod': os.environ.get('TEST_MODU', ''), 'kayit': kayit_yolu,
                'tohum': os.environ.get('TOHUM') or MAC_ID})
        while True:
            for i in range(2):
                p = kafa[i].getPosition()
                diger_z = kafa[1 - i].getPosition()[2]
                if abs(p[0]) < 1 and abs(p[1]) < 1:
                    kare = 0.0
                    for j in range(2):
                        if p[j] < mn[i][j]:
                            mn[i][j] = p[j]
                        elif p[j] > mx[i][j]:
                            mx[i][j] = p[j]
                        kare += (mx[i][j] - mn[i][j]) ** 2
                    coverage[i] = math.sqrt(kare)
                else:
                    ring_disi_ms[i] += ts
                if p[2] < diger_z and (p[2] < 0.45 or abs(p[0]) > 1 or abs(p[1]) > 1 or p[2] > 1.05):
                    ko[i] += ts
                elif p[2] > 0.45:
                    ko[i] = 0
                en_uzun_ko[i] = max(en_uzun_ko[i], ko[i])
            if t % 1000 == 0:
                kaydet({'olay': 'durum', 't': t / 1000,
                        'kirmizi': [round(v, 3) for v in kafa[0].getPosition()],
                        'mavi': [round(v, 3) for v in kafa[1].getPosition()],
                        'ko': list(ko), 'coverage': [round(c, 3) for c in coverage]})
            if self.step(ts) == -1 or t > SURE_MS or ko[0] > 10000 or ko[1] > 10000:
                break
            t += ts

        if ko[0] > 10000 and ko[0] > ko[1]:
            kazanan, neden = 'mavi', 'nakavt'
        elif ko[1] > 10000 and ko[1] > ko[0]:
            kazanan, neden = 'kirmizi', 'nakavt'
        else:
            neden = 'alan'
            kazanan = 'kirmizi' if coverage[0] > coverage[1] else 'mavi'
        sonuc = {'olay': 'sonuc', 'kazanan': kazanan, 'neden': neden, 'sure_sn': round(t / 1000, 1),
                 'coverage': [round(c, 3) for c in coverage],
                 'en_uzun_yerde_kalma_sn': [round(k / 1000, 1) for k in en_uzun_ko],
                 'ring_disi_sn': [round(r / 1000, 1) for r in ring_disi_ms]}
        kaydet(sonuc)
        print('SONUC:', sonuc)
        if kayit_yolu:
            self.animationStopRecording()
            for _ in range(5):            # dosyalarin yazilmasi icin birkac adim bekle
                self.step(ts)
            # Webots sayfaya mutlak dosya yollari yaziyor; GitHub Pages'te calismasi icin goreli yap
            try:
                with open(kayit_yolu, encoding='utf-8') as f:
                    sayfa = f.read()
                sayfa = sayfa.replace(os.path.dirname(kayit_yolu) + os.sep, '')
                with open(kayit_yolu, 'w', encoding='utf-8') as f:
                    f.write(sayfa)
            except OSError as hata:
                print('Animasyon sayfasi duzenlenemedi:', hata)
        self.simulationQuit(0)


HakemTest().run()
