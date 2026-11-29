import os,sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"tools"))
import d3300_rom_predicate_matrix as matrix
FW=Path(os.environ.get("D3300_FIRMWARE",""))
@unittest.skipUnless(FW.is_file(),"D3300_FIRMWARE not available")
class MatrixTests(unittest.TestCase):
    def test_exact_static_matrix(self):
        result=matrix.analyze(FW.read_bytes());self.assertTrue(matrix.verify(result))
        self.assertIn(63,result["never_enabled_indices"]);self.assertIn(64,result["never_enabled_indices"])
if __name__=="__main__":unittest.main()
