# LLM ile Güreşen İnsansı Robot (Webots + BabyLM)

Bu depo, Cyberbotics'in [Humanoid Robot Wrestling Competition](https://github.com/cyberbotics/wrestling) şablonu üzerine kurulmuştur. İki NAO robotu bir ringde güreşir. **Robotların taktik kararlarını bir dil modeli (LLM) verir.** Robotların davranışı, resmî hakem kurallarını taklit eden bir test hakemiyle ölçülmüş, her ölçümden sonra bulunan hatalar düzeltilmiştir (bkz. [Bölüm 6](#6-test-sonuçları)).

**Hazırlayan:** Rabia Betül Polat, Ankara Üniversitesi, Yapay Zeka ve Veri Mühendisliği

---

## 1. LLM nerede ve ne yapıyor?

Robotun "beyni", güreş taktikleri üzerine ince ayar (fine-tuning) yapılmış bir dil modelidir:

| | |
|---|---|
| Temel model | [BabyLM baseline (GPT-2 mimarisi)](https://huggingface.co/BabyLM-community/babylm-baseline-100m-gpt2), 98.4 milyon parametre |
| İnce ayar | Son 4 transformer katmanı (28.4 milyon parametre) güreş verisiyle eğitildi |
| Görevi | Robotun durumunu okuyup 8 taktikten birini seçmek |
| Kod | [`controllers/utils/llm_beyin.py`](controllers/utils/llm_beyin.py) |
| Eğitilmiş model | [Releases → model-v1](https://github.com/bettwk/robot-guresi-yarismasi/releases/tag/model-v1) (377 MB; robot ilk çalıştırmada otomatik indirir) |

Robotun durumu her 0.5 saniyede İngilizce bir cümleye çevrilip LLM'e verilir:

```
wrestler style: aggressive. ring: middle. opponent: left 30 deg, 0.8 m. tactic:        → charge
wrestler style: aggressive. ring: middle. opponent: down, left 30 deg, 0.4 m. tactic:  → explore
```

LLM her taktiğin olasılığını (log-olasılık toplamı) hesaplar ve en olası olanı seçer. Model böylece her zaman geçerli bir taktik döndürür. "Kaçak" tarzdaki robot ise olasılıklara göre örnekleme yapar; bu yüzden hareketleri önceden kestirilemez. Bir karar ortalama ~250 ms sürer (CPU).

| Taktik | Anlamı |
|---|---|
| `charge` | Rakibin üzerine doğrudan yürü |
| `flank left` / `flank right` | Rakibin soluna/sağına kavis çizerek yandan gir |
| `push` | Yakın mesafede rakibi it |
| `dodge left` / `dodge right` | Rakibe bakarak yana adım at (kaç) |
| `go center` | Ringin ortasına dön |
| `explore` | Rakip yerdeyken ringde alan topla (aşağıya bakın) |

## 2. Sistem mimarisi

```
  Algılama (her adım)          Strateji (her 0.5 sn)          Hareket (her adım)
 ┌──────────────────────┐    ┌─────────────────────────┐    ┌─────────────────────────┐
 │ Rakibin açısı/mesafesi│ →  │ Durum cümlesi → LLM     │ →  │ Yürüyüş kontrolcüsü     │
 │ Ringdeki konum        │    │ (BabyLM) → taktik       │    │ (GaitManager) taktiği   │
 │ Rakip yerde mi?       │    │                         │    │ adım adım uygular       │
 │ Düşme algılama        │    │                         │    │                         │
 └──────────────────────┘    └─────────────────────────┘    └─────────────────────────┘
            │                                                           ▲
            └──────── Refleksler: düşünce kalk, ring kenarında ortaya dön ┘
```

- **Strateji katmanı (LLM):** Hangi taktiğin uygulanacağına karar verir.
- **Hareket katmanı:** Cyberbotics'in yürüyüş kontrolcüsü (ters kinematik + Madgwick duruş tahmini). Robot yürürken her adımda rakibe yeniden nişan alır.
- **Refleksler:** Düşme ve ring kenarı gibi anlık tepki gerektiren durumlar LLM'i beklemeden kodla yönetilir.

Robot kodu: [`controllers/utils/guresci.py`](controllers/utils/guresci.py). İki robot aynı kodu kullanır; [`participant.py`](controllers/participant/participant.py) (kırmızı, saldırgan) ve [`opponent.py`](controllers/opponent/opponent.py) (mavi, kaçak) yalnızca ayar dosyalarıdır.

**Algılama iki modda çalışır:** [`worlds/wrestling_llm.wbt`](worlds/wrestling_llm.wbt) dünyasında robotlar `supervisor` olduğu için konumları ve gövde yönelimini doğrudan okur (KONUM modu). Orijinal yarışma dünyasında ise kod kendiliğinden **KAMERA moduna** geçer ve rakibi renginden bulur.

## 3. Güreş davranışları

**Taktikler (LLM seçer):**
- **Kırmızı (saldırgan):** Uzaktan rakibe yürür (`charge`), yakına gelince iter (`push`).
- **Mavi (kaçak):** Kavis çizerek yandan girer (`flank`), yakın mesafede zaman zaman yana kaçar (`dodge`).
- **İkisi de:** Ring kenarındaysa önce ortaya döner (`go center`).
- **Rakip yerdeyse (`explore`):** Resmî kurallarda nakavt yoksa kazananı ringde kapladığı alan belirler. Robot bu yüzden rakip yerdeyken alanını en çok büyütecek köşeye yürür. Rakip 55 cm'den yakınsa, kalkarken savurduğu kol ve bacaklara takılmamak için ona bakarak geri geri uzaklaşır.

**Refleksler (kod):**
- **Düşme algılama:** Gövdenin yönelimine bakılır (sırtüstü / yüzüstü / sol yan / sağ yan). Eşikte titreşmemesi için histerezis kullanılır.
- **Kalkma:** Robot önce yere oturmasını bekler, sonra düşme tipine göre farklı bir yöntem dener:
  - Yüzüstü: önce kollarını indirir, sonra yüzüstü kalkış hareketini yapar.
  - Sırtüstü: sırtüstü kalkış hareketini yapar; üst üste 3 kez başaramazsa yan dönüp yuvarlanır.
  - Yan: dört farklı itme hareketini sırayla dener.
- **Kalktıktan sonra:** 1 saniye yerinde adım atıp dengelenir, adım boyunu yavaşça artırır.
- **Yürüyüş:** Dönüş yarıçapı en az 0.25 m'dir ve robot dönerken adımını kısaltır. Kollar her zaman öndedir; aşağıdaki kollar robotu temas olmadan geriye düşürüyordu.

## 4. LLM'in eğitimi

1. **Veri üretimi** ([`llm/veri_uret.py`](llm/veri_uret.py)): Kurallarla çalışan bir "öğretmen" güreşçi ([`taktik_kurallari.py`](controllers/utils/taktik_kurallari.py)) rastgele durumlarda taktik seçer. 12.000 eğitim ve 600 doğrulama örneği (durum cümlesi → taktik) üretilir. Örneklerin %15'inde rakip yerdedir.
2. **İnce ayar** ([`llm/egit.py`](llm/egit.py)): BabyLM'in alt 8 katmanı dondurulur, son 4 katman eğitilir. Kayıp (loss) yalnızca taktik kelimeleri üzerinden hesaplanır. 1 epoch, batch 32, AdamW (lr 2e-4), CPU üzerinde ~13 dakika.

**Sonuçlar** ([`llm/egitim_sonucu.txt`](llm/egitim_sonucu.txt)):

| Ölçüm | Değer |
|---|---|
| Eğitimden önce doğruluk | %21 (8 taktikte rastgele seçim ≈ %12.5) |
| **Eğitimden sonra doğruluk** | **%100** (görülmemiş 300 doğrulama durumu) |
| Kayıp | 0.40 → ~0.03 |

Kaybın sıfıra inmemesi beklenen bir durumdur: kaçak tarzda yakın mesafede öğretmen it/kaç kararını rastgele verir, model de bu rastgeleliği olasılık olarak öğrenir.

## 5. Test yöntemi

Robotların ne kadar iyi güreştiğini gözle değil ölçerek değerlendirmek için bir test düzeneği kuruldu:

- **Test hakemi** ([`controllers/hakem_test/hakem_test.py`](controllers/hakem_test/hakem_test.py), dünya: [`worlds/wrestling_test.wbt`](worlds/wrestling_test.wbt)): Resmî hakemin kurallarını uygular: 3 dakikalık maç, kafa 0.45 m'nin altında ve rakibinkinden alçaktayken 10 saniye geçerse nakavt, nakavt olmazsa ringde kaplanan alan. Her maçta başlangıç konumunu biraz değiştirir (±5 cm, ±10°), böylece maçlar birbirinin kopyası olmaz. Her saniye iki robotun kafa konumunu kaydeder ve maç bitince sonucu yazar.
- **Robot kayıtları:** Her robot düşmeyi, her kalkma denemesini, kalkışı, kenar kaçışını ve taktik değişimini `logs/` klasörüne JSON satırı olarak yazar.
- **Toplu maç** ([`mac_testi.bat`](mac_testi.bat)): Webots'u görüntüsüz ve hızlı modda art arda N kez çalıştırır, sonra [`test_araclari/analiz.py`](test_araclari/analiz.py) seriyi özetler (`logs/ozet_*.txt`).
- **Karşılaştırma** ([`test_araclari/karsilastir.py`](test_araclari/karsilastir.py)): Bütün serileri tek tabloda karşılaştırır (`logs/karsilastirma.txt`).

Kalkma tespiti hakemin kafa ölçümüyle çapraz kontrol edilir. Robot "kalktım" dediği halde kafası hâlâ yerdeyse bu bir **hayalet kalkış** sayılır.

## 6. Test sonuçları

Her sürüm 5 maçla test edildi. Tüm ham kayıtlar [`logs/`](logs/) klasöründedir.

| Sürüm | Ort. maç (sn) | Düşme / dk | Kalkma başarısı | Ort. kalkma (sn) | Hayalet kalkış | 2 sn içinde tekrar düşme |
|---|---|---|---|---|---|---|
| v2 | 37 | 4.38 | %63 | 8.8 | 4 | 11 |
| v3* | 43 | 5.79 | %80 | 5.2 | 12 | 21 |
| v4 | 14 | 4.41 | %0 | – | 0 | 0 |
| v5 | 66 | 3.16 | %77 | 7.9 | 0 | 3 |
| v6 | 62 | 3.09 | %84 | 7.4 | 0 | 3 |
| **v7 (teslim)** | **79** | **3.51** | **%85** | **7.8** | **0** | **3** |
| v8 | 26 | 2.97 | %38 | 7.1 | 1 | 1 |

*Düşme / dk robot başınadır. Kalkma başarısına maçın sonunda olan (nakavtla biten) düşmeler de dahildir; bu yüzden %100 olamaz. Maçların çoğu nakavtla bittiği için uzun maç, robotların daha uzun süre ayakta kalıp güreştiği anlamına gelir. \*v3 testi model yeniden eğitilmeden, öğretmen kurallarıyla koşuldu.*

**Düşme tipine göre kalkma (kalktı / düştü):**

| Sürüm | Sırtüstü | Yüzüstü | Sol yan | Sağ yan |
|---|---|---|---|---|
| v2 | 8/14 | 8/9 | 0/3 | 1/1 |
| v6 | 17/17 | 1/4 | 6/7 | 3/4 |
| **v7** | **18/18** | **8/10** | **8/11** | **5/7** |

**Her sürümde ne değişti, ölçüm ne gösterdi:**

| Sürüm | Değişiklik | Ölçülen etki |
|---|---|---|
| v2 | Başlangıç: LLM + yürüyüş kontrolcüsü, ölçüm altyapısı | Yan düşüşlerden hiç kalkamama (0/3), temassız geriye düşmeler, 11 tekrar düşme |
| v3 | Kollar öne alındı; duruş tahmini kalkış sırasında da güncelleniyor; kalkıştan sonraki gereksiz "Stand" hareketi kaldırıldı; yan düşme için ayrı kalkış yöntemleri | Kalkma %63 → %80, ortalama 8.8 → 5.2 sn, yan düşüş 16/18. Yeni sorun: hayalet kalkışlar (12) |
| v4 | Hayalet kalkışa karşı daha sıkı ivme eşiği | Robot "toparlanma" döngüsüne takıldı (0/10). **Geri alındı** |
| v5 | Düşme algılama ivme yerine gövde yönelimine geçti; toparlanma en fazla 2 kez; keskin dönüşler yumuşatıldı; test hakemine rastgele başlangıç eklendi | Hayalet kalkış 12 → 0, tekrar düşme 21 → 3 |
| v6 | Kalkmaya başlamadan önce robotun yere oturması bekleniyor (düşerken boşa harcanan deneme kalktı) | Sırtüstü kalkış 17/17 |
| v7 | Yüzüstü kalkıştan önce kollar indiriliyor; robot yerdeki rakipten geri geri uzaklaşıyor | Yüzüstü kalkış 1/4 → 8/10, en uzun maçlar (ort. 79 sn) |
| v8 | Yerdeki rakibin yanında sabit durma denendi | Robotlar birbirine dolandı, maçlar 26 sn'ye indi, kalkma %38. **Geri alındı, teslim edilen sürüm v7** |

## 7. Bilinen sınırlılıklar

- Düşmelerin çoğu itişme (temas) sırasında olur; bu güreşin doğası gereğidir. Yan düşüşlerde kalkış bazen 2–3 deneme sürer.
- En riskli an hâlâ yerdeki rakibin yakınında olmaktır: kalkmaya çalışan robotun kolları ve bacakları ayaktaki robota çarpabilir.
- Her sürüm 5 maçla test edildi. Kazanan dağılımı bu kadar küçük bir örneklemde oynaktır, bu yüzden kararlarda kalkma ve düşme ölçümleri esas alındı.
- LLM şu an öğretmen kuralları taklit ediyor, bu yüzden kurallardan daha iyi oynamıyor. Bir sonraki adım, maç sonuçlarını ödül olarak kullanıp modeli pekiştirmeli öğrenmeyle eğitmek olabilir; bu, büyük dil modellerinin eğitimindeki RLHF aşamasının küçük ölçekli bir karşılığıdır.
- Yarışmanın çevrimiçi değerlendirme sunucusu (cyberbotics/wrestling GitHub Actions) şu an maç çalıştırmadığı için leaderboard güncellenmiyor. Bu yüzden testler yerelde, resmî kuralları uygulayan test hakemiyle yapıldı.

## 8. Çalıştırma

**Gereksinimler:** Webots **R2023b**, Python 3, ve şu kütüphaneler:

```
python -m pip install torch transformers ahrs scipy numpy
```

**Maçı izlemek için:**
1. Webots R2023b ile [`worlds/wrestling_llm.wbt`](worlds/wrestling_llm.wbt) dünyasını açın ([`webots_baslat.bat`](webots_baslat.bat) bunu yapar ve PATH'teki çakışan OpenSSL kütüphanelerini atlar).
2. ▶ ile başlatın. İlk çalıştırmada eğitilmiş model (~380 MB) otomatik indirilir.
3. Konsolda LLM'in kararları görünür: `[LLM] rakip +20 derece, 0.80 m | ring: middle -> flank left`

**Testleri tekrarlamak için:** [`mac_testi.bat`](mac_testi.bat) dosyasını çalıştırın, maç sayısını ve bir etiket girin. Bittiğinde `python test_araclari/karsilastir.py` bütün serileri karşılaştırır.

**Modeli yeniden üretmek için:** [BabyLM modelini](https://huggingface.co/BabyLM-community/babylm-baseline-100m-gpt2/tree/main) `models/babylm/` klasörüne indirip [`llm/egit_baslat.bat`](llm/egit_baslat.bat) dosyasını çalıştırın. Veri sabit bir rastgelelik tohumuyla üretildiği için aynı sonuç elde edilir.

## 9. Dosya yapısı

```
controllers/
  participant/participant.py   Kırmızı robotun ayarları (saldırgan)
  opponent/opponent.py         Mavi robotun ayarları (kaçak)
  utils/guresci.py             Robot kodu (algılama, refleksler, taktik uygulama, olay kaydı)
  utils/llm_beyin.py           LLM entegrasyonu (durum cümlesi, taktik puanlama, model indirme)
  utils/taktik_kurallari.py    Öğretmen kurallar (eğitim verisi için)
  utils/gait_manager.py ...    Cyberbotics yürüyüş kontrolcüsü
  hakem_test/hakem_test.py     Test hakemi (resmî kurallar + rastgele başlangıç + kayıt)
llm/
  veri_uret.py, egit.py        Veri üretimi ve ince ayar
  egit_baslat.bat              Tek tıkla kurulum + eğitim (Windows)
  egitim_sonucu.txt            Eğitim çıktısı
test_araclari/
  mac_testi.ps1                Toplu maç çalıştırıcı (mac_testi.bat bunu başlatır)
  analiz.py                    Bir test serisinin özeti
  karsilastir.py               Bütün serilerin karşılaştırması
logs/                          Maç kayıtları, seri özetleri, karşılaştırma tablosu
worlds/
  wrestling_llm.wbt            Gösterim dünyası (resmî hakem)
  wrestling_test.wbt           Test dünyası (test hakemi)
```

Şablonun orijinal yarışma açıklaması için: [cyberbotics/wrestling](https://github.com/cyberbotics/wrestling)
