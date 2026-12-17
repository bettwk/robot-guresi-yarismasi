"""LLM beyni: BabyLM (GPT-2, ~100M parametre) tabanli, gures TAKTIKLERI uzerine
ince ayar (fine-tuning) yapilmis kucuk dil modeli.

Robotun durumu Ingilizce bir cumleye cevrilir, model her olasi taktigi puanlar
(log-olasilik) ve en olasi taktik secilir. Boylece model hep gecerli bir taktik dondurur.
Taktigi uygulayan (adim adim yuruyus, rakibe nisan alma) yuruyus kontrolcusudur.
"""

import math
import os
import random

# Modelin secebilecegi taktikler
EYLEMLER = [
    'charge',        # rakibin uzerine dogrudan yuru
    'flank left',    # rakibin soluna dogru kavis cizerek yaklas (yandan gir)
    'flank right',   # rakibin sagina dogru kavis cizerek yaklas
    'push',          # kollar onde, rakibi it
    'dodge left',    # rakibe bakarak sola yan adim (kac)
    'dodge right',   # rakibe bakarak saga yan adim
    'go center',     # ring ortasina don (kenardan uzaklas)
    'explore',       # rakip yerdeyken ringde gez, alan puanini buyut
]
AYIRAC = ' tactic:'
TAKTIK_SURUMU = 'taktik-v2'      # egitilmis modelin bu taktik listesiyle egitildigini gosterir

VARSAYILAN_MODEL = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                '..', '..', 'models', 'babylm-gures')

# Egitilmis model (377 MB) GitHub'in dosya sinirini astigi icin deponun "Releases" bolumunde duruyor.
# Bilgisayarda yoksa ilk calistirmada oradan otomatik indirilir.
MODEL_URL = 'https://github.com/bettwk/robot-guresi-yarismasi/releases/download/model-v1/'
MODEL_DOSYALARI = ['config.json', 'generation_config.json', 'tokenizer.json',
                   'tokenizer_config.json', 'taktik_surumu.txt', 'model.safetensors']


def modeli_hazirla(klasor=None):
    """Model bilgisayarda yoksa GitHub Release'ten indirir. Basariliysa True dondurur."""
    import shutil
    import urllib.request
    klasor = klasor or VARSAYILAN_MODEL
    eksik = [d for d in MODEL_DOSYALARI if not os.path.isfile(os.path.join(klasor, d))]
    if not eksik:
        return True
    os.makedirs(klasor, exist_ok=True)
    print('Egitilmis LLM modeli bulunamadi, GitHub Release\'ten indiriliyor (~380 MB, bir kez yapilir)...')
    try:
        for dosya in eksik:
            hedef = os.path.join(klasor, dosya)
            gecici = hedef + '.%d.indiriliyor' % os.getpid()   # iki robot ayni anda indirirse karismasin
            with urllib.request.urlopen(MODEL_URL + dosya, timeout=60) as yanit, open(gecici, 'wb') as f:
                shutil.copyfileobj(yanit, f, length=1 << 20)
            os.replace(gecici, hedef)
            print('  indirildi:', dosya)
        return True
    except Exception as hata:
        print('Model indirilemedi:', hata)
        return False


def ring_bolgesi(m):
    """Ringin merkezine gore konum: m = max(|x|, |y|) (ring yaricapi 1 m)."""
    if m < 0.4:
        return 'center'
    if m < 0.7:
        return 'middle'
    return 'edge'


def durum_metni(aci, mesafe, tarz, bolge, rakip_yerde=False):
    """Robotun durumunu modelin okuyacagi cumleye cevirir.
    aci > 0: rakip solda, < 0: sagda (derece). bolge: 'center' | 'middle' | 'edge'.
    rakip_yerde: rakip dusmus mu."""
    stil = 'aggressive' if tarz == 'saldirgan' else 'evasive'
    a = int(round(aci / 10.0)) * 10
    if a == 0:
        yon = 'ahead'
    elif a > 0:
        yon = 'left %d deg' % a
    else:
        yon = 'right %d deg' % (-a)
    durum = 'down, ' if rakip_yerde else ''
    return 'wrestler style: %s. ring: %s. opponent: %s%s, %.1f m.%s' % (stil, bolge, durum, yon, mesafe, AYIRAC)


