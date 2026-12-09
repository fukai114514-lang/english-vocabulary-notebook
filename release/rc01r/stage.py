"""Verify a reviewed release archive before atomically staging a Pages directory."""
import argparse
import hashlib
import json
import re
import stat
import tempfile
import zipfile
from pathlib import Path, PurePosixPath

def sha(data):
    return hashlib.sha256(data).hexdigest()

def require(condition, message):
    if not condition:
        raise ValueError(message)

def stage(policy_path, archive, dest, expected, approval):
    require(approval == 'RELEASE REVIEWED WEBSITE', 'Explicit deployment approval is required')
    encoded = policy_path.read_bytes()
    require(sha(encoded) == expected, 'Policy digest mismatch')
    policy = json.loads(encoded)
    require(policy['schema'] == 'rc01r-pages/1' and policy['scan'] == 'PASS', 'Missing isolation clearance')
    require(re.fullmatch('[0-9a-f]{40}', policy['source']) and re.fullmatch('[0-9a-f]{64}',policy['inputs']), 'Missing provenance')
    require(sha(archive.read_bytes()) == policy['archive'], 'Archive digest mismatch')
    entries = policy['files']
    require('index.html' in entries and 'THIRD-PARTY-NOTICES.txt' in entries, 'Incomplete allowlist')
    require(not dest.exists(), 'Use a new staging directory')
    with zipfile.ZipFile(archive) as z, tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
        files = z.infolist()
        require(len(files) == len(entries) and {f.filename for f in files} == set(entries), 'Archive differs from allowlist')
        output = Path(tmp)/'pages'
        for f in files:
            name = f.filename
            p = PurePosixPath(name)
            require(p.as_posix() == name and not p.is_absolute() and '\\' not in name
                    and all(part and not part.startswith('.') for part in p.parts)
                    and p.suffix in {'.txt','.html','.mjs','.js','.gz','.json','.png','.md','.css','.webmanifest'}
                    and not stat.S_ISLNK(f.external_attr >> 16), 'Invalid static path')
            item = entries[name]
            require(item['basis'] in {'licensed-lexicon','project','reviewed-projection'}, 'Unknown distribution basis')
            raw = z.read(f)
            require(len(raw) == item['bytes'] and sha(raw) == item['sha256'], 'Changed resource')
            target = output/p
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(raw)
        output.rename(dest)
if __name__ == '__main__':
    p=argparse.ArgumentParser()
    for key in ('policy','archive','dest'):
        p.add_argument(key,type=Path)
    p.add_argument('digest');p.add_argument('approval')
    args=p.parse_args()
    stage(args.policy,args.archive,args.dest,args.digest,args.approval)
