import os,sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"tools"))
import d3300_predicate_registry as registry
FW=Path(os.environ.get("D3300_FIRMWARE",""))
@unittest.skipUnless(FW.is_file(),"D3300_FIRMWARE not available")
class RegistryTests(unittest.TestCase):
    def test_exact_registry_inventory(self):
        result=registry.analyze(FW.read_bytes());self.assertTrue(registry.verify(result))
        self.assertIn("syntactic",result["warning"])
if __name__=="__main__":unittest.main()
