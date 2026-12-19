import hashlib
from pathlib import Path
import tarfile
import tempfile
import unittest
import zipfile

from scripts.verify_release_package import verify_package


class ReleasePackageTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.exe = self.root / 'SceneSlate.exe'
        self.exe.write_bytes(b'Windows executable fixture')
        self.binary = self.root / 'SceneSlate'
        self.binary.write_bytes(b'Linux executable fixture')

    def make_linux_package(self, package, mode):
        with tarfile.open(package, 'w:gz') as archive:
            member = archive.gettarinfo(str(self.binary), arcname=self.binary.name)
            member.mode = mode
            with self.binary.open('rb') as binary:
                archive.addfile(member, binary)

    def assert_checksum(self, package, executable):
        checksum = verify_package(package, executable)
        expected = hashlib.sha256(package.read_bytes()).hexdigest()
        self.assertEqual(checksum.read_bytes(), f'{expected}  {package.name}\n'.encode('utf-8'))

    def test_windows_package(self):
        package = self.root / 'SceneSlate-é-windows-x64.zip'
        with zipfile.ZipFile(package, 'w') as archive:
            archive.write(self.exe, self.exe.name)
        self.assert_checksum(package, self.exe)

    def test_linux_package(self):
        package = self.root / 'SceneSlate-linux-x64.tar.gz'
        self.make_linux_package(package, 0o755)
        self.assert_checksum(package, self.binary)

    def test_unexpected_or_changed_windows_package(self):
        package = self.root / 'SceneSlate-windows-x64.zip'
        with zipfile.ZipFile(package, 'w') as archive:
            archive.writestr(self.exe.name, b'Changed executable')
        with self.assertRaisesRegex(ValueError, 'differs'):
            verify_package(package, self.exe)
        with zipfile.ZipFile(package, 'a') as archive:
            archive.writestr('extra.exe', b'Unexpected file')
        with self.assertRaisesRegex(ValueError, 'contents'):
            verify_package(package, self.exe)
        self.assertFalse(package.with_name(package.name + '.sha256').exists())

    def test_linux_package_requires_executable_permissions(self):
        package = self.root / 'SceneSlate-linux-x64.tar.gz'
        self.make_linux_package(package, 0o644)
        with self.assertRaisesRegex(ValueError, 'permissions'):
            verify_package(package, self.binary)


if __name__ == '__main__':
    unittest.main()
