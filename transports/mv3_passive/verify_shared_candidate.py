"""Verify the exact new distribution closure, without touching host or live state."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import zipfile

from transports.mv3_passive.build_v017_candidate import CONTROLLER, SHARED_CORE, PAYLOAD, git_blob, pinned_source

def verify(path, commit):
    expected={"extension-payload/"+name for name in PAYLOAD}
    expected|={"controller-delta/"+name for name in CONTROLLER+SHARED_CORE}
    expected.add("DEPLOYMENT.md")
    with zipfile.ZipFile(path) as z, tempfile.TemporaryDirectory() as td:
        root=Path(td)
        names=z.namelist()
        assert len(names)==len(set(names)) and set(names)==expected|{"release-index.json"}
        index=json.loads(z.read("release-index.json"))
        assert index["source_commit"]==commit
        assert index["status"]=="CANDIDATE_NOT_DEPLOYABLE_LIVE"
        assert index["controller_mode"]=="MANUAL_ONLY_AND_FIXTURE_ONLY"
        assert set(index["sha256"])==set(index["archive_source_git_blobs"])==expected
        assert set(index["controller_paths"])==set(CONTROLLER+SHARED_CORE)
        for name in expected:
            data=z.read(name)
            assert hashlib.sha256(data).hexdigest()==index["sha256"][name]
            assert git_blob(data)==index["archive_source_git_blobs"][name]
            if name.startswith("extension-payload/"):
                source="transports/mv3_passive/"+name.split("/",1)[1]
                assert git_blob(data)==PAYLOAD[name.split("/",1)[1]]
            elif name.startswith("controller-delta/"):
                source=name.split("/",1)[1]
            else:
                source="tasks/CC-A4-V017-Deployment.md"
            pin=subprocess.check_output(["git","rev-parse",commit+":"+source],text=True).strip()
            assert pin==git_blob(data)
            dst=root/name
            dst.parent.mkdir(parents=True,exist_ok=True)
            dst.write_bytes(data)
        # Import exclusively from the extracted public package, no checkout
        # on PYTHONPATH, no browser/dispatcher/service or DB initialization.
        env=dict(os.environ)
        env.pop("PYTHONPATH",None)
        env.pop("PYTHONHOME",None)
        controller=root/"controller-delta"
        code="""import importlib, pathlib
root=pathlib.Path.cwd()
names=['command_center','cooperative','turn_budget','agent_monitor','cc_requests','agent_control',
       'send_message','resume_agent','operator_panel','chat_lifecycle','generation_ingress','self_address',
       'generation_turns','cc_monitor_adapter','cc_mv3_bridge','cc_shared_transport','cc_receipt_source','context_telemetry',
       'telemetry_reporting','transports.cc_a2','transports.mv3_registered.bridge',
       'transports.mv3_roundtrip.bridge','transports.mv3_passive.run_temporary',
       'transports.mv3_passive.run_samewindow','transports.mv3_passive.stage_v017',
       'transports.mv3_passive.stage_shared_controller']
for n in names:
    mod=importlib.import_module(n)
    assert pathlib.Path(mod.__file__).resolve().is_relative_to(root),n
print('EXTRACTED_CONTROLLER_IMPORTS_PASS='+str(len(names)))
"""
        subprocess.run([sys.executable,"-B","-c",code],cwd=controller,env=env,check=True)
        assert not list(root.rglob("*.sqlite3"))
        assert not list(root.rglob("local.json"))
        assert not list(root.rglob("routes.js"))
        assert not list(root.rglob("config.js"))
        # The previous 151-case Windows regression did not include these
        # changed scoped-admission surfaces. Run the existing tests from
        # this exact source pin against the EXTRACTED package, not checkout
        # modules. Test files are disposable and never enter the archive.
        suites=("test_agent_control","test_generation_ingress",
                "test_ingress_surface_integration","test_lifecycle_telemetry_integration",
                "test_self_address","test_cc_receipt_source","test_cooperative")
        for module in suites+("test_chat_lifecycle","test_agent_monitor","test_command_center","test_turn_cycle"):
            name=module+".py"
            (controller/name).write_bytes(pinned_source(name,commit))
        subprocess.run([sys.executable,"-B","-m","unittest","-v",*suites],
                       cwd=controller,env=env,check=True)
        print("EXTRACTED_SCOPED_ADMISSION_REGRESSION_PASS")
    print("SHARED_CONTROLLER_ARCHIVE_PIN_AND_CLOSURE_PASS")
    print("NO_INSTALL_OR_RELOAD")

if __name__=="__main__":
    verify(Path(sys.argv[1]),sys.argv[2])
