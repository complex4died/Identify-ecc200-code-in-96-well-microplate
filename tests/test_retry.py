import csv
import hashlib
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "code"))
from test_grid import barcode, plate
from batch import consensus
from review import apply_review
from function.def_grid import map_to_plate
from function.def_output import save_plate, STATUS_NAMES
from function.def_crop import crop_well
from function.def_obb import rectify, rebuild
from function.def_retry import recognize, record_hit, resolve_retries, scan_dmtx
from function.def_review import save_review

CORNERS = [[100,100],[200,100],[200,200],[100,200]]


def small(records=()):
    return map_to_plate(records, rows=2, cols=2, corners=CORNERS)


def frame(label, missing=()):
    mapping = map_to_plate(plate(missing))
    mapping.photo_hash = label
    return mapping


class RetryTests(unittest.TestCase):
    def test_repeat_same_method_and_neighbor_do_not_confirm(self):
        m = small()
        w = m.wells[0]
        for _ in range(2):
            record_hit(m, w, (50,50), (50,50), "x", "same")
        record_hit(m, w, (50,50), (86,50), "x", "other")
        record_hit(m, w, (50,50), (150,50), "neighbor", "third")
        resolve_retries(m)
        self.assertEqual((w.status,w.sample_id,w.candidates), ("single_hit","",["x"]))

    def test_transform_and_dmtx_bottom_origin(self):
        from types import SimpleNamespace
        m = small()
        w = m.wells[0]
        record_hit(m,w,(0,0),(180,180),"x","rot",np.array([[1,0,-80],[0,1,-80]]))
        obj = SimpleNamespace(rect=(90,189,20,20),data=b"x")
        scan_dmtx(w,m,np.zeros((300,300,3),np.uint8),(0,0),lambda *a, **kw:[obj])
        resolve_retries(m)
        self.assertEqual((w.status,w.sample_id),("recovered","x"))
        self.assertEqual(len(w.retry_hits["x"]),3)

    def test_duplicate_new_and_original_and_outside(self):
        m=small([barcode(100,100,"known"),barcode(450,450,"outside")])
        for w, key in zip(m.wells[1:],["known","outside","ok"]):
            w.retry_hits[key]={"a","b"}
        resolve_retries(m)
        self.assertEqual([w.sample_id for w in m.wells],["known","","","ok"])
        self.assertEqual([w.status for w in m.wells],["decoded","duplicate","duplicate","recovered"])

    def test_duplicate_retries_and_conflicting_candidates(self):
        m=small()
        for w in m.wells[:2]:
            w.retry_hits["x"]={"a","b"}
        m.wells[2].retry_hits={"z":{"a","b"},"y":{"dmtx/gray"}}
        resolve_retries(m)
        self.assertEqual([w.status for w in m.wells],["duplicate","duplicate","conflict","unread"])
        self.assertFalse(any(w.sample_id for w in m.wells))

    def test_border_padding_preserves_coordinates(self):
        w=small().wells[0]
        w.center=(1,2)
        crop, origin=crop_well(np.zeros((20,20,3),np.uint8),w,10)
        self.assertEqual(origin,(-9,-8))
        self.assertEqual(crop.shape,(20,20,3))
        self.assertEqual(crop[10,10,0],0)
        self.assertEqual(crop[0,0,0],240)

    def test_no_retry_blank_manual_plate(self):
        m=recognize(np.full((300,300,3),255,np.uint8),2,2,CORNERS,retry=False)
        self.assertEqual([w.status for w in m.wells],["unread"]*4)

    def test_rescue_uses_extra_geometry_only(self):
        with patch("function.def_retry.decode_ecc200",side_effect=[[],plate()]), \
                patch("function.def_retry.retry_crop"):
            m=recognize(np.full((950,1350,3),255,np.uint8))
        self.assertEqual(m.mode,"auto_rescue")
        self.assertTrue(all(not w.sample_id for w in m.wells))

    def test_real_fixture_smoke(self):
        photo=ROOT/"datas/simulation_real_1.jpg"
        if not photo.exists():
            self.skipTest("未提供实拍样例")
        m=recognize(cv2.imread(str(photo)))
        ids=[w.sample_id for w in m.wells if w.sample_id]
        self.assertEqual(len(ids),len(set(ids)))
        self.assertGreaterEqual(len(ids),85)
        self.assertFalse(any(w.sample_id for w in m.wells[-6:]))
        self.assertTrue(any(w.status=="recovered" for w in m.wells))

    def test_obb_diamond_and_rebuild(self):
        crop=rectify(np.zeros((200,200,3),np.uint8),[[100,10],[190,100],[100,190],[10,100]])
        self.assertEqual(crop.shape,(224,224,3))
        pattern=np.full((12,12),255,np.uint8)
        pattern[:,0]=pattern[-1,:]=pattern[0,::2]=pattern[1::2,-1]=0
        binary=cv2.resize(pattern,(120,120),interpolation=cv2.INTER_NEAREST)
        self.assertTrue(any(p.shape==(160,160) for p in rebuild(binary)))
        self.assertFalse(list(rebuild(np.full_like(binary,255))))


class ReviewTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root=Path(temp.name)
        m=small([barcode(100,100,"known")])
        image=np.zeros((300,300,3),np.uint8)
        self.source,_=save_plate(self.root/"plate.png",image,m)
        self.report=save_review(image,m,self.source,STATUS_NAMES,True)
        self.digest=hashlib.sha256(self.source.read_bytes()).hexdigest()
        self.record={"sha256":self.digest,"operator":"测试",
                     "changes":[{"well":"A2","action":"manual","value":"00123"},
                                {"well":"B1","action":"empty","value":""}]}

    def test_review_audit_and_matrix(self):
        self.assertEqual(self.report.read_text(encoding="utf-8").count("<article "),3)
        self.assertEqual(len(list(self.root.glob("plate_crops/*.png"))),4)
        out=self.root/"review"
        self.assertEqual(apply_review(self.source,self.record,out),1)
        with (out/"reviewed_matrix.csv").open(encoding="utf-8-sig") as f:
            self.assertEqual(list(csv.reader(f))[1],["A","known","00123"])
        with (out/"reviewed.csv").open(encoding="utf-8-sig") as f:
            rows=list(csv.DictReader(f))
        self.assertEqual([r["status"] for r in rows],["decoded","manual","empty","unread"])
        self.assertEqual(rows[1]["reviewer"],"测试")
        self.assertEqual(hashlib.sha256(self.source.read_bytes()).hexdigest(),self.digest)
        with self.assertRaises(FileExistsError):
            apply_review(self.source,self.record,out)

    def test_review_rejects_mismatch_duplicate_and_overwrite(self):
        for change in [{"well":"A1"},{"value":"known"},{"action":"empty"},{"value":"=1"}]:
            record={**self.record,"changes":[{**self.record["changes"][0],**change}]}
            with self.assertRaises(ValueError):
                apply_review(self.source,record,self.root/"bad")
        with self.assertRaises(ValueError):
            apply_review(self.source,{**self.record,"sha256":"wrong"},self.root/"bad")
        self.assertFalse((self.root/"bad").exists())

    def test_no_cross_plate_or_repeated_frame(self):
        a,b=frame("one"),frame("two")
        with self.assertRaises(ValueError):
            consensus([a,a])
        for w in b.wells:
            w.results[0].text="new"+w.name
        with self.assertRaises(ValueError):
            consensus([a,b])

    def test_two_frames_agree_one_conflicts(self):
        a,b,c=frame("a"),frame("b",["A2"]),frame("c",["A2"])
        c.wells[0].results[0].text="other"
        rows=consensus([a,b,c])
        self.assertEqual([r[2] for r in rows[:3]],["conflict","insufficient","confirmed"])
        self.assertEqual([r[1] for r in rows[:3]],["","","A3"])
