# LLM ile Güreşen İnsansı Robot (Webots + BabyLM)

Bu depo, Cyberbotics'in [Humanoid Robot Wrestling Competition](https://github.com/cyberbotics/wrestling) şablonu üzerine kurulmuştur. İki NAO robotu bir ringde güreşir. **Robotların taktik kararlarını bir dil modeli (LLM) verir.** Robotların davranışı, resmî hakem kurallarını taklit eden bir test hakemiyle ölçülmüş, her ölçümden sonra bulunan hatalar düzeltilmiştir (bkz. [Bölüm 6](#6-test-sonuçları)).

**Hazırlayan:** Rabia Betül Polat, Ankara Üniversitesi, Yapay Zeka ve Veri Mühendisliği

**▶ Bir maçı tarayıcıda 3B izleyin (kurulum gerekmez):** https://bettwk.github.io/robot-guresi-yarismasi/ (iki robot da rakibini kamerayla buluyor)

| Özet | |
|---|---|
| Cyberbotics'in 6 örnek robotuna karşı | **18/24 galibiyet** (hepsi nakavtla), resmî yarışma koşullarında 5/6 ([Bölüm 7](#7-hazır-rakiplere-karşı-test)) |
| Kendi iki robotumuz arasında 35 maç | son sürümde düşmelerin %85'inden kendi başına kalkma, hayalet kalkış 12 → 0 ([Bölüm 6](#6-test-sonuçları)) |
| LLM | 98.4M parametreli BabyLM; eğitim verisinde **hiç geçmeyen** 500 durumda öğretmenle %100 aynı karar ([Bölüm 4](#4-llmin-eğitimi)) |
| LLM'in katkısı | LLM'li ve LLM'siz (kurallı) robot, aynı başlangıçla 18 maçın 17'sini **birebir aynı** oynadı: LLM kuralları öğrendi, kurallardan iyi oynamıyor ([Bölüm 7](#llm-ve-kurallar-aynı-maçlar)) |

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

LLM her taktiğin olasılığını (log-olasılık toplamı) hesaplar ve en olası olanı seçer. Model böylece her zaman geçerli bir taktik döndürür. "Kaçak" tarzdaki robot ise olasılıklara göre örnekleme yapar; bu yüzden hareketleri önceden kestirilemez. Yeni bir durum için bir karar ~250 ms sürer (CPU). Durum cümlesi ayrık olduğundan (açı 10°, mesafe 0.1 m adımlı) aynı durumlar maç içinde tekrar eder; modelin puanları her durum için bir kez hesaplanıp saklanır, tekrar eden kararlar anında gelir (rakip maçlarında kararların %15–55'i).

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

**Algılama iki modda çalışır:**
- **KAMERA modu (varsayılan, yarışma koşulu):** Robot supervisor değilse rakibi üst kamerada renginden, ring kenarını alt kamerada zemin renginden, düşmeyi ivmeölçerden anlar. Resmî yarışma dünyası ([`worlds/wrestling.wbt`](worlds/wrestling.wbt)) ve gösterim dünyası ([`worlds/wrestling_llm.wbt`](worlds/wrestling_llm.wbt)) bu modda çalışır.
- **KONUM modu (yalnızca ölçüm için):** Test dünyasında ([`worlds/wrestling_test.wbt`](worlds/wrestling_test.wbt)) robotlar supervisor yapılır, rakibin konumunu ve kendi gövde yönünü simülatörden okur. Bölüm 6'daki kendi maçlarımız bu modda oynandı; Bölüm 7'de iki mod ayrı ayrı ölçüldü.

**Resmî dünyada simülasyon robotu beklemez** (`synchronization FALSE`). Model düşünürken robot donmasın diye orada LLM kararları ayrı bir iş parçacığında hesaplanır; robot sonuç gelene kadar son taktiğine devam eder.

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

**Eğitim çıktısı** ([`llm/egitim_sonucu.txt`](llm/egitim_sonucu.txt)): kayıp 0.40 → ~0.03; eğitimden önce doğruluk %21 (8 taktikte rastgele seçim ≈ %12.5).

**Doğrulama kümesi nasıl ayrıldı? (düzeltme)** İlk sürümde doğrulama kümesi eğitim kümesiyle aynı üreticiden ayrıca çekilmişti. Durum uzayı küçük olduğu için (açı 10°, mesafe 0.1 m adımlı; toplam **11.100** farklı durum cümlesi) 600 doğrulama satırının **467'si eğitim verisinde aynen vardı**; bu yüzden ilk raporlanan "%100, görülmemiş durumlar" ifadesi yanlıştı. Düzeltme:
- [`llm/veri_uret.py`](llm/veri_uret.py) artık eğitimde geçen hiçbir durum cümlesini doğrulamaya almıyor (yeni `val.txt`: 0/600 ortak). Eğitim kümesi birebir aynı kaldı, eğitilmiş model değişmedi.
- [`llm/dogrula.py`](llm/dogrula.py) bütün durum uzayını sayar, eğitimde **hiç geçmeyen** 6.315 durumdan öğretmenin kararının belirli olduğu 500 tanesini seçer (400 rakip ayakta, 100 rakip yerde; tohum 2026) ve modeli ölçer.

**Sonuç** ([`llm/dogrulama_sonucu.txt`](llm/dogrulama_sonucu.txt)):

| Öğretmenin kararı | charge | flank left | flank right | push | go center | explore | **Toplam** |
|---|---|---|---|---|---|---|---|
| Model doğru | 108/108 | 59/59 | 74/74 | 29/29 | 130/130 | 100/100 | **500/500 (%100)** |

Öğretmenin rastgele seçtiği durumlarda (kaçak tarz, 0.4–0.6 m: %60 it, %20 sola, %20 sağa kaç) model bu rastgeleliği olasılık olarak öğrenmiş: görülmemiş 33 durumda ortalama push %73, dodge right %19, dodge left %8. Kaybın sıfıra inmemesinin sebebi de budur.

**Modeli çalışırken görmek için** `llm\dogrula.bat`; çıktıdan örnekler (hepsi eğitimde hiç geçmeyen durumlar, karar başına ~224 ms):

```
wrestler style: aggressive. ring: center. opponent: left 120 deg, 1.5 m. tactic:
    -> charge %100.0, flank left %0.0, go center %0.0        | ogretmen: charge
wrestler style: evasive. ring: edge. opponent: left 130 deg, 1.7 m. tactic:
    -> go center %100.0, flank left %0.0, charge %0.0        | ogretmen: go center
wrestler style: evasive. ring: edge. opponent: right 180 deg, 0.6 m. tactic:
    -> push %69.5, dodge right %22.3, dodge left %8.2        | ogretmen: rastgele (push %60, dodge %40)
```

Maç sırasında her kararı konsolda da görebilirsiniz: `[LLM] rakip +20 derece, 0.80 m | ring: middle -> flank left`.

## 5. Test yöntemi

Robotların ne kadar iyi güreştiğini gözle değil ölçerek değerlendirmek için bir test düzeneği kuruldu:

- **Test hakemi** ([`controllers/hakem_test/hakem_test.py`](controllers/hakem_test/hakem_test.py), dünya: [`worlds/wrestling_test.wbt`](worlds/wrestling_test.wbt)): Resmî hakemin kurallarını uygular: 3 dakikalık maç, kafa 0.45 m'nin altında ve rakibinkinden alçaktayken 10 saniye geçerse nakavt, nakavt olmazsa ringde kaplanan alan. Her maçta başlangıç konumunu biraz değiştirir (±5 cm, ±10°), böylece maçlar birbirinin kopyası olmaz. Her saniye iki robotun kafa konumunu kaydeder ve maç bitince sonucu yazar.
- **Robot kayıtları:** Her robot düşmeyi, her kalkma denemesini, kalkışı, kenar kaçışını ve taktik değişimini `logs/` klasörüne JSON satırı olarak yazar.
- **Toplu maç** ([`mac_testi.bat`](mac_testi.bat)): Webots'u görüntüsüz ve hızlı modda art arda N kez çalıştırır, sonra [`test_araclari/analiz.py`](test_araclari/analiz.py) seriyi özetler (`logs/ozet_*.txt`).
- **Karşılaştırma** ([`test_araclari/karsilastir.py`](test_araclari/karsilastir.py)): Bütün serileri tek tabloda karşılaştırır (`logs/karsilastirma.txt`).

- **Birim testleri** ([`tests/test_gures.py`](tests/test_gures.py), 20 test, Webots ve torch gerekmez): durum cümlesi biçimi, öğretmen kuralları, LLM'in taktik seçimi ve önbelleği (sahte modelle), eğitim ve doğrulama kümelerinin ayrık olması, resmî dünyanın orijinal olması, LLM–kural maç eşleştirmesi. Çalıştırma: `python -m unittest discover -s tests -v` → `Ran 20 tests ... OK`.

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

## 7. Hazır rakiplere karşı test

Bölüm 6'daki maçların hepsi kendi iki robotumuz arasındaydı. Robotun başka robotlara karşı ne yaptığını görmek için kırmızı robotumuz (LLM, saldırgan) Cyberbotics'in [örnek robotlarıyla](https://github.com/cyberbotics/wrestling#demo-robot-controllers) (mavi) üç koşulda dövüştürüldü ([`rakip_testi.bat`](rakip_testi.bat), [`test_araclari/rakip_testi.ps1`](test_araclari/rakip_testi.ps1)):

- **KONUM:** kırmızı supervisor, rakibin konumunu doğrudan okur.
- **KAMERA:** kırmızı rakibi yalnızca kamerayla bulur.
- **RESMI:** resmî yarışma dünyasının koşulları: kamera + `synchronization FALSE` + gerçek zamanlı.

| Rakip | Ne yapıyor | KONUM | KAMERA | RESMI | Toplam |
|---|---|---|---|---|---|
| Alice | yerinde el sallar | 2/2 | 0/1 | 1/1 | 3/4 |
| Bob | ileri yürür | 2/2 | 1/1 | 1/1 | **4/4** |
| Charlie | yürüyüp iter | 1/2 | 1/1 | 1/1 | 3/4 |
| David | düşünce kalkar | 0/2 | 1/1 | 0/1 | 1/4 |
| Eve | kamerayla rakibi izler, yana kaçar | 2/2 | 1/1 | 1/1 | **4/4** |
| Fatima | ters kinematikli yürüyüşle rakibe yönelir | 1/2 | 1/1 | 1/1 | 3/4 |
| **Toplam** | | **8/12** | **5/6** | **5/6** | **18/24** |

Bütün galibiyetler nakavtla geldi. Ham kayıtlar `logs/mac_rakip-*` dosyalarında, özetler `logs/rakip_ozet_*.txt` dosyalarındadır (KONUM: seri `1217_1829`; KAMERA ve RESMI: düzeltmelerden sonraki seri `1217_1940`). Hatalı kodla oynanan önceki kamera serileri, hangi hatayı bulduklarının açıklamasıyla birlikte `logs/hata_bulunan_seriler/` klasöründedir.

**Bu test üç gizli hata buldu** (hepsi yalnızca kamera / resmî dünyada ortaya çıkıyordu, kendi maçlarımızda hiç görünmemişti):

| Ölçülen | Sebep | Düzeltme | Sonuç |
|---|---|---|---|
| Kamera modunda 0/12: robot 0.01. saniyede "düştüm" deyip kendini yere atıyor | Supervisor olmayan robotta Webots `getSelf()` boş değil ama geçersiz (yönelimi NaN) bir düğüm döndürüyor; kod onu geçerli sanıyordu | Konum modu yoksa bu düğüm kullanılmaz | Robot güreşmeye başladı (2/6) |
| Resmî koşulda 6 maçın 5'inde robot hiç kıpırdamadı | Modeli ikinci bir iş parçacığında yüklemek (torch) Windows'ta kontrolcüyü kilitliyordu | Model maç başında ana akışta yüklenir, iş parçacığı yalnızca hesap yapar | Robot donmuyor |
| Alice ve Bob maçlarında 1.25. saniyede düşme | Tam hızla yürürken yana salınım, 0.1 sn'lik ivme ortalamasında "yan düşme" sanılıyor; gereksiz kalkma hareketi robotu gerçekten deviriyordu | İvme 0.4 sn ortalanır | KAMERA 2/6 → **5/6**, RESMI 1/6 → **5/6** |

Karşılaştırma için: aynı örnek robotlarla test eden diğer bir LLM'li çözüm 15/24 kazanıyor. Örnek robotlar birbirinden farklı şekilde zor; rakip başına sonuçlar 1–2 maçlık olduğundan tek tek oynaktır, toplamlar daha anlamlıdır.

### LLM ve kurallar: aynı maçlar

LLM'in katkısını ölçmek için KONUM ve KAMERA maçlarının 18'i, **aynı başlangıç konumlarıyla** ([`hakem_test.py`](controllers/hakem_test/hakem_test.py)'deki `TOHUM`), kırmızı robot LLM'siz, öğretmen kurallarıyla oynarken tekrarlandı ([`kural_testi.bat`](kural_testi.bat); `LLM_KULLAN = False` ile aynı). Senkron modda simülasyon deterministiktir: iki beyin her durumda aynı kararı verirse maç birebir aynı çıkar.

| | KONUM | KAMERA | Toplam |
|---|---|---|---|
| LLM | 8/12 | 5/6 | 13/18 |
| Kurallar (LLM'siz) | 7/12 | 5/6 | 12/18 |
| **Birebir aynı maç** (kazanan, süre, alan puanı) | **11/12** | **6/6** | **17/18** |

Tek farklı maç (Fatima, KONUM, 2. maç): 4.5. saniyede rakip tam 0.6 m sınırındayken LLM `push`, kural bir adım sonra `push` dedi. Sebep LLM değil, girdinin biçimi: kural ham mesafeyi (ör. 0.604 > 0.6 → `charge`), LLM ise cümledeki yuvarlanmış "0.6 m"yi görüyor (eğitim etiketleri de yuvarlanmış değerle). Yarım saniyelik bu fark 31. saniyeden sonra konumları ayırdı; LLM'li robot 124.8 sn'de kazandı, kurallı robot 55.8 sn'de kaybetti. Bu kaotik bir sapmadır, daha iyi bir strateji değil.

**Sonuç:** LLM, öğretmen kurallarını görmediği durumlara da hatasız genelleyecek şekilde öğrenmiş ([Bölüm 4](#4-llmin-eğitimi)), ama şu haliyle kurallardan **daha iyi oynamıyor**: robotun güreş performansı LLM'den değil, hareket ve refleks katmanından geliyor. LLM'in bu projedeki katkısı kararı dil üzerinden vermesi (durum cümlesi → taktik, olasılıklarıyla); performans katkısı ölçüldü ve sıfır. Ham kayıtlar: `logs/mac_rakip-*_1217_2108_*`, karşılaştırma: `logs/rakip_ozet_1217_1829_ve_1217_1940_ve_1217_2108.txt`.

## 8. Bilinen sınırlılıklar

- Düşmelerin çoğu itişme (temas) sırasında olur; bu güreşin doğası gereğidir. Yan düşüşlerde kalkış bazen 2–3 deneme sürer.
- En riskli an hâlâ yerdeki rakibin yakınında olmaktır: kalkmaya çalışan robotun kolları ve bacakları ayaktaki robota çarpabilir.
- Her sürüm 5 maçla, her hazır rakip her koşulda 1–2 maçla test edildi. Kazanan dağılımı bu kadar küçük bir örneklemde oynaktır, bu yüzden kararlarda kalkma ve düşme ölçümleri ile toplamlar esas alındı.
- LLM şu an öğretmen kuralları taklit ediyor ve aynı maçlarda kurallarla birebir aynı oynuyor (Bölüm 7). Bir sonraki adım, maç sonuçlarını ödül olarak kullanıp modeli pekiştirmeli öğrenmeyle eğitmek olabilir; bu, büyük dil modellerinin eğitimindeki RLHF aşamasının küçük ölçekli bir karşılığıdır.
- David'e karşı 4 maçın 1'i kazanıldı: David itildiğinde kalkıp yürümeye devam ediyor, robotumuz ise temas sırasında düşüyor.
- Kamera modunda mesafe, rakibin görüntüdeki büyüklüğünden kaba bir tahminle hesaplanır.
- Yarışmanın çevrimiçi değerlendirme sunucusu (cyberbotics/wrestling GitHub Actions) şu an maç çalıştırmadığı için leaderboard güncellenmiyor. Bu yüzden testler yerelde, resmî kuralları uygulayan test hakemiyle yapıldı.

## 9. Çalıştırma

**Gereksinimler:** Webots **R2023b**, Python 3, ve şu kütüphaneler:

```
python -m pip install -r requirements.txt
```

**Maçı izlemek için:**
1. Webots R2023b ile [`worlds/wrestling_llm.wbt`](worlds/wrestling_llm.wbt) (ya da resmî [`worlds/wrestling.wbt`](worlds/wrestling.wbt)) dünyasını açın; robotlar kamera modunda oynar ([`webots_baslat.bat`](webots_baslat.bat) bunu yapar ve PATH'teki çakışan OpenSSL kütüphanelerini atlar).
2. ▶ ile başlatın. İlk çalıştırmada eğitilmiş model (~380 MB) otomatik indirilir.
3. Konsolda LLM'in kararları görünür: `[LLM] rakip +20 derece, 0.80 m | ring: middle -> flank left`

**Testleri tekrarlamak için:** [`mac_testi.bat`](mac_testi.bat) dosyasını çalıştırın, maç sayısını ve bir etiket girin. Bittiğinde `python test_araclari/karsilastir.py` bütün serileri karşılaştırır. Hazır rakiplere karşı test için [`rakip_testi.bat`](rakip_testi.bat) (örnek rakiplerin kamera kodu `opencv-python` ister; betik kurar). LLM'siz aynı maçlar için [`kural_testi.bat`](kural_testi.bat), modelin doğrulaması için [`llm/dogrula.bat`](llm/dogrula.bat).

**Resmî yarışma dünyası:** [`worlds/wrestling.wbt`](worlds/wrestling.wbt) Cyberbotics'in orijinalidir (resmî hakem, robotlar supervisor değil, `synchronization FALSE`). Robot burada KAMERA modunda oynar.

**Modeli yeniden üretmek için:** [BabyLM modelini](https://huggingface.co/BabyLM-community/babylm-baseline-100m-gpt2/tree/main) `models/babylm/` klasörüne indirip [`llm/egit_baslat.bat`](llm/egit_baslat.bat) dosyasını çalıştırın. Veri sabit bir rastgelelik tohumuyla üretildiği için aynı sonuç elde edilir.

## 10. Dosya yapısı

```
controllers/
  participant/participant.py   Kırmızı robotun ayarları (saldırgan)
  opponent/opponent.py         Mavi robotun ayarları (kaçak)
  utils/guresci.py             Robot kodu (algılama, refleksler, taktik uygulama, olay kaydı)
  utils/llm_beyin.py           LLM entegrasyonu (durum cümlesi, taktik puanlama, model indirme)
  utils/taktik_kurallari.py    Öğretmen kurallar (eğitim verisi için)
  utils/gait_manager.py ...    Cyberbotics yürüyüş kontrolcüsü
  hakem_test/hakem_test.py     Test hakemi (resmî kurallar + rastgele başlangıç + kayıt + 3B animasyon)
  rakip_alice ... rakip_fatima Cyberbotics örnek robotları (test rakibi, Apache 2.0, değiştirilmeden)
llm/
  veri_uret.py, egit.py        Veri üretimi ve ince ayar
  egit_baslat.bat              Tek tıkla kurulum + eğitim (Windows)
  egitim_sonucu.txt            Eğitim çıktısı
  dogrula.py, dogrula.bat      Eğitimde hiç geçmeyen durumlarda doğrulama + örnek kararlar
  dogrulama_sonucu.txt         Doğrulama çıktısı
test_araclari/
  mac_testi.ps1                Toplu maç çalıştırıcı (mac_testi.bat bunu başlatır)
  analiz.py                    Bir test serisinin özeti
  karsilastir.py               Kendi serilerimizin karşılaştırması
  rakip_testi.ps1              Hazır rakiplere karşı toplu maç (rakip_testi.bat bunu başlatır)
  rakip_analiz.py              Hazır rakip testinin özeti
docs/                          Tarayıcıda izlenebilir maç kayıtları (GitHub Pages)
tests/test_gures.py            Birim testleri
requirements.txt               Python bağımlılıkları
logs/                          Maç kayıtları, seri özetleri, karşılaştırma tablosu
worlds/
  wrestling_llm.wbt            Gösterim dünyası (resmî hakem, kamera modu)
  wrestling_test.wbt           Test dünyası (test hakemi)
  wrestling.wbt                Resmî yarışma dünyası (Cyberbotics orijinali)
```

Şablonun orijinal yarışma açıklaması için: [cyberbotics/wrestling](https://github.com/cyberbotics/wrestling)
