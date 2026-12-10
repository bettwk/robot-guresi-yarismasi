"""BabyLM modelini gures TAKTIKLERI uzerine ince ayar (fine-tuning) ile egitir.

Girdi : models/babylm        (Hugging Face'ten indirilen hazir BabyLM GPT-2 modeli)
        llm/train.txt, llm/val.txt  (veri_uret.py ciktisi)
Cikti : models/babylm-gures  (robotun kullanacagi egitilmis model)
        llm/egitim_sonucu.txt (rapor icin: dogruluk ve kayip degerleri)

Bellek ve sure icin modelin sadece son katmanlari egitilir; alttaki katmanlar
(dil bilgisi) donduruluyor. Kayip (loss) sadece taktik kelimeleri uzerinden hesaplanir.
"""

import os
import random
import sys
import time

import torch
from transformers import AutoModelForCausalLM

BURASI = os.path.dirname(os.path.abspath(__file__))
KOK = os.path.join(BURASI, '..')
sys.path.append(os.path.join(KOK, 'controllers', 'utils'))
from llm_beyin import AYIRAC, TAKTIK_SURUMU, Beyin, tokenizer_yukle  # noqa: E402

GIRDI = os.path.join(KOK, 'models', 'babylm')
CIKTI = os.path.join(KOK, 'models', 'babylm-gures')
EGITILEN_KATMAN = 4
EPOCH = 1
BATCH = 32
LR = 2e-4

torch.manual_seed(0)
random.seed(0)
torch.set_num_threads(os.cpu_count() or 4)

rapor = []


def yaz(*parcalar):
    satir = ' '.join(str(p) for p in parcalar)
    print(satir, flush=True)
    rapor.append(satir)


tok = tokenizer_yukle(GIRDI)
model = AutoModelForCausalLM.from_pretrained(GIRDI)
pad = tok.pad_token_id
eos = tok.eos_token_id

# Alt katmanlari dondur, sadece son katmanlari ve son normalizasyonu egit
for p in model.parameters():
    p.requires_grad = False
for blok in model.transformer.h[-EGITILEN_KATMAN:]:
    for p in blok.parameters():
        p.requires_grad = True
for p in model.transformer.ln_f.parameters():
    p.requires_grad = True
yaz('toplam parametre: %.1fM, egitilen: %.1fM' %
    (sum(p.numel() for p in model.parameters()) / 1e6,
     sum(p.numel() for p in model.parameters() if p.requires_grad) / 1e6))


def kodla(satir):
    prompt, taktik = satir.rsplit(AYIRAC, 1)
    p_ids = tok.encode(prompt + AYIRAC)
    e_ids = tok.encode(taktik.strip(), add_special_tokens=False) + [eos]
    return p_ids + e_ids, [-100] * len(p_ids) + e_ids


def yigin(ornekler):
    L = max(len(x) for x, _ in ornekler)
    ids = torch.tensor([x + [pad] * (L - len(x)) for x, _ in ornekler])
    lab = torch.tensor([y + [-100] * (L - len(y)) for _, y in ornekler])
    att = torch.tensor([[1] * len(x) + [0] * (L - len(x)) for x, _ in ornekler])
    return ids, att, lab


def oku(ad):
    with open(os.path.join(BURASI, ad)) as f:
        return [s.strip() for s in f if s.strip()]


def dogruluk(satirlar, n=300):
    """Deterministik ornekler (rastgele kacma icermeyen) uzerinde model, kuralli ogretmenle ayni taktigi mi seciyor?"""
    model.eval()
    beyin = Beyin(model=model, tok=tok)
    dogru = toplam = 0
    for s in satirlar:
        prompt, taktik = s.rsplit(AYIRAC, 1)
        taktik = taktik.strip().rstrip('.')
        if 'evasive' in prompt and taktik in ('push', 'dodge left', 'dodge right'):
            continue  # bu durumda ogretmen de rastgele seciyor
        toplam += 1
        dogru += beyin.sec(prompt + AYIRAC) == taktik
        if toplam >= n:
            break
    model.train()
    return dogru / max(1, toplam)


train = [kodla(s) for s in oku('train.txt')]
val_satir = oku('val.txt')
yaz('egitimden once dogruluk: %.2f' % dogruluk(val_satir, 100))

opt = torch.optim.AdamW([p for p in model.parameters() if p.requires_grad], lr=LR)
adim_sayisi = EPOCH * (len(train) // BATCH)
sched = torch.optim.lr_scheduler.LambdaLR(opt, lambda a: max(0.05, 1 - a / adim_sayisi))
model.train()
t0 = time.time()
adim = 0
for ep in range(EPOCH):
    random.shuffle(train)
    for i in range(0, len(train) - BATCH + 1, BATCH):
        ids, att, lab = yigin(train[i:i + BATCH])
        kayip = model(input_ids=ids, attention_mask=att, labels=lab).loss
        kayip.backward()
        opt.step()
        sched.step()
        opt.zero_grad()
        adim += 1
        if adim % 20 == 0:
            yaz('adim %d/%d  kayip %.4f  (%.0f sn)' % (adim, adim_sayisi, kayip.item(), time.time() - t0))

yaz('egitimden sonra dogruluk: %.2f' % dogruluk(val_satir))
model.save_pretrained(CIKTI)
tok.save_pretrained(CIKTI)
with open(os.path.join(CIKTI, 'taktik_surumu.txt'), 'w') as f:
    f.write(TAKTIK_SURUMU)
with open(os.path.join(BURASI, 'egitim_sonucu.txt'), 'w') as f:
    f.write('\n'.join(rapor) + '\n')
print('KAYDEDILDI:', CIKTI, flush=True)
