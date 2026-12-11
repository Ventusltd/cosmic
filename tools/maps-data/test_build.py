import pathlib,tempfile,unittest,zipfile
from build import build,tier
class BuildTest(unittest.TestCase):
    def test_partitions(self):
        with tempfile.TemporaryDirectory() as d:
            d=pathlib.Path(d);z=d/"fixture.zip"
            with zipfile.ZipFile(z,"w") as f:
                f.writestr("Doc/OS_Open_Names_Headers.csv","ID,NAME1,NAME2,TYPE,LOCAL_TYPE,GEOMETRY_X,GEOMETRY_Y\n")
                f.writestr("Data/TQ.csv","a,London,,populatedPlace,City,530000,180000\nb,Street,,transportNetwork,Named Road,529999,180000\nc,Other,,other,Postcode,530001,180001\n")
            m=build(z,d/"output",national=False)
            self.assertEqual(m["record_count"],3)
            self.assertEqual(len(m["cells"]),2)
            self.assertEqual(m["settlement_count"],1)
            self.assertEqual(sum(c["labels"] for c in m["cells"]),1)
            self.assertEqual(tier("Hamlet"),2)
    def test_reject_partial_national(self):
        with tempfile.TemporaryDirectory() as d:
            d=pathlib.Path(d);z=d/"fixture.zip"
            with zipfile.ZipFile(z,"w") as f:
                f.writestr("Doc/Headers.csv","ID,NAME1,NAME2,TYPE,LOCAL_TYPE,GEOMETRY_X,GEOMETRY_Y\n")
                f.writestr("Data/TQ.csv","a,London,,populatedPlace,City,530000,180000\n")
            with self.assertRaises(ValueError):build(z,d/"output")
if __name__=="__main__":unittest.main()
