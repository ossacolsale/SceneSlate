"""Check that a release archive contains exactly the executable just built."""
from __future__ import annotations

import hashlib
from pathlib import Path
import sys
import tarfile
import zipfile


def verify_package(package: Path, executable: Path) -> Path:
    with executable.open('rb') as binary:
        expected = hashlib.file_digest(binary, 'sha256').digest()
    if executable.stat().st_size == 0:
        raise ValueError('Empty executable')

    if package.name.endswith('.zip'):
        with zipfile.ZipFile(package) as archive:
            if archive.namelist() != [executable.name]:
                raise ValueError('Unexpected Windows package contents')
            with archive.open(executable.name) as binary:
                actual = hashlib.file_digest(binary, 'sha256').digest()
    elif package.name.endswith('.tar.gz'):
        with tarfile.open(package, 'r:gz') as archive:
            members = archive.getmembers()
            if (len(members) != 1 or members[0].name != executable.name
                    or not members[0].isfile() or not members[0].mode & 0o111):
                raise ValueError('Unexpected Linux package contents or permissions')
            with archive.extractfile(members[0]) as binary:
                actual = hashlib.file_digest(binary, 'sha256').digest()
    else:
        raise ValueError(f'Unsupported archive format: {package.name}')

    if actual != expected:
        raise ValueError('Packaged executable differs from the build output')

    with package.open('rb') as archive:
        digest = hashlib.file_digest(archive, 'sha256').hexdigest()
    checksum = package.with_name(package.name + '.sha256')
    checksum.write_text(f'{digest}  {package.name}\n', encoding='utf-8', newline='\n')
    return checksum


if __name__ == '__main__':
    print(f'Verified release package: {verify_package(Path(sys.argv[1]), Path(sys.argv[2]))}')