def tokenizer_yukle(klasor):
    """BabyLM tokenizer'ini dogrudan tokenizer.json dosyasindan yukler."""
    from transformers import PreTrainedTokenizerFast
    return PreTrainedTokenizerFast(tokenizer_file=os.path.join(klasor, 'tokenizer.json'),
                                   bos_token='<s>', eos_token='</s>',
                                   unk_token='<unk>', pad_token='<pad>')


def model_uyumlu_mu(klasor=None):
    """Egitilmis model bu taktik listesiyle mi egitildi?"""
    yol = os.path.join(klasor or VARSAYILAN_MODEL, 'taktik_surumu.txt')
    try:
        with open(yol) as f:
            return f.read().strip() == TAKTIK_SURUMU
    except OSError:
        return False


class Beyin:
    def __init__(self, model_klasoru=None, model=None, tok=None):
        import torch
        from transformers import AutoModelForCausalLM
        self.torch = torch
        klasor = model_klasoru or VARSAYILAN_MODEL
        self.tok = tok if tok is not None else tokenizer_yukle(klasor)
        self.model = model if model is not None else AutoModelForCausalLM.from_pretrained(klasor)
        self.model.eval()
        self.pad = self.tok.pad_token_id if self.tok.pad_token_id is not None else 0
        # Taktikler ozel token (<s>) olmadan kodlanir; prompt'un sonuna eklenince tek parca metinle ayni olur
        self.aday_idleri = [self.tok.encode(e + '.', add_special_tokens=False) for e in EYLEMLER]
        # Durum cumlesi ayriktir (aci 10 derece, mesafe 0.1 m adimli), ayni durum mac boyunca tekrar tekrar
        # gelir. Modelin puanlari her durum icin bir kez hesaplanip saklanir: tekrar eden kararlar ~0 ms.
        self.onbellek = {}
        self.isabet = 0
        self.hesaplama = 0

    def onbellekte_mi(self, prompt):
        return prompt in self.onbellek

    def puanla(self, prompt):
        """Her taktik icin modelin verdigi toplam log-olasilik (onbellekli)."""
        if prompt in self.onbellek:
            self.isabet += 1
            return self.onbellek[prompt]
        self.hesaplama += 1
        puanlar = self._puanla(prompt)
        self.onbellek[prompt] = puanlar
        return puanlar

    def _puanla(self, prompt):
        torch = self.torch
        p_ids = self.tok.encode(prompt)                 # basinda <s> var
        seqs = [p_ids + c for c in self.aday_idleri]
        L = max(len(s) for s in seqs)
        input_ids = torch.tensor([s + [self.pad] * (L - len(s)) for s in seqs])
        attn = torch.tensor([[1] * len(s) + [0] * (L - len(s)) for s in seqs])
        with torch.no_grad():
            logits = self.model(input_ids=input_ids, attention_mask=attn).logits
        logp = torch.log_softmax(logits.float(), dim=-1)
        puanlar = []
        for i, c in enumerate(self.aday_idleri):
            toplam = 0.0
            for j, t in enumerate(c):
                toplam += logp[i, len(p_ids) + j - 1, t].item()
            puanlar.append(toplam)
        return puanlar

    def sec(self, prompt, ornekle=False):
        """En olasi taktigi dondur. ornekle=True ise olasiliga gore rastgele sec (cesitlilik)."""
        puanlar = self.puanla(prompt)
        if not ornekle:
            return EYLEMLER[max(range(len(puanlar)), key=lambda i: puanlar[i])]
        m = max(puanlar)
        agirlik = [math.exp(p - m) for p in puanlar]
        return random.choices(EYLEMLER, weights=agirlik)[0]
