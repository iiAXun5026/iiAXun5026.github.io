import os, hashlib, subprocess

ROOT = 'debs'
PREFIX = os.environ.get('XPREFIX', 'com.iiAXun.')

best = {}
for dirpath, _, files in os.walk(ROOT):
    for f in sorted(files):
        if not f.endswith('.deb'):
            continue
        path = os.path.join(dirpath, f)
        r = subprocess.run(['dpkg-deb', '-f', path], capture_output=True, text=True)
        if r.returncode != 0:
            print('skip (bad deb):', path)
            continue
        kv = {}
        for line in r.stdout.split('\n'):
            if ':' in line:
                k, v = line.split(':', 1)
                kv[k.strip()] = v.strip()
        pkg = kv.get('Package', '')
        arch = kv.get('Architecture', '')
        if not pkg.lower().startswith(PREFIX.lower()):
            print('WARN: %s in %s does not start with %s' % (pkg, path, PREFIX))
        body = r.stdout.strip()
        body += '\nFilename: ./' + path.replace(os.sep, '/')
        body += '\nSize: %d' % os.path.getsize(path)
        body += '\nMD5sum: ' + hashlib.md5(open(path, 'rb').read()).hexdigest()
        best[(pkg, arch, kv.get('Version', ''))] = body

with open('Packages', 'w') as fh:
    fh.write('\n'.join(best[k] for k in sorted(best)) + ('\n' if best else ''))
print('packages:', ', '.join(f'{k[0]}({k[1]})={k[2]}' for k in sorted(best)) if best else '(none)')
