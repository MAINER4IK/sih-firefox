"""Show the first differing region of two files."""
import sys

a = open(sys.argv[1], 'rb').read().decode('utf-8', 'replace')
b = open(sys.argv[2], 'rb').read().decode('utf-8', 'replace')
limit = int(sys.argv[3]) if len(sys.argv) > 3 else 3
shown = 0
i = 0
n = min(len(a), len(b))
while i < n and a[i] == b[i]:
    i += 1
start = max(0, i - 120)
print('first diff at', i)
print('A:', repr(a[start:i + 160]))
print('B:', repr(b[start:i + 160]))
