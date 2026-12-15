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

import math
import random
import sys
from collections import deque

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
    MIN_YARICAP = 0.15         # m: en keskin donus (daha kucugu 'yerinde don' olur)
    KENAR_M = 0.80             # KONUM: max(|x|,|y|) bunu asarsa ve disari bakiyorsa ortaya don
    KENAR_KAMERA = 0.25        # KAMERA: alt kamerada ring disi orani bunu asarsa ortaya don
    YAKIN_BOYUT = 0.03         # KAMERA: rakibin goruntudeki boyutu bundan buyukse 'yakin'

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
        self.acc_x = deque(maxlen=10)
        self.acc_y = deque(maxlen=10)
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

        # LLM beyni (BabyLM). Yuklenemezse robot kurallarla oynar.
        self.beyin = None
        if llm_kullan:
            modeli_hazirla()                     # bilgisayarda yoksa GitHub Release'ten indir
            if not model_uyumlu_mu():
                print('LLM modeli bulunamadi ya da bu taktiklerle egitilmemis. Simdilik kurallarla oynuyorum.')
                print('(Modeli kendin uretmek icin: llm\\egit_baslat.bat)')
            else:
                try:
                    from .llm_beyin import Beyin
                    self.beyin = Beyin()
                    print('LLM beyni yuklendi (BabyLM)')
                except Exception as hata:
                    print('LLM yuklenemedi, kurallarla devam ediyorum:', hata)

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

    def play_to_end(self, name):
        self.stop_motion()
        motion = self.library.get(name)
        motion.setTime(0)
        motion.play()
        self.wait(motion.getDuration() / 1000.0)
        motion.stop()

    # ================= dusme algilama ve kalkma =================
    def update_acc(self):
        x, y, _ = self.acc.getValues()
        self.acc_x.append(x)
        self.acc_y.append(y)

    def fall_state(self):
        if len(self.acc_x) < self.acc_x.maxlen:
            return None
        x = sum(self.acc_x) / len(self.acc_x)
        y = sum(self.acc_y) / len(self.acc_y)
        if x < -7:
            return 'front'
        if x > 7:
            return 'back'
        if y < -7:
            return 'side_right'
        if y > 7:
            return 'side_left'
        return None

    def get_up(self, state):
        self.kol_modu = None
        if state == 'front':
            self.play_to_end('GetUpFront')
            self.play_to_end('Stand')
        elif state == 'back':
            self.play_to_end('GetUpBack')
            self.play_to_end('Stand')
        else:
            # Yan yattiysa her denemede farkli bir yol: omuzla it -> kalkma hareketi -> diger omuz
            self.yan_deneme += 1
            secenek = self.yan_deneme % 3
            if secenek == 1:
                if state == 'side_right':
                    self.r_shoulder.setPosition(-1.3)
                else:
                    self.l_shoulder.setPosition(1.3)
                self.wait(1.5)
            elif secenek == 2:
                self.play_to_end('GetUpFront')
            else:
                if state == 'side_right':
                    self.l_shoulder.setPosition(1.3)
                else:
                    self.r_shoulder.setPosition(-1.3)
                self.wait(1.5)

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
        pitch = 0.45 if mod == 'it' else 1.3      # 'it': kollar onde
        self.l_pitch.setPosition(pitch)
        self.r_pitch.setPosition(pitch)
        self.l_shoulder.setPosition(0.15)
        self.r_shoulder.setPosition(-0.15)

    def yerinde_don(self, yon):
        """yon > 0: sola, < 0: saga don."""
        self.gait.command_to_motors(desired_radius=-0.05 if yon > 0 else 0.05, heading_angle=0)

    def yuru(self, hedef_aci, heading=0.0):
        """Yururken hedef aciya dogru kavis ciz. hedef_aci > 0: hedef solda (derece)."""
        hedef_aci = (hedef_aci + 180) % 360 - 180
        if abs(hedef_aci) > 60 and heading == 0.0:
            self.yerinde_don(1 if hedef_aci > 0 else -1)
            return
        n = max(-1.0, min(1.0, -hedef_aci / 60.0))   # + : saga donmesi gerek
        yaricap = None if abs(n) < 0.03 else self.MIN_YARICAP / n
        self.gait.command_to_motors(desired_radius=yaricap, heading_angle=heading)

    def uygula(self, taktik, aci, mesafe, merkez_aci):
        self.kollari_ayarla('it' if (taktik == 'push' or mesafe < YAKIN) else 'normal')
        ofset = 35.0 * max(0.0, min(1.0, (mesafe - 0.3) / 0.7))
        if taktik in ('charge', 'push'):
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
    def taktik_sec(self, aci, mesafe, bolge, gorunur):
        if not gorunur:
            return 'search', 'ARAMA'
        if self.beyin is not None:
            metin = durum_metni(aci, mesafe, self.tarz, bolge)
            return self.beyin.sec(metin, ornekle=(self.tarz == 'kacak')), 'LLM'
        return kural_taktigi(aci, mesafe, self.tarz, bolge), 'KURAL'

    def log(self, kaynak, aci, mesafe, bolge, taktik):
        t = self.getTime()
        if t - self.son_log < 1.0:
            return
        self.son_log = t
        if aci is None:
            print('[%s] rakip gorunmuyor | ring: %s -> %s' % (kaynak, bolge, taktik))
        else:
            print('[%s] rakip %+.0f derece, %.2f m | ring: %s -> %s' % (kaynak, aci, mesafe, bolge, taktik))

    # ================= ana dongu =================
    def run(self):
        print('BASLADI | mod:', 'KONUM' if self.konum_modu else 'KAMERA', '| tarz:', self.tarz,
              '| beyin:', 'LLM' if self.beyin is not None else 'KURAL')
        sayac = 0
        while self.step(self.time_step) != -1:
            # 1) Refleks: dustuysek kalk
            self.update_acc()
            state = self.fall_state()
            if state is not None:
                print('Dustum (' + state + '), kalkiyorum...')
                self.get_up(state)
                continue
            self.yan_deneme = 0

            t = self.getTime()
            self.gait.update_theta()          # yuruyus kontrolcusu her adimda guncellenmeli
            if t < 0.5:
                continue

            # 2) Algila
            merkez_aci = None
            if self.konum_modu:
                aci, mesafe = self._yon(self.rakip_node.getPosition())
                merkez_aci, _ = self._yon((0.0, 0.0))
                p = self.ben.getPosition()
                m = max(abs(p[0]), abs(p[1]))
                bolge = ring_bolgesi(m)
                gorunur = True
                if m > self.KENAR_M and abs(merkez_aci) > 60 and t >= self.merkeze_kadar:
                    print('KENAR! ortaya donuyorum')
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
                    self.merkeze_kadar = t + 2.5
                    self.kenar_sayac = 0

            # 3) Strateji: taktigi belli araliklarla yeniden sec
            if t - self.son_karar >= self.KARAR_ARALIGI:
                self.son_karar = t
                self.taktik, kaynak = self.taktik_sec(aci, mesafe, bolge, gorunur)
                self.log(kaynak, aci, mesafe, bolge, self.taktik)

            # 4) Hareket: refleks taktigi ezer
            taktik = 'go center' if t < self.merkeze_kadar else self.taktik
            self.uygula(taktik, aci if aci is not None else 0.0, mesafe, merkez_aci)
