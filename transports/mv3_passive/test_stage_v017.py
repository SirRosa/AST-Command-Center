"""Exercise the actual V016 -> V017 -> V016 file update on an isolated copy."""
from pathlib import Path
from tempfile import TemporaryDirectory
import hashlib
import subprocess
import unittest

from transports.mv3_passive.build_v017_candidate import EXT, ROOT, V016, PAYLOAD, git_blob
from transports.mv3_passive.stage_v017 import stage, rollback

OLD_COMMIT="3d2599a5a790683258c69a0d0c65ade67c13fccf"


class StageV017Test(unittest.TestCase):
    def test_exact_upgrade_and_rollback(self):
        with TemporaryDirectory() as td:
            root=Path(td)/"fixture"
            ext=root/"extension"
            ext.mkdir(parents=True)
            for name,pin in V016.items():
                data=subprocess.check_output(["git","-C",str(ROOT),"show",
                    OLD_COMMIT+":transports/mv3_passive/"+name])
                self.assertEqual(git_blob(data),pin)
                (ext/name).write_bytes(data)
            protected={ext/"routes.js":b"synthetic routes fixture",
                       ext/"config.js":b"synthetic config fixture",
                       root/"local.json":b"synthetic pairing fixture"}
            for p,b in protected.items():p.write_bytes(b)
            backup=stage(EXT,root)
            self.assertTrue(all(git_blob((ext/n).read_bytes())==h for n,h in PAYLOAD.items()))
            self.assertTrue(all(git_blob((backup/n).read_bytes())==h for n,h in V016.items()))
            self.assertTrue(all(p.read_bytes()==b for p,b in protected.items()))
            with self.assertRaises(RuntimeError):stage(EXT,root)
            rollback(root)
            self.assertTrue(all(git_blob((ext/n).read_bytes())==h for n,h in V016.items()))
            self.assertFalse((ext/"temporary_tabs.js").exists())
            self.assertTrue(all(p.read_bytes()==b for p,b in protected.items()))


if __name__=="__main__":
    unittest.main()
