import base64
import unittest

import numpy as np
from havadrm.analysis.anomali import basinc_kod, harita_kod


class BasincTest(unittest.TestCase):
    def test_sira_ve_birim(self):
        p = np.array([[999.22, 1023.98], [1015.59, 1001.18]])
        raw = base64.b64decode(basinc_kod(p, np.zeros_like(p)))
        self.assertEqual(np.frombuffer(raw, dtype="<u2").tolist(), [9992,10240,10156,10012])

    def test_maske(self):
        p = np.array([1010, np.nan, 1015, np.inf, -1])
        raw = base64.b64decode(basinc_kod(p,[True,False,False,False,False]))
        self.assertEqual(np.frombuffer(raw, dtype="<u2").tolist(), [0,0,10150,0,0])

    def test_sicaklik_ve_yukseklik(self):
        arr = np.array([[-8.1, 2.45, np.nan], [1, 3, 8]])
        raw = base64.b64decode(harita_kod(arr, 10, [[False,True,False],[False,False,False]]))
        self.assertEqual(np.frombuffer(raw, dtype="<i2").tolist(), [-81,-32768,-32768,10,30,80])
        raw = base64.b64decode(harita_kod([5480,5520,5521.7], 1))
        self.assertEqual(np.frombuffer(raw,dtype="<i2").tolist(), [5480,5520,5522])
