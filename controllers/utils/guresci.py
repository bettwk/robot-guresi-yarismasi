"""Taktik tabanli guresci.

Katmanlar:
  1) Refleksler (her adim): dusunce kalk, ring kenarina gelince ortaya don.
  2) Strateji (her 0.5 sn): LLM (BabyLM) ya da kurallar bir TAKTIK secer:
     charge, flank left/right, push, dodge left/right, go center.
  3) Hareket (her adim): Cyberbotics'in yuruyus kontrolcusu (GaitManager) taktigi uygular;
     robot yururken her adimda rakibe yeniden nisan alir ve denge refleksleriyle yurur.

Iki modda calisir (otomatik secilir):
  KONUM modu : robotun 'supervisor' alani TRUE ise rakibin ve kendi yerini simulasyondan bilir
               (sadece kendi bilgisayarindaki gosterim/deneme maclari icin).
  KAMERA modu: supervisor degilse (yarisma sunucusunda da boyle) rakibi kamerayla arar.
"""

import json
import math
import os
import random
import sys
import time as zaman
from collections import deque

import numpy as np
from controller import Supervisor

from .motion_library import MotionLibrary
from .taktik_kurallari import kural_taktigi, YAKIN
from .llm_beyin import durum_metni, ring_bolgesi, model_uyumlu_mu, modeli_hazirla

try:
    from .gait_manager import GaitManager
    GAIT_HATASI = None
except Exception as hata:          # ahrs / scipy kurulu degilse
    GaitManager = None
    GAIT_HATASI = hata


