"""Entry-by-entry manifest diff for content_scripts / background / permissions."""
import json
import sys


def load(path):
    with open(path + '/manifest.json', encoding='utf-8') as fh:
        return json.load(fh)


old = load(sys.argv[1])
new = load(sys.argv[2])

print('version', old.get('version'), '->', new.get('version'))
print('permissions', old.get('permissions'), '->', new.get('permissions'))
print('background', old.get('background'), '->', new.get('background'))
print('externally_connectable', old.get('externally_connectable'), '->', new.get('externally_connectable'))
print('optional_permissions', old.get('optional_permissions'), '->', new.get('optional_permissions'))


def key(entry):
    return (tuple(entry.get('matches', [])), tuple(entry.get('js', [])), entry.get('run_at'),
            entry.get('world'), entry.get('all_frames'))


old_set = {key(e) for e in old.get('content_scripts', [])}
new_set = {key(e) for e in new.get('content_scripts', [])}
print(f'\ncontent_scripts: {len(old_set)} -> {len(new_set)}')
for k in sorted(old_set - new_set):
    print('  REMOVED', k[0][:3], k[1][:5], 'world=', k[3], 'at=', k[2], 'all_frames=', k[4])
for k in sorted(new_set - old_set):
    print('  ADDED  ', k[0][:3], k[1][:5], 'world=', k[3], 'at=', k[2], 'all_frames=', k[4])
