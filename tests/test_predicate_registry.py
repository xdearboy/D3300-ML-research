import os,sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"tools"))
import d3300_predicate_registry as registry
FW=Path(os.environ.get("D3300_FIRMWARE",""))
@unittest.skipUnless(FW.is_file(),"D3300_FIRMWARE not available")
class RegistryTests(unittest.TestCase):
    def test_exact_registry_inventory(self):
        data=FW.read_bytes();result=registry.analyze(data);self.assertTrue(registry.verify(result))
        self.assertIn("syntactic",result["warning"])
        records={item["index"]:item["candidate_ids"] for item in result["records"]}
        self.assertNotIn(49,records)  # adjacent helpers must not leak into this entry
        self.assertEqual(records[120],["0x0029","0x0601","0x0621"])
        spans=registry.function_spans(data)
        self.assertEqual(spans[6],(0x90253330,0x90253370))
        self.assertEqual(spans[49],(0x9025238E,0x902523B4))
if __name__=="__main__":unittest.main()
