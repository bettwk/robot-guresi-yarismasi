"""Birim testleri: Webots ve torch gerekmeden calisir.

Calistirma (proje kokunde):  python -m unittest discover -s tests -v
"""
import json
import os
import shutil
import sys
import tempfile
import unittest

KOK = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
sys.path.insert(0, os.path.join(KOK, 'controllers', 'utils'))
sys.path.insert(0, os.path.join(KOK, 'test_araclari'))

import llm_beyin  # noqa: E402
from llm_beyin import AYIRAC, EYLEMLER, durum_metni, ring_bolgesi  # noqa: E402
from taktik_kurallari import kural_taktigi  # noqa: E402


class DurumMetniTesti(unittest.TestCase):
    def test_bicim(self):
        self.assertEqual(durum_metni(32, 0.83, 'saldirgan', 'middle'),
                         'wrestler style: aggressive. ring: middle. opponent: left 30 deg, 0.8 m. tactic:')

    def test_sag_ve_onde(self):
        self.assertIn('right 40 deg', durum_metni(-38, 1.0, 'kacak', 'edge'))
        self.assertIn('opponent: ahead', durum_metni(3, 1.0, 'kacak', 'edge'))

    def test_rakip_yerde(self):
        self.assertIn('opponent: down, ', durum_metni(0, 0.4, 'saldirgan', 'center', True))

    def test_stil(self):
        self.assertTrue(durum_metni(0, 1, 'kacak', 'center').startswith('wrestler style: evasive.'))

    def test_ayirac_sonda(self):
        self.assertTrue(durum_metni(0, 1, 'kacak', 'center').endswith(AYIRAC))

    def test_ring_bolgesi(self):
        self.assertEqual(ring_bolgesi(0.1), 'center')
        self.assertEqual(ring_bolgesi(0.9), 'edge')


class KuralTesti(unittest.TestCase):
    def test_rakip_yerdeyse_alan_topla(self):
        self.assertEqual(kural_taktigi(0, 0.3, 'saldirgan', 'center', True), 'explore')

    def test_kenarda_uzaksa_ortaya_don(self):
        self.assertEqual(kural_taktigi(0, 1.5, 'saldirgan', 'edge'), 'go center')

    def test_saldirgan_uzaktan_saldirir(self):
        self.assertEqual(kural_taktigi(20, 1.5, 'saldirgan', 'middle'), 'charge')

    def test_kacak_rakibin_tarafindan_dolanir(self):
        self.assertEqual(kural_taktigi(20, 1.5, 'kacak', 'middle'), 'flank left')
        self.assertEqual(kural_taktigi(-20, 1.5, 'kacak', 'middle'), 'flank right')

    def test_yakinda_iter(self):
        self.assertEqual(kural_taktigi(0, 0.3, 'kacak', 'middle'), 'push')
        self.assertEqual(kural_taktigi(0, 0.5, 'saldirgan', 'middle'), 'push')

    def test_her_karar_gecerli_taktik(self):
        for tarz in ('saldirgan', 'kacak'):
            for d in (0.2, 0.5, 0.7, 2.0):
                for bolge in ('center', 'middle', 'edge'):
                    self.assertIn(kural_taktigi(45, d, tarz, bolge), EYLEMLER)


class SahteBeyin(llm_beyin.Beyin):
    """Torch olmadan Beyin'in onbellek ve secim mantigini test eder."""
    def __init__(self, puanlar):
        self.onbellek, self.isabet, self.hesaplama = {}, 0, 0
        self._sabit = puanlar

    def _puanla(self, prompt):
        return list(self._sabit)


class BeyinTesti(unittest.TestCase):
    def test_en_yuksek_puan_secilir(self):
        puan = [-5.0] * len(EYLEMLER)
        puan[EYLEMLER.index('flank right')] = 0.0
        self.assertEqual(SahteBeyin(puan).sec('x'), 'flank right')

    def test_onbellek(self):
        b = SahteBeyin([0.0] * len(EYLEMLER))
        b.puanla('durum A')
        b.puanla('durum A')
        b.puanla('durum B')
        self.assertEqual((b.hesaplama, b.isabet), (2, 1))
        self.assertTrue(b.onbellekte_mi('durum A'))

    def test_ornekleme_gecerli(self):
        b = SahteBeyin([0.0] * len(EYLEMLER))
        for _ in range(20):
            self.assertIn(b.sec('x', ornekle=True), EYLEMLER)


