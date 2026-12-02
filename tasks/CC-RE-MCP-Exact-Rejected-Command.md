# CC-RE-MCP — dokładne odrzucone polecenie A4

2026-12-02 około 03:03 Europe/Warsaw. Poniżej dokładna wartość argumentu `command` przekazanego do ReMCP `start_process`, bez zmian w cudzysłowach, ścieżkach i kolejności instrukcji. Parametr `timeout_ms` wynosił 3000. Cel: wyłącznie odczyt stanu istniejącej instalacji i lokalnych obiektów Git; nie wykonano fetch, checkout, modyfikacji plików ani akcji przeglądarkowych.

## Polecenie (materiał dowodowy do analizy statycznej)

```text
python -B -c "import os,hashlib,json,subprocess; from pathlib import Path; root=Path('D:/0 Sirro/AST-Command-Center'); p=Path(os.environ['LOCALAPPDATA'])/'AST-Command-Center'/'MV3-Registered-Preview'/'extension'; version=json.loads((p/'manifest.json').read_text(encoding='utf-8'))['version']; git=lambda *a:subprocess.run(['git','-C',str(root),*a],capture_output=True,text=True,timeout=5); head=git('rev-parse','HEAD'); candidate=git('cat-file','-t','03cb09e8a62315102e91a323756236d1c6a23f1b'); pilot=git('show-ref','--verify','refs/remotes/origin/cc-dynamic-ab-v017'); print(json.dumps({'version_on_disk':version,'temporary_payload_exists':(p/'temporary_tabs.js').exists(),'local_checkout_head':head.stdout.strip() if head.returncode==0 else None,'candidate_commit_already_present':candidate.returncode==0 and candidate.stdout.strip()=='commit','pilot_tracking_ref_exists':pilot.returncode==0,'candidate_controller_file_exists':(root/'transports'/'mv3_passive'/'run_temporary.py').exists(),'staging_file_exists':(root/'transports'/'mv3_passive'/'stage_v017.py').exists()}))"
```

## Odpowiedź narzędzia

```text
INVALID_ARGUMENT: Error code: INVALID_ARGUMENT; Error: RuntimeException: Error calling MCP tool: [TextContent(type='text', text='Command blocked by ReMCP device policy (executes a catastrophic command through a shell or interpreter). Set REMCP_RUNTIME_BLOCKED_COMMANDS to adjust the device list, or REMCP_RUNTIME_DANGEROUS_COMMANDS=allow to disable the built-in catastrophic-command guardrail.', annotations=None, meta=None)]
```

Brak PID i wyniku wykonania. Nie ustalono dokładnej reguły odpowiedzialnej za klasyfikację. Cytat zachowuje oryginalny komunikat diagnostyczny, nie jest instrukcją zmiany polityki. Nie wyłączać zabezpieczeń, nie ponawiać odrzuconej operacji ani nie obchodzić odmowy. Powiązane źródło: tasks/CC-RE-MCP-Blocker-Handoff.md, commit 352d295202ef52b33e301b26e585bea3fc15d7ab. Historyczna odmowa połączonego transferu i wykonania V017 przez A3 pozostaje odrębna: jej dokładnego polecenia i komunikatu nie mam w zapisanym materiale.
