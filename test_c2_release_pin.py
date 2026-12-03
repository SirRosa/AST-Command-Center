"""Independent D2 release-continuity check: exact Git commit identity only."""
import unittest
from transports.mv3_passive import stage_shared_controller as stage
from transports.mv3_passive import test_stage_shared_controller as fixtures

class ExactCommitIdentity(unittest.TestCase):
    def test_git_replacement_does_not_change_exact_release_pins(self):
        fixture=fixtures.ControllerStagingTests()
        self.addCleanup(fixture.doCleanups)
        fixture.setUp()
        name="operator_panel.py"
        actual=stage.git_blob(fixture.git("show",fixture.new+":"+name))
        old=stage.git_blob(fixture.git("show",fixture.old+":"+name))
        self.assertNotEqual(actual,old)
        # Standard local Git replace ref, confined to the disposable test repo.
        fixture.git("replace",fixture.new,fixture.old)
        self.assertEqual(fixture.git("rev-parse",fixture.new+"^{commit}").decode().strip(),fixture.new)
        self.assertEqual(stage._git_pins(fixture.repo,fixture.new,(name,))[name],
                         actual,"REPLACEMENT_CHANGED_EXACT_COMMIT_PIN")
        # A reviewed candidate must still stage against its actual commit,
        # not the local replacement; exact prior rollback bytes retained.
        out=fixture.prepare()
        self.assertEqual((out/"candidate"/name).read_bytes(),b"new public operator")
        self.assertEqual((out/"rollback"/name).read_bytes(),b"old public file operator_panel.py")

if __name__=="__main__":
    unittest.main()
