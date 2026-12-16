"""Compare Chrome manifests (content_scripts) of two source trees."""
import json
import sys

for label, root in (('OLD', sys.argv[1]), ('NEW', sys.argv[2])):
    with open(root + '/manifest.json', encoding='utf-8') as fh:
        m = json.load(fh)
    cs = m.get('content_scripts', [])
    print(f'== {label}: {len(cs)} entries, version {m.get("version")}')
    for i, entry in enumerate(cs):
        print(f'  [{i}] matches={len(entry.get("matches", []))} js={entry.get("js", [])[:4]}'
              f' run_at={entry.get("run_at")} world={entry.get("world")} all_frames={entry.get("all_frames")}')
        if i > 6:
            print('  ...')
            break
    print('  host_permissions:', len(m.get('host_permissions', [])))
    print('  web_accessible:', len(m.get('web_accessible_resources', []) or []))
