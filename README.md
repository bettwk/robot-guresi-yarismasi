# LLM ile Güreşen İnsansı Robot (Webots + BabyLM)

Bu depo, Cyberbotics'in [Humanoid Robot Wrestling Competition](https://github.com/cyberbotics/wrestling) şablonu üzerine kurulmuştur. İki NAO robotu bir ringde güreşir; **robotların taktik kararlarını bir dil modeli (LLM) verir.**

**Hazırlayan:** Rabia Betül Polat, Ankara Üniversitesi, Yapay Zeka ve Veri Mühendisliği

---

## 1. LLM nerede ve ne yapıyor?

Robotun "beyni", güreş taktikleri üzerine ince ayar (fine-tuning) yapılmış bir dil modelidir:

| | |
|---|---|
| Temel model | [BabyLM baseline (GPT-2 mimarisi)](https://huggingface.co/BabyLM-community/babylm-baseline-100m-gpt2), 98.4 milyon parametre |
| İnce ayar | Son 4 transformer katmanı (28.4 milyon parametre) güreş verisiyle eğitildi |
| Görevi | Robotun durumunu okuyup 7 taktikten birini seçmek |
| Kod | [`controllers/utils/llm_beyin.py`](controllers/utils/llm_beyin.py) |
| Eğitilmiş model | [Releases → model-v1](https://github.com/bettwk/robot-guresi-yarismasi/releases/tag/model-v1) (377 MB; robot ilk çalıştırmada otomatik indirir) |

Her 0.5 saniyede robotun durumu İngilizce bir cümleye çevrilir ve LLM'e verilir:

```
wrestler style: aggressive. ring: middle. opponent: left 30 deg, 0.8 m. tactic: → charge
```

LLM her taktiğin olasılığını hesaplar (log-olasılık) ve en olası olanı seçer. Böylece model her zaman geçerli bir taktik döndürür. Seçilebilen taktikler:

| Taktik | Anlamı |
|---|---|
| `charge` | Rakibin üzerine doğrudan yürü |
| `flank left` / `flank right` | Rakibin soluna/sağına kavis çizerek yandan gir |
| `push` | Kollar önde, rakibi it |
| `dodge left` / `dodge right` | Rakibe bakarak yana adım at (kaç) |
| `go center` | Ringin ortasına dön |

## 2. Sistem mimarisi

```
  Algılama (her adım)          Strateji (her 0.5 sn)          Hareket (her adım)
 ┌──────────────────────┐    ┌─────────────────────────┐    ┌─────────────────────────┐
 │ Rakibin açısı/mesafesi│ →  │ Durum cümlesi → LLM     │ →  │ Yürüyüş kontrolcüsü     │
 │ Ringdeki konum        │    │ (BabyLM) → taktik       │    │ (GaitManager) taktiği   │
 │ Düşme algılama        │    │                         │    │ adım adım uygular       │
 └──────────────────────┘    └─────────────────────────┘    └─────────────────────────┘
            │                                                           ▲
            └──────── Refleksler: düşünce kalk, ring kenarında ortaya dön ┘
```

- **Strateji katmanı (LLM):** Hangi taktiğin uygulanacağına karar verir.
- **Hareket katmanı:** Cyberbotics'in yürüyüş kontrolcüsü (ters kinematik + denge refleksleri). Robot yürürken her adımda rakibe yeniden nişan alır.
- **Refleksler:** Düşme ve ring kenarı gibi anlık tepki gerektiren durumlar LLM'i beklemeden kodla yönetilir.

Robot kodu: [`controllers/utils/guresci.py`](controllers/utils/guresci.py). İki robot aynı kodu kullanır; [`participant.py`](controllers/participant/participant.py) (kırmızı, saldırgan) ve [`opponent.py`](controllers/opponent/opponent.py) (mavi, kaçak) yalnızca ayar dosyalarıdır.

## 3. LLM'in eğitimi

1. **Veri üretimi** ([`llm/veri_uret.py`](llm/veri_uret.py)): Kurallarla çalışan bir "öğretmen" güreşçi ([`taktik_kurallari.py`](controllers/utils/taktik_kurallari.py)) rastgele durumlarda taktik seçer. 12.000 eğitim + 600 test örneği (durum cümlesi → taktik) üretilir.
2. **İnce ayar** ([`llm/egit.py`](llm/egit.py)): BabyLM'in alt 8 katmanı dondurulur, son 4 katman eğitilir. Kayıp (loss) yalnızca taktik kelimeleri üzerinden hesaplanır. 1 epoch, batch 32, AdamW (lr 2e-4), CPU üzerinde ~12 dakika.

**Sonuçlar** ([`llm/egitim_sonucu.txt`](llm/egitim_sonucu.txt)):

| Ölçüm | Değer |
|---|---|
| Eğitimden önce doğruluk | %23 (7 taktikte rastgele seçim ≈ %14) |
| **Eğitimden sonra doğruluk** | **%100** (görülmemiş 300 test durumu) |
| Kayıp | 0.25 → 0.07 |

Kaybın sıfıra inmemesi beklenen bir durumdur: "kaçak" tarzda yakın mesafede öğretmen it/kaç kararını rastgele verir, model bu rastgeleliği olasılık olarak öğrenir.

**Sınırlılık:** Model şu an öğretmen kuralları taklit ediyor; bu yüzden kurallardan daha iyi oynamıyor. Bir sonraki adım, maç sonuçlarını (kazanan/kaybeden) ödül olarak kullanıp modeli pekiştirmeli öğrenmeyle eğitmek olabilir. Bu, büyük dil modellerinin eğitimindeki RLHF aşamasının küçük ölçekli bir karşılığıdır.

## 4. Çalıştırma

**Gereksinimler:** Webots **R2023b**, Python 3, ve şu kütüphaneler:

```
python -m pip install torch transformers ahrs scipy numpy
```

**Maçı izlemek için:**
1. Webots R2023b ile [`worlds/wrestling_llm.wbt`](worlds/wrestling_llm.wbt) dünyasını açın. Bu dünyada iki robotun `supervisor` alanı açıktır; robotlar rakibin konumunu doğrudan okur.
2. ▶ ile başlatın. İlk çalıştırmada eğitilmiş model (~380 MB) otomatik indirilir.
3. Konsolda LLM'in kararları görünür: `[LLM] rakip +20 derece, 0.80 m | ring: middle -> flank left`

**Modeli yeniden üretmek için:** [BabyLM modelini](https://huggingface.co/BabyLM-community/babylm-baseline-100m-gpt2/tree/main) `models/babylm/` klasörüne indirip [`llm/egit_baslat.bat`](llm/egit_baslat.bat) dosyasını çalıştırın. Veri sabit bir rastgelelik tohumuyla üretildiği için aynı sonuç elde edilir.

> Orijinal yarışma dünyasında (`worlds/wrestling.wbt`) robotlar supervisor değildir; bu durumda kod kendiliğinden **kamera moduna** geçer ve rakibi renk ile bulur.

## 5. Dosya yapısı

```
controllers/
  participant/participant.py   Kırmızı robotun ayarları
  opponent/opponent.py         Mavi robotun ayarları
  utils/guresci.py             Robot kodu (algılama, refleksler, taktik uygulama)
  utils/llm_beyin.py           LLM entegrasyonu (durum cümlesi, taktik puanlama, model indirme)
  utils/taktik_kurallari.py    Öğretmen kurallar (eğitim verisi için)
  utils/gait_manager.py ...    Cyberbotics yürüyüş kontrolcüsü
llm/
  veri_uret.py, egit.py        Veri üretimi ve ince ayar
  egit_baslat.bat              Tek tıkla kurulum + eğitim (Windows)
  egitim_sonucu.txt            Eğitim çıktısı
worlds/wrestling_llm.wbt       Gösterim dünyası
```

Şablonun orijinal yarışma açıklaması için: [cyberbotics/wrestling](https://github.com/cyberbotics/wrestling)