class EgitimVerisiTesti(unittest.TestCase):
    def oku(self, ad):
        with open(os.path.join(KOK, 'llm', ad)) as f:
            return [s.strip() for s in f if s.strip()]

    def test_dogrulama_egitimden_ayrik(self):
        egitim = {s.rsplit(AYIRAC, 1)[0] for s in self.oku('train.txt')}
        dogrulama = [s.rsplit(AYIRAC, 1)[0] for s in self.oku('val.txt')]
        self.assertEqual(len(dogrulama), 600)
        self.assertEqual(sum(d in egitim for d in dogrulama), 0)

    def test_etiketler_kurallarla_tutarli(self):
        for s in self.oku('train.txt')[:500]:
            taktik = s.rsplit(AYIRAC, 1)[1].strip().rstrip('.')
            self.assertIn(taktik, EYLEMLER)


class DunyaTesti(unittest.TestCase):
    def oku(self, ad):
        with open(os.path.join(KOK, 'worlds', ad), encoding='utf-8') as f:
            return f.read()

    def test_resmi_dunya_orijinal(self):
        d = self.oku('wrestling.wbt')
        self.assertTrue(d.startswith('#VRML_SIM R2023b'))
        self.assertIn('WrestlingReferee', d)
        self.assertNotIn('supervisor TRUE', d)
        self.assertEqual(d.count('synchronization FALSE'), 2)

    def test_gosterim_dunyasi_kamera(self):
        self.assertNotIn('supervisor TRUE', self.oku('wrestling_llm.wbt'))


class RakipAnalizTesti(unittest.TestCase):
    def setUp(self):
        import rakip_analiz
        self.modul = rakip_analiz
        self.klasor = tempfile.mkdtemp()
        self.eski = rakip_analiz.KLASOR
        rakip_analiz.KLASOR = self.klasor

    def tearDown(self):
        self.modul.KLASOR = self.eski
        shutil.rmtree(self.klasor)

    def mac(self, ad, beyin, tohum, kazanan, sure):
        olaylar = [{'olay': 'hakem_basla', 'mac': ad, 'tohum': tohum},
                   {'olay': 'basla', 'robot': 'participant', 'beyin': beyin},
                   {'olay': 'sonuc', 'kazanan': kazanan, 'neden': 'nakavt', 'sure_sn': sure, 'coverage': [1, 0]}]
        with open(os.path.join(self.klasor, 'mac_%s.jsonl' % ad), 'w') as f:
            f.write('\n'.join(json.dumps(o) for o in olaylar) + '\n')

    def test_ayni_tohumlu_maclar_eslesir(self):
        self.mac('rakip-konum-bob_0101_1000_01', 'LLM', 'T1', 'kirmizi', 20.0)
        self.mac('rakip-konum-bob_0101_1100_01', 'KURAL', 'T1', 'kirmizi', 20.0)
        self.mac('rakip-konum-eve_0101_1000_01', 'LLM', 'T2', 'kirmizi', 30.0)
        self.mac('rakip-konum-eve_0101_1100_01', 'KURAL', 'T2', 'mavi', 25.0)
        eski_argv = sys.argv
        sys.argv = ['rakip_analiz.py', '0101_1000', '0101_1100']
        try:
            self.modul.main()
        finally:
            sys.argv = eski_argv
        with open(os.path.join(self.klasor, 'rakip_ozet_0101_1000_ve_0101_1100.txt'), encoding='utf-8') as f:
            ozet = f.read()
        self.assertIn('1/2 mac birebir ayni', ozet)
        self.assertIn('LLM   KONUM  toplam: 2/2', ozet)
        self.assertIn('KURAL KONUM  toplam: 1/2', ozet)


if __name__ == '__main__':
    unittest.main()
