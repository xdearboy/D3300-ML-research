import os,sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"tools"))
import d3300_state_route_analyzer as routes
FW=Path(os.environ.get("D3300_FIRMWARE",""))

@unittest.skipUnless(FW.is_file(),"D3300_FIRMWARE not available")
class RouteTests(unittest.TestCase):
    def test_005a_fourteen_states_reduce_to_two_routes(self):
        result=routes.analyze(FW.read_bytes())
        self.assertTrue(routes.verify(result))
        self.assertEqual(result["route_count"],2)
        self.assertEqual(result["independent_boolean_consumer"]["terminal_check"],
                         "0x90254064 cmp r0, #1")
        self.assertEqual(result["initial_ram_table"]["ram_destination"], "0x101264A0")
        self.assertEqual(result["initial_ram_table"]["containing_registry"]["entry_count"], 123)
        self.assertEqual(result["initial_ram_table"]["selected_indices"], [63, 64])
        self.assertEqual(result["initial_ram_table"]["dispatcher"]["address"], "0x90251A1E")
        self.assertEqual(result["initial_ram_table"]["dispatcher"]["mutation_safety"], "unproven")
        self.assertEqual(len(result["initial_ram_table"]["dispatcher"]["direct_callers"]), 5)
        self.assertEqual([x["storage"] for x in result["initial_ram_table"]["dispatcher"]["selection_matrices"]],
                         ["runtime RAM", "runtime RAM", "ROM"])

if __name__=="__main__":unittest.main()
