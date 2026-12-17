"""Offline pre-bind permutations only; not a scheduler, wire capture or cold boot."""
import hashlib
import importlib.util
import os
import sys
import unittest
from copy import deepcopy
from itertools import permutations
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))

from d3300_thumb_caption_probe import exact_image
from d3300_unicorn_info_jfbs import Launch, SYS_PORT
from d3300_unicorn_info_kr_record import MESSAGE, RAM
from d3300_unicorn_info_resume import rollout
from d3300_unicorn_info_rx import INFO, K_WAKE
from d3300_unicorn_info_start_event import pack, word
from d3300_unicorn_info_sysc import ACTIVATE, Bind


class PreBindOrder(unittest.TestCase):
    @unittest.skipUnless(os.getenv("D3300_VERIFY_KR_ORDERS") == "1"
                         and os.getenv("D3300_B_FIRMWARE") and importlib.util.find_spec("unicorn"),
                         "slow: set D3300_VERIFY_KR_ORDERS=1 and D3300_B_FIRMWARE with Unicorn")
    def test_four_fixed_records_before_port_bind(self):
        data = Path(os.environ["D3300_B_FIRMWARE"]).read_bytes()
        exact_image(data)
        base = Bind(data)
        base.start()
        base.init_switches()
        base.boot_rx()
        base.boot_opno()
        base.prepare()
        launch = Launch(data)
        launch.before_sysc()

        prefixes, tails, packets = set(), set(), set()
        for order in permutations((45, 24, 3, 17)):
            with self.subTest(order=order):
                p, jf = deepcopy(base), deepcopy(launch)
                p.order = order
                p.preinit(MESSAGE)
                self.assertEqual(tuple(p.handled), order)
                self.assertEqual(p.rx_posts.count((K_WAKE, 1)), 1)
                # OPNO updates change order even when deferred SYSC packets do not.
                expected = (53, 57, 42, 58) if order.index(3) < order.index(17) else (42, 58, 53, 57)
                self.assertEqual(tuple(i for _, i, _ in p.events if i), expected)
                msgs = p.messages(SYS_PORT)
                self.assertEqual([word(m, 4) for m in msgs[:3]], [0, 3, 12])
                packets.add(tuple(msgs))
                jf.messages.append(p.posts[-1])
                jf.after_sysc()
                self.assertEqual(jf.release_key(0), 0x54)
                summary = {"field": INFO[0], "44": p.mem.read(RAM+60, 4, 0)}
                out = rollout(p, summary, msgs[2], "preinit", jf.messages[-1][1], ACTIVATE)
                self.assertEqual((out["controller_modes"], out["foreground_stop"]), ([9, 1], "0x901FAE8E"))
                # The aggregate system trace includes modeled handoffs but not the JFBS trace.
                k = p.trace.index(0x902415C4)
                prefixes.add(hashlib.sha256(pack(*p.trace[:k])).digest())
                tails.add(pack(*p.trace[k:]))

        self.assertEqual(len(prefixes), 24)
        self.assertEqual((len(packets), len(tails)), (1, 1))
        self.assertEqual(len(tails.pop()), 46233 * 4)


if __name__ == "__main__":
    unittest.main()
