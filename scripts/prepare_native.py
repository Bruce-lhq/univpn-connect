#!/usr/bin/env python3
"""Retrieve the pinned official source archive and apply the public patch series."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tarfile
import urllib.request

ROOT=Path(__file__).resolve().parents[1]


def apply_patch(destination,patch):
    # Inside a git work tree, git apply resolves patch paths against the
    # repository root and silently skips every hunk outside the current
    # directory. The default destination lives under this repository, which
    # made all four patches no-ops with a successful exit status. Stop
    # repository discovery at the tree being patched.
    environment=dict(os.environ)
    environment['GIT_CEILING_DIRECTORIES']=str(destination.parent)
    result=subprocess.run(['git','apply','--check','-v',str(patch)],cwd=destination,
                          env=environment,text=True,capture_output=True)
    output=result.stdout+result.stderr
    if result.returncode or 'Skipped patch' in output:
        raise SystemExit('Patch check failed: '+patch.name+'\n'+output.strip())
    result=subprocess.run(['git','apply','-v',str(patch)],cwd=destination,
                          env=environment,text=True,capture_output=True)
    output=result.stdout+result.stderr
    if result.returncode or 'Skipped patch' in output:
        raise SystemExit('Patch application failed: '+patch.name+'\n'+output.strip())
    # A patch that was skipped never reports an error, so prove it is present
    # by checking that it can now be reversed.
    result=subprocess.run(['git','apply','--check','--reverse',str(patch)],cwd=destination,
                          env=environment,text=True,capture_output=True)
    if result.returncode:
        raise SystemExit('Patch was not applied: '+patch.name+'\n'+(result.stdout+result.stderr).strip())


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--destination',type=Path,default=ROOT/'build/openconnect')
    parser.add_argument('--archive',type=Path)
    args=parser.parse_args();destination=args.destination.resolve()
    if destination.exists():parser.error('Destination already exists; use a fresh directory')
    pin=json.loads((ROOT/'native/openconnect/upstream.json').read_text())
    patches=sorted((ROOT/'native/openconnect/patches').glob('*.patch'))
    if not pin.get('patches') or [p.name for p in patches]!=pin['patches']:
        parser.error('The complete pinned patch series is required')
    archive=args.archive or ROOT/'build/openconnect-upstream.tar.gz'
    archive.parent.mkdir(parents=True,exist_ok=True)
    if not archive.exists():urllib.request.urlretrieve(pin['url'],archive)
    if hashlib.sha256(archive.read_bytes()).hexdigest()!=pin['sha256']:
        parser.error('Upstream source SHA-256 mismatch')
    with tarfile.open(archive) as source:
        for member in source.getmembers():
            path=Path(*Path(member.name).parts[1:])
            if not path.parts:continue
            target=destination/path
            if not target.resolve().is_relative_to(destination) or member.isdev():
                parser.error('Unsafe source archive member')
            if member.issym() or member.islnk():
                parser.error('Unexpected source archive link')
            member.name=str(path);source.extract(member,destination)
    for patch in patches:
        apply_patch(destination,patch)
    print('Pinned source and patches ready: '+str(destination))


if __name__=='__main__':main()