class Guresci(Supervisor):
    KARAR_ARALIGI = 0.5        # sn: taktik bu siklikla yeniden secilir
    MIN_YARICAP = 0.25         # m: yururken en keskin donus (v4: 0.15 m'lik keskin kavislerde sirtustu dusme)
    DONUS_ADIM_AZALTMA = 0.6   # keskin donerken adim boyu bu oranda kisalir
    KENAR_M = 0.80             # KONUM: max(|x|,|y|) bunu asarsa ve disari bakiyorsa ortaya don
    KENAR_KAMERA = 0.25        # KAMERA: alt kamerada ring disi orani bunu asarsa ortaya don
    YAKIN_BOYUT = 0.03         # KAMERA: rakibin goruntudeki boyutu bundan buyukse 'yakin'
    DENGELENME_SN = 1.0        # kalktiktan sonra dengelenme suresi (once 0.4 sn hareketsiz, sonra yerinde adim)
    DIK_ESIK = 7.5             # KAMERA modu: |acc_z| bundan buyukse DIK (egim < ~40 derece)
    DUSUK_ESIK = 5.5           # KAMERA modu: |acc_z| bundan kucukse DUSMUS (egim > ~55 derece)
    DIK_COS = 0.77             # KONUM modu: govde ekseninin dikeyle acisinin kosinusu; ustu dik (< ~40 derece)
    DUSUK_COS = 0.57           # KONUM modu: alti dusmus (> ~55 derece)
    YAKIN_ADIM = 0.6           # rakibe yakinken adim boyu (1.0 = tam adim): itisirken daha dengeli
    KESIF_NOKTALARI = [(0.6, 0.6), (0.6, -0.6), (-0.6, 0.6), (-0.6, -0.6),
                       (0.0, 0.65), (0.0, -0.65), (0.65, 0.0), (-0.65, 0.0)]

    def __init__(self, rakip_def, rakip_rengi, tarz, llm_kullan=True):
        super().__init__()
        self.rakip_def = rakip_def
        self.rakip_rengi = rakip_rengi
        self.tarz = tarz
        self.time_step = int(self.getBasicTimeStep())
        self.library = MotionLibrary()
        self.current = None

        if GaitManager is None:
            print('HATA: yuruyus kontrolcusu yuklenemedi:', GAIT_HATASI)
            print('Cozum: komut satirinda  python -m pip install ahrs scipy  calistir (ya da egit_baslat.bat).')
            sys.exit(1)
        self.gait = GaitManager(self, self.time_step)

        # Dusme algilama
        self.acc = self.getDevice('accelerometer')
        self.acc.enable(self.time_step)
        # KAMERA modu dusme algilama: ivme 0.4 sn ortalanir. Rakip testi olcumu: 0.1 sn'lik ortalamada
        # tam hizla yuruyen robotun yana salinimi 'yan dusme' saniliyor, gereksiz kalkma hareketi
        # robotu gercekten deviriyordu (Alice ve Bob maclarinda 1.25. saniyede).
        self.acc_x = deque(maxlen=40)
        self.acc_y = deque(maxlen=40)
        self.acc_z = deque(maxlen=40)
        self.yerde = False               # su an dusmus kabul ediliyor muyuz (histerezis icin)
        self.toparlanma_sayaci = 0       # ust uste 'yari kalkmis -> toparlan' denemesi
        self.sirt_deneme = 0             # ust uste basarisiz sirtustu kalkma denemesi
        self.geri_cekil = False          # yerdeki rakip cok yakin: ona bakarak geri geri uzaklas
        self.donus_orani = 0.0           # son yuruyus komutundaki donus keskinligi (0..1)
        self.yan_deneme = 0

        # Kollar
        self.r_shoulder = self.getDevice('RShoulderRoll')
        self.l_shoulder = self.getDevice('LShoulderRoll')
        self.r_pitch = self.getDevice('RShoulderPitch')
        self.l_pitch = self.getDevice('LShoulderPitch')
        self.kol_modu = None

        # Kameralar (KAMERA modu)
        self.cam = self.getDevice('CameraTop')
        self.cam.enable(self.time_step)
        self.cam_w, self.cam_h = self.cam.getWidth(), self.cam.getHeight()
        self.adim = max(1, self.cam_w // 160)
        self.cam_alt = self.getDevice('CameraBottom')
        self.cam_alt.enable(self.time_step)
        self.alt_w, self.alt_h = self.cam_alt.getWidth(), self.cam_alt.getHeight()
        self.alt_adim = max(1, self.alt_w // 80)

        # KONUM modu mumkun mu? (robotun supervisor alani TRUE olmali)
        self.ben = self.getSelf()
        self.rakip_node = self.getFromDef(rakip_def) if self.ben is not None else None
        self.konum_modu = self.rakip_node is not None
        if not self.konum_modu:
            # Robot supervisor degilken getSelf() bos olmayan ama gecersiz bir dugum donduruyor
            # (yonelim NaN). Rakip-test olcumunde bu, ayaktaki robotu 'dusmus' sandirip yere atiyordu.
            self.ben = None

        # LLM beyni (BabyLM). Yuklenemezse robot kurallarla oynar.
        self.beyin = None
        self.senkron = self.getSynchronization()   # False: resmi yarisma dunyasi (simulasyon beklemez)
        self.llm_is = None                         # arka planda dusunulen durum: (cumle, gelecek)
        self.beyin_yukleniyor = False
        self.llm_hazir_bildir = False
        if os.environ.get('GURES_BEYIN', '').upper() == 'KURAL':
            llm_kullan = False           # karsilastirma testi: ayni maclar LLM'siz (LLM_KULLAN=False ile ayni)
        if llm_kullan:
            # Rakip testi olcumu: modeli ikinci bir is parcacigindan yuklemek (torch import) Windows'ta
            # kontrolcuyu 6 macin 5'inde kilitledi. Model her zaman ana akista, mac basinda yuklenir.
            self.beyni_yukle()

        # Durum
        self.taktik = 'charge'
        self.son_karar = -10.0
        self.son_log = -10.0
        self.son_yon = 1               # rakibi en son hangi tarafta gorduk (KAMERA): -1 sol, +1 sag
        self.merkeze_kadar = 0.0       # bu zamana kadar 'go center' refleksi aktif
        self.son_gorulme = -10.0
        self.son_boyut = 0.0
        self.kenar_sayac = 0
        self.kamera = (None, 0.0, 0.0)  # (konum, boyut, kenar)
        random.seed()

        # Olay kaydi (logs/ klasoru): dusme, kalkma suresi, kenar, taktik dagilimi, LLM suresi
        kok = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..')
        self.mac_id = os.environ.get('MAC_ID', 'manuel_' + zaman.strftime('%Y%m%d_%H%M%S'))
        self.log_dosyasi = os.path.join(kok, 'logs', 'mac_%s.jsonl' % self.mac_id)
        self.isim = self.getName()
        self.dusme_zamani = None
        self.dusme_bilgisi = None
        self.taktik_sureleri = {}
        self.llm_sureleri = []
        self.son_ozet = 0.0
        self.son_aci_mesafe = (None, None)
        self.dengelenme_bitis = 0.0     # kalktiktan sonra bu zamana kadar yerinde adimla
        self.adim_boyu = None
        self.kutu_min = None            # kendi gezdigimiz alan (alan puani icin)
        self.kutu_max = None
        self.kesif_hedef = None
        self.kesif_secim_zamani = -10.0
        self.rakip_kafa = None
        if self.rakip_node is not None:
            try:
                self.rakip_kafa = self.rakip_node.getFromProtoDef('HEAD_SLOT')
            except Exception:
                self.rakip_kafa = None

    # ================= motion dosyalari (sadece kalkarken) =================
    def stop_motion(self):
        if self.current is not None:
            self.current.stop()
            self.current = None

    def wait(self, seconds):
        end = self.getTime() + seconds
        while self.getTime() < end:
            if self.step(self.time_step) == -1:
                sys.exit(0)
            self.update_acc()
            self.denge_sensorunu_guncelle()

    def denge_sensorunu_guncelle(self):
        """Yuruyus kontrolcusunun egim tahmini robot yerdeyken de guncel kalmali; yoksa robot
        kalkinca kendini hala yatiyor sanip bacaklarini sert savurur ve yeniden duser."""
        try:
            self.gait.gait_generator.pose_estimator.update_pose_estimation()
        except Exception:
            pass

    def denge_sensorunu_sifirla(self):
        """Robot ayakta oldugu kesinken egim tahminini 'dik' durumuna sifirla (birikmis hatayi sil)."""
        try:
            self.gait.gait_generator.pose_estimator.Q = np.array([1.0, 0.0, 0.0, 0.0])
        except Exception:
            pass

    def play_to_end(self, name):
        self.stop_motion()
        motion = self.library.get(name)
        motion.setTime(0)
        motion.play()
        self.wait(motion.getDuration() / 1000.0)
        motion.stop()

    # ================= dusme algilama ve kalkma =================
    def update_acc(self):
        x, y, z = self.acc.getValues()
        self.acc_x.append(x)
        self.acc_y.append(y)
        self.acc_z.append(z)

    def egim(self):
        n = len(self.acc_x)
        return sum(self.acc_x) / n, sum(self.acc_y) / n, sum(self.acc_z) / n

    def govde_ekseni(self):
        """KONUM modu: simulasyondan govdenin gercek yonu.
        (dikey, ileri, yan) = govdenin z, x, y eksenlerinin dunyada yukari bakan bilesenleri."""
        R = self.ben.getOrientation()
        return R[8], R[6], R[7]

    def fall_state(self):
        if self.ben is not None:
            # KONUM modu: govdenin yonunu dogrudan simulasyondan oku (ivmeolcer tahmini gerekmez)
            dikey, ileri, yan = self.govde_ekseni()
            if self.yerde:
                if dikey > self.DIK_COS:
                    return None
            elif dikey > self.DUSUK_COS:
                return None
            if abs(ileri) >= abs(yan):
                return 'back' if ileri > 0 else 'front'
            return 'side_right' if yan > 0 else 'side_left'
        return self.fall_state_ivme()

    def fall_state_ivme(self):
        """Dusme durumu. Yercekimi robotun dikey ekseninde (z) ise robot diktir.
        v3 olcumu: sadece x/y'ye bakmak, robot capraz yattiginda (x ve y ikisi de 7'nin altinda)
        'ayakta' yanilgisina yol aciyordu. Artik z ekseni ve histerezis kullaniliyor:
        dusmus kabul edilen robot ancak gercekten dik olunca (egim < ~30 derece) 'kalkti' sayilir."""
        if len(self.acc_x) < self.acc_x.maxlen:
            return None
        x, y, z = self.egim()
        if self.yerde:
            if abs(z) > self.DIK_ESIK:
                return None
        elif abs(z) > self.DUSUK_ESIK:
            # Rakip testi olcumu: hizli yururken x/y ivmesi anlik 7'yi asiyor ve dik duran robot
            # 'dusmus' saniliyordu. Dusme sadece gercek egimle (yercekimi dikeyden ~55 derece sapinca)
            # algilanir; KONUM modundaki olcutle ayni.
            return None
        if abs(x) >= abs(y):
            return 'front' if x < 0 else 'back'
        return 'side_right' if y < 0 else 'side_left'

    def yere_oturdu_mu(self):
        """Robot yere tam yatti mi? (dusus surerken kalkma hareketine baslamak bosa gider)"""
        if self.ben is not None:
            return self.govde_ekseni()[0] < 0.35
        return abs(self.egim()[2]) < 3.5

    def get_up(self, state):
        self.kol_modu = None
        # v5 olcumu: dusus egim ~55 derecedeyken algilaniyor; kalkma hareketi robot daha yere
        # varmadan basliyor ve cogu zaman bosa gidip ikinci deneme gerekiyordu (5 sn kayip).
        # Once robotun yere yerlesmesini bekle (en fazla 1 sn), sonra yonu yeniden belirle.
        bas = self.getTime()
        while self.getTime() - bas < 1.0 and not self.yere_oturdu_mu():
            self.wait(0.05)
        yeni = self.fall_state()
        if yeni is None:
            return
        state = yeni
        if self.ben is not None:
            yari_kalkmis = self.govde_ekseni()[0] > self.DUSUK_COS
        else:
            yari_kalkmis = abs(self.egim()[2]) > self.DUSUK_ESIK
        if yari_kalkmis and self.toparlanma_sayaci < 2:
            # Yari kalkmis/egik: bastan kalkma hareketi yerine bacaklari toparla (en fazla 2 kez ust uste)
            self.toparlanma_sayaci += 1
            self.kalkma_kaydi('toparlan', state)
            self.play_to_end('Stand')
            self.wait(0.3)
            return
        self.toparlanma_sayaci = 0
        if state == 'back':
            self.sirt_deneme += 1
        yuvarlan = state == 'back' and self.sirt_deneme % 3 == 0
        self.kalkma_kaydi('sirttan_yuvarlan' if yuvarlan else 'kalkma_hareketi', state)
        if state == 'front':
            # v6 olcumu: yuzustu kalkma ilk denemede hep basarisiz. Kollar onde (yatay) oldugu icin
            # robot dusunce kollarinin ustune 'sinav pozisyonunda' kaliyor ve hareket bu pozdan calismiyor.
            # Once kollari govdenin yanina indir, robot yere duz yatsin, sonra kalk.
            self.l_pitch.setPosition(1.5)
            self.r_pitch.setPosition(1.5)
            self.l_shoulder.setPosition(0.1)
            self.r_shoulder.setPosition(-0.1)
            self.wait(0.6)
            self.play_to_end('GetUpFront')     # hareket zaten ayakta durma pozunda bitiyor
            self.wait(0.4)                      # oturmasini bekle, sonra dikligi yeniden olc
        elif state == 'back':
            if yuvarlan:
                # Sirtustu kalkma ust uste basarisiz: yana yuvarlanip baska bir yoldan dene
                self.l_pitch.setPosition(-1.2)
                self.r_pitch.setPosition(-1.2)
                self.l_shoulder.setPosition(1.3)
                self.wait(1.2)
            else:
                self.play_to_end('GetUpBack')
                self.wait(0.4)
        else:
            # Yan yattiysa yuzustu/sirtustu donmek icin her denemede farkli bir yol dener
            self.yan_deneme += 1
            secenek = self.yan_deneme % 4
            alttaki_omuz, alttaki_deger = (self.r_shoulder, -1.3) if state == 'side_right' else (self.l_shoulder, 1.3)
            ustteki_omuz, ustteki_deger = (self.l_shoulder, 1.3) if state == 'side_right' else (self.r_shoulder, -1.3)
            if secenek == 1:                   # alttaki kolla yere bastirip yuvarlan
                alttaki_omuz.setPosition(alttaki_deger)
                self.wait(1.2)
            elif secenek == 2:                 # kalkma hareketi (kollari ve bacaklari oynatarak yuvarlar)
                self.play_to_end('GetUpFront')
            elif secenek == 3:                 # ustteki kolu one savurup yuzustu devril
                ustteki_omuz.setPosition(0.0)
                self.l_pitch.setPosition(-1.2)
                self.r_pitch.setPosition(-1.2)
                alttaki_omuz.setPosition(alttaki_deger)
                self.wait(1.2)
            else:                              # diger omuzla dene
                ustteki_omuz.setPosition(ustteki_deger)
                self.wait(1.2)

    # ================= algilama: KONUM modu =================
    def _yon(self, hedef):
        """Hedef noktaya gore (aci_derece, mesafe). Aci > 0: hedef solda."""
        p = self.ben.getPosition()
        R = self.ben.getOrientation()
        yaw = math.atan2(R[3], R[0])
        aci = math.atan2(hedef[1] - p[1], hedef[0] - p[0]) - yaw
        aci = (aci + math.pi) % (2 * math.pi) - math.pi
        return math.degrees(aci), math.hypot(hedef[0] - p[0], hedef[1] - p[1])

    # ================= algilama: KAMERA modu =================
    def rakip_pikseli_mi(self, r, g, b):
        if self.rakip_rengi == 'mavi':
            return b > 90 and b > r + 50 and b > g + 25
        return r > 110 and r > g + 60 and r > b + 50

    def rakibi_bul(self):
        """(konum, boyut): konum -1 (solda) .. +1 (sagda). Gorunmuyorsa (None, 0)."""
        img = self.cam.getImage()
        if not img:
            return None, 0.0
        w, h, a = self.cam_w, self.cam_h, self.adim
        sutunlar = []
        for x in range(0, w, a):
            say = 0
            for y in range(0, h, a):
                i = 4 * (y * w + x)
                if self.rakip_pikseli_mi(img[i + 2], img[i + 1], img[i]):
                    say += 1
            sutunlar.append(say)
        taban = sorted(sutunlar)[len(sutunlar) // 2]   # ring seridi gibi genis bantlari ele
        fazla = [max(0, s - taban - 1) for s in sutunlar]
        toplam = sum(fazla)
        if toplam < 2:
            return None, 0.0
        merkez = sum(i * f for i, f in enumerate(fazla)) / toplam
        konum = 2.0 * merkez / max(1, len(fazla) - 1) - 1.0
        return konum, toplam / (len(fazla) * len(range(0, h, a)))

    def kenar_orani(self):
        """Alt kameranin ust yarisinda ring disi (kahve parke / kirmizi serit) orani."""
        img = self.cam_alt.getImage()
        if not img:
            return 0.0
        w, h, a = self.alt_w, self.alt_h, self.alt_adim
        tehlike = toplam = 0
        for y in range(0, h // 2, a):
            for x in range(0, w, a):
                i = 4 * (y * w + x)
                b, g, r = img[i], img[i + 1], img[i + 2]
                toplam += 1
                if (50 < r < 170 and g < 0.75 * r and b < 0.65 * r) or (r > 140 and g < 0.45 * r and b < 0.45 * r):
                    tehlike += 1
        return tehlike / toplam if toplam else 0.0

    # ================= hareket =================
    def kollari_ayarla(self, mod):
        if mod == self.kol_modu:
            return
        self.kol_modu = mod
        # Yuruyus kontrolcusu kollar onde/yatay (0) iken dengelenecek sekilde ayarli. Kollari asagi
        # indirmek agirlik merkezini geri kaydirip robotu sirtustu devirir (v2 olcumunde gorulen hata).
        self.l_pitch.setPosition(0.0)
        self.r_pitch.setPosition(0.0)
        self.l_shoulder.setPosition(0.0)
        self.r_shoulder.setPosition(0.0)

    def adim_boyunu_ayarla(self, oran):
        oran = max(0.0, min(1.0, oran))
        if self.adim_boyu is None or abs(oran - self.adim_boyu) > 0.02:
            self.adim_boyu = oran
            self.gait.gait_generator.set_step_amplitude(oran)

    def yerinde_don(self, yon):
        """yon > 0: sola, < 0: saga don."""
        self.donus_orani = 1.0
        self.gait.command_to_motors(desired_radius=-0.05 if yon > 0 else 0.05, heading_angle=0)

    def yuru(self, hedef_aci, heading=0.0):
        """Yururken hedef aciya dogru kavis ciz. hedef_aci > 0: hedef solda (derece)."""
        hedef_aci = (hedef_aci + 180) % 360 - 180
        if abs(hedef_aci) > 60 and heading == 0.0:
            self.yerinde_don(1 if hedef_aci > 0 else -1)
            return
        n = max(-1.0, min(1.0, -hedef_aci / 60.0))   # + : saga donmesi gerek
        yaricap = None if abs(n) < 0.03 else self.MIN_YARICAP / n
        self.donus_orani = abs(n)
        if self.adim_boyu is not None and self.adim_boyu > 0:
            # keskin kavislerde adimi kisalt (v4 olcumu: tam adimla keskin donuste sirtustu dusme)
            self.gait.gait_generator.set_step_amplitude(self.adim_boyu * (1.0 - self.DONUS_ADIM_AZALTMA * abs(n)))
        self.gait.command_to_motors(desired_radius=yaricap, heading_angle=heading)

    def uygula(self, taktik, aci, mesafe, merkez_aci, kesif_aci=None):
        self.kollari_ayarla('notr')
        t = self.getTime()
        if t < self.dengelenme_bitis:
            # Kalktiktan hemen sonra: once 0.4 sn hareketsiz dur, sonra yerinde adimlayarak dengeyi bul
            if t < self.dengelenme_bitis - self.DENGELENME_SN + 0.4:
                return
            self.adim_boyunu_ayarla(0.0)
            self.gait.command_to_motors(desired_radius=None, heading_angle=0)
            return
        hedef_adim = self.YAKIN_ADIM if mesafe < 0.5 else 1.0
        rampa = 0.3 + (t - self.dengelenme_bitis) / 1.0       # dengelenmeden sonra 1 sn'de tam adima cik
        self.adim_boyunu_ayarla(min(hedef_adim, rampa))
        ofset = 35.0 * max(0.0, min(1.0, (mesafe - 0.3) / 0.7))
        if taktik == 'explore':
            if self.geri_cekil:
                # v5/v6 olcumu: yerdeki rakibin yanindan donup gecerken ona takilip dusme.
                # Rakibe bakarak, donmeden, kisa adimlarla geri geri uzaklas.
                self.adim_boyunu_ayarla(min(self.adim_boyu or 0.5, 0.5))
                self.yuru(aci, heading=math.pi)
            else:
                self.yuru(kesif_aci if kesif_aci is not None else (merkez_aci or 0.0))
        elif taktik in ('charge', 'push'):
            self.yuru(aci)
        elif taktik == 'flank left':
            self.yuru(aci + ofset)
        elif taktik == 'flank right':
            self.yuru(aci - ofset)
        elif taktik == 'dodge left':
            self.yuru(aci, heading=math.pi / 2)
        elif taktik == 'dodge right':
            self.yuru(aci, heading=-math.pi / 2)
        elif taktik == 'go center':
            if merkez_aci is not None:
                self.yuru(merkez_aci)
            elif self.getTime() < self.merkeze_kadar - 0.8:
                self.yerinde_don(1)            # KAMERA: once arkani don...
            else:
                self.yuru(0)                   # ...sonra ileri yuru
        else:  # 'search'
            self.yerinde_don(-1 if self.son_yon > 0 else 1)

    # ================= strateji =================
    def beyni_yukle(self):
        try:
            modeli_hazirla()                     # bilgisayarda yoksa GitHub Release'ten indir
            if not model_uyumlu_mu():
                print('LLM modeli bulunamadi ya da bu taktiklerle egitilmemis. Simdilik kurallarla oynuyorum.')
                print('(Modeli kendin uretmek icin: llm\\egit_baslat.bat)')
                return
            from .llm_beyin import Beyin
            beyin = Beyin()
            if not self.senkron:
                # Senkron olmayan dunyada model arka planda dusunur, robot bu sirada yurumeye devam eder.
                from concurrent.futures import ThreadPoolExecutor
                self.llm_havuz = ThreadPoolExecutor(max_workers=1)
            beyin.puanla(durum_metni(0.0, 1.0, self.tarz, 'middle'))   # ilk hesap: gecikmeli yuklemeleri simdi yap
            self.beyin = beyin
            print('LLM beyni yuklendi (BabyLM)')
            if self.beyin_yukleniyor:
                self.llm_hazir_bildir = True     # olay kaydini ana dongu yazar (Webots API'si tek is parcacikli)
        except Exception as hata:
            print('LLM yuklenemedi, kurallarla devam ediyorum:', hata)
        finally:
            self.beyin_yukleniyor = False

    def taktik_sec(self, aci, mesafe, bolge, gorunur, rakip_yerde=False):
        if self.llm_hazir_bildir:
            self.llm_hazir_bildir = False
            self.olay('llm_hazir')
        if not gorunur:
            return 'search', 'ARAMA'
        if self.beyin is not None:
            metin = durum_metni(aci, mesafe, self.tarz, bolge, rakip_yerde)
            ornekle = self.tarz == 'kacak'
            if self.senkron:
                return self.beyin.sec(metin, ornekle), 'LLM'
            return self.llm_arka_plan(metin, ornekle), 'LLM'
        return kural_taktigi(aci, mesafe, self.tarz, bolge, rakip_yerde), 'KURAL'

    def llm_arka_plan(self, metin, ornekle):
        """Senkron olmayan dunyada (resmi yarisma dunyasi) LLM'i bloklamadan kullan. Yeni bir durum
        arka planda puanlanirken robot son taktigine devam eder; puan gelince o karara gecer.
        Daha once gorulmus durumlar onbellekten aninda cevaplanir."""
        hazir = None
        if self.llm_is is not None and self.llm_is[1].done():
            eski, gelecek = self.llm_is
            self.llm_is = None
            if gelecek.exception() is not None:
                print('LLM hatasi, kurallarla devam:', gelecek.exception())
                self.beyin = None
                return self.taktik
            hazir = eski
        if self.beyin.onbellekte_mi(metin):
            return self.beyin.sec(metin, ornekle)
        if self.llm_is is None:
            self.llm_is = (metin, self.llm_havuz.submit(self.beyin.puanla, metin))
        return self.beyin.sec(hazir, ornekle) if hazir is not None else self.taktik

    # ================= alan puani (kesif) =================
    def kutuyu_guncelle(self, p):
        if abs(p[0]) >= 1 or abs(p[1]) >= 1:
            return
        if self.kutu_min is None:
            self.kutu_min, self.kutu_max = [p[0], p[1]], [p[0], p[1]]
        for j in range(2):
            self.kutu_min[j] = min(self.kutu_min[j], p[j])
            self.kutu_max[j] = max(self.kutu_max[j], p[j])

    def kesif_hedefi_sec(self, p, rakip_p):
        """Gezilen alani en cok buyutecek, rakipten uzak ve yakin bir kose/kenar noktasi sec."""
        mevcut = math.hypot(self.kutu_max[0] - self.kutu_min[0], self.kutu_max[1] - self.kutu_min[1])
        en_iyi, en_iyi_skor = None, -1e9
        for c in self.KESIF_NOKTALARI:
            dx = max(self.kutu_max[0], c[0]) - min(self.kutu_min[0], c[0])
            dy = max(self.kutu_max[1], c[1]) - min(self.kutu_min[1], c[1])
            kazanc = math.hypot(dx, dy) - mevcut
            risk = 3.0 * max(0.0, 0.5 - math.hypot(c[0] - rakip_p[0], c[1] - rakip_p[1]))
            yol = 0.2 * math.hypot(c[0] - p[0], c[1] - p[1])
            skor = kazanc - risk - yol
            if skor > en_iyi_skor:
                en_iyi, en_iyi_skor = c, skor
        return en_iyi

    def log(self, kaynak, aci, mesafe, bolge, taktik):
        t = self.getTime()
        if t - self.son_log < 1.0:
            return
        self.son_log = t
        if aci is None:
            print('[%s] rakip gorunmuyor | ring: %s -> %s' % (kaynak, bolge, taktik))
        else:
            print('[%s] rakip %+.0f derece, %.2f m | ring: %s -> %s' % (kaynak, aci, mesafe, bolge, taktik))

    # ================= olay kaydi =================
    def olay(self, tur, **veri):
        veri.update(olay=tur, robot=self.isim, t=round(self.getTime(), 2), mac=self.mac_id)
        try:
            os.makedirs(os.path.dirname(self.log_dosyasi), exist_ok=True)
            with open(self.log_dosyasi, 'a', encoding='utf-8') as f:
                f.write(json.dumps(veri, ensure_ascii=False) + '\n')
        except OSError:
            pass

    def kalkma_kaydi(self, yontem, state):
        x, y, z = self.egim() if self.acc_x else (0, 0, 0)
        veri = dict(yontem=yontem, tip=state, ivme=[round(x, 1), round(y, 1), round(z, 1)])
        if self.ben is not None:
            veri['govde'] = [round(v, 2) for v in self.govde_ekseni()]
        self.olay('kalkma_denemesi', **veri)

    def ozet_yaz(self):
        llm_ms = round(1000 * sum(self.llm_sureleri) / len(self.llm_sureleri), 1) if self.llm_sureleri else None
        ek = {}
        if self.beyin is not None:
            ek = dict(llm_hesaplama=self.beyin.hesaplama, llm_onbellek=self.beyin.isabet,
                      llm_farkli_durum=len(self.beyin.onbellek))
        self.olay('ozet', taktik_sn={k: round(v, 1) for k, v in self.taktik_sureleri.items()}, llm_ms=llm_ms, **ek)
        self.taktik_sureleri = {}
        self.llm_sureleri = []

    # ================= ana dongu =================
    def run(self):
        print('BASLADI | mod:', 'KONUM' if self.konum_modu else 'KAMERA', '| tarz:', self.tarz,
              '| beyin:', 'LLM' if self.beyin is not None else ('LLM yukleniyor' if self.beyin_yukleniyor else 'KURAL'),
              '| senkron:', self.senkron)
        self.olay('basla', mod='KONUM' if self.konum_modu else 'KAMERA', tarz=self.tarz,
                  beyin='LLM' if self.beyin is not None else ('LLM yukleniyor' if self.beyin_yukleniyor else 'KURAL'),
                  senkron=self.senkron)
        sayac = 0
        while self.step(self.time_step) != -1:
            # 1) Refleks: dustuysek kalk
            self.update_acc()
            state = self.fall_state()
            if state is not None:
                self.yerde = True
                print('Dustum (' + state + '), kalkiyorum...')
                if self.dusme_zamani is None:
                    self.dusme_zamani = self.getTime()
                    aci0, mesafe0 = self.son_aci_mesafe
                    self.olay('dusme', tip=state, taktik=self.taktik, adim=self.adim_boyu,
                              donus=round(self.donus_orani, 2),
                              rakip_aci=None if aci0 is None else round(aci0),
                              rakip_mesafe=None if mesafe0 is None else round(mesafe0, 2))
                self.get_up(state)
                continue
            self.yan_deneme = 0
            self.yerde = False
            self.toparlanma_sayaci = 0
            self.sirt_deneme = 0
            if self.dusme_zamani is not None:
                self.olay('kalkti', sure=round(self.getTime() - self.dusme_zamani, 1))
                self.dusme_zamani = None
                self.denge_sensorunu_sifirla()
                self.dengelenme_bitis = self.getTime() + self.DENGELENME_SN
                self.kol_modu = None

            t = self.getTime()
            self.gait.update_theta()          # yuruyus kontrolcusu her adimda guncellenmeli
            if t < 0.5:
                continue

            # 2) Algila
            merkez_aci = None
            kesif_aci = None
            rakip_yerde = False
            self.geri_cekil = False
            if self.konum_modu:
                rakip_p = self.rakip_node.getPosition()
                aci, mesafe = self._yon(rakip_p)
                merkez_aci, _ = self._yon((0.0, 0.0))
                p = self.ben.getPosition()
                self.kutuyu_guncelle(p)
                if self.rakip_kafa is not None:
                    rakip_yerde = self.rakip_kafa.getPosition()[2] < 0.45     # hakemin nakavt olcutu
                if rakip_yerde and self.kutu_min is not None:
                    if (self.kesif_hedef is None or t - self.kesif_secim_zamani > 3.0 or
                            math.hypot(p[0] - self.kesif_hedef[0], p[1] - self.kesif_hedef[1]) < 0.15):
                        self.kesif_hedef = self.kesif_hedefi_sec(p, rakip_p)
                        self.kesif_secim_zamani = t
                    kesif_aci, _ = self._yon(self.kesif_hedef)
                    self.geri_cekil = mesafe < 0.55
                m = max(abs(p[0]), abs(p[1]))
                bolge = ring_bolgesi(m)
                gorunur = True
                if m > self.KENAR_M and abs(merkez_aci) > 60 and t >= self.merkeze_kadar:
                    print('KENAR! ortaya donuyorum')
                    self.olay('kenar', m=round(m, 2))
                    self.merkeze_kadar = t + 1.5
            else:
                sayac += 1
                if sayac % 4 == 1:
                    konum, boyut = self.rakibi_bul()
                    self.kamera = (konum, boyut, self.kenar_orani())
                konum, boyut, kenar = self.kamera
                if konum is not None:
                    self.son_gorulme, self.son_boyut = t, boyut
                    self.son_yon = -1 if konum < 0 else 1
                    aci = -konum * 30.0                               # kamera yatay gorus acisi ~60 derece
                    mesafe = max(0.1, min(3.0, 0.45 * math.sqrt(self.YAKIN_BOYUT / max(boyut, 1e-4))))
                    gorunur = True
                elif t - self.son_gorulme < 2.0 and self.son_boyut >= self.YAKIN_BOYUT:
                    aci, mesafe, gorunur = 0.0, 0.3, True             # cok yakindayken kamera kacirir: hala onumuzde
                else:
                    aci, mesafe, gorunur = None, 9.9, False
                bolge = 'edge' if kenar > 0.10 else 'middle'
                if sayac % 4 == 1:                                    # yanlis alarm olmasin: ust uste 2 olcum
                    self.kenar_sayac = self.kenar_sayac + 1 if kenar > self.KENAR_KAMERA else 0
                if self.kenar_sayac >= 2 and t >= self.merkeze_kadar and mesafe > YAKIN:
                    print('KENAR! (%.2f) ortaya donuyorum' % kenar)
                    self.olay('kenar', oran=round(kenar, 2))
                    self.merkeze_kadar = t + 2.5
                    self.kenar_sayac = 0

            # 3) Strateji: taktigi belli araliklarla yeniden sec
            self.son_aci_mesafe = (aci, mesafe)
            if t - self.son_karar >= self.KARAR_ARALIGI:
                self.son_karar = t
                bas = zaman.perf_counter()
                onceki = self.taktik
                self.taktik, kaynak = self.taktik_sec(aci, mesafe, bolge, gorunur, rakip_yerde)
                if self.taktik != onceki:
                    self.olay('karar', taktik=self.taktik, kaynak=kaynak, bolge=bolge, rakip_yerde=rakip_yerde,
                              aci=None if aci is None else round(aci), mesafe=round(mesafe, 2))
                if kaynak == 'LLM':
                    self.llm_sureleri.append(zaman.perf_counter() - bas)
                self.log(kaynak, aci, mesafe, bolge, self.taktik)

            # 4) Hareket: refleks taktigi ezer
            taktik = 'go center' if t < self.merkeze_kadar else self.taktik
            self.taktik_sureleri[taktik] = self.taktik_sureleri.get(taktik, 0.0) + self.time_step / 1000.0
            if t - self.son_ozet >= 10.0:
                self.son_ozet = t
                self.ozet_yaz()
            self.uygula(taktik, aci if aci is not None else 0.0, mesafe, merkez_aci, kesif_aci)
