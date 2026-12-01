"""Durable, machine-local window/session state (separate from footage catalogs)."""
from __future__ import annotations

import json
import os
from pathlib import Path
import sys
import tempfile


def config_dir():
    override = os.environ.get('SCENESLATE_CONFIG_DIR')
    if override:
        return Path(override).expanduser()
    # Always store user preferences outside the application directory.
    # Replacing the application folder never deletes preferences or drafts.
    if sys.platform == 'win32':
        return Path(os.environ.get('APPDATA', str(Path.home() / 'AppData' / 'Roaming'))) / 'SceneSlate'
    return Path(os.environ.get('XDG_CONFIG_HOME', str(Path.home() / '.config'))) / 'sceneslate'


def read_state(directory=None):
    file = Path(directory or config_dir()) / 'session.json'
    try:
        with file.open(encoding='utf-8') as stream:
            state = json.load(stream)
        return state if isinstance(state, dict) else {}
    except (OSError, ValueError, UnicodeError):
        return {}


def _atomic_json(file, document):
    file = Path(file)
    file.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile('w', encoding='utf-8', dir=file.parent,
                                         prefix='.sceneslate-', suffix='.tmp', delete=False) as stream:
            temporary = stream.name
            json.dump(document, stream, ensure_ascii=False, indent=2)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, file)
    finally:
        if temporary and os.path.exists(temporary):
            os.unlink(temporary)


def write_state(state, directory=None):
    _atomic_json(Path(directory or config_dir()) / 'session.json', state)


def draft_file(directory=None):
    return Path(directory or config_dir()) / 'autosaved_draft.sceneslate.json'


def legacy_draft_file(directory=None):
    # Used by versions through 3.1 for non-destructive recovery.
    return Path(directory or config_dir()) / 'bozza_autosalvata.sceneslate.json'


def draft_directory(directory=None, custom=None):
    if custom:
        p=Path(custom).expanduser()
        if not p.is_absolute():raise ValueError('Draft directory must be absolute')
        return p
    return Path(directory or config_dir())/'drafts'


def ensure_draft_directory(directory=None, custom=None):
    path=draft_directory(directory,custom)
    if not custom:path.mkdir(parents=True,exist_ok=True)
    if not path.is_dir():raise OSError(f'Draft directory unavailable: {path}')
    return path


def draft_path(directory, ident, custom=None):
    import re
    if not isinstance(ident,str) or not re.fullmatch(r'[0-9a-f]{32}',ident):
        raise ValueError('Invalid draft ID')
    return draft_directory(directory,custom)/(ident+'.sceneslate.json')


def save_draft(catalog,directory,ident,custom=None):
    import scene_core as core
    ensure_draft_directory(directory,custom)
    return core.save_catalog(catalog,draft_path(directory,ident,custom))


def new_draft_id():
    from uuid import uuid4
    return uuid4().hex


def available_drafts(directory=None,custom=None):
    import re
    base=draft_directory(directory,custom)
    files=[]
    # iterdir raises on an unavailable custom drive instead of hiding drafts.
    if not custom and not base.exists():return []
    for p in base.iterdir():
        if not p.name.endswith('.sceneslate.json'):continue
        ident=p.name.split('.')[0]
        if re.fullmatch(r'[0-9a-f]{32}',ident):
            stat=p.stat()
            if p.is_file():files.append((stat.st_mtime,ident,p))
    return sorted(files,reverse=True)


def adopt_legacy_drafts(directory=None,custom=None):
    """Copy each legacy draft atomically to a separate durable slot first.
    Leave any unreadable/unwritable source untouched for manual recovery.
    """
    import scene_core as core
    adopted=[]
    for old in (draft_file(directory),legacy_draft_file(directory)):
        if not old.is_file():continue
        try:
            catalog=core.load_catalog(old)
            ident=new_draft_id()
            save_draft(catalog,directory,ident,custom)
            if core.load_catalog(draft_path(directory,ident,custom))!=catalog:
                raise ValueError('Legacy draft readback mismatch')
            old.unlink()
            adopted.append(ident)
        except (OSError,ValueError,TypeError,KeyError):continue
    return adopted


def copy_drafts(directory,old_custom,new_custom):
    """Copy and verify all drafts before switching the saved preference.
    Existing different IDs/content are never overwritten. Source files are
    untouched, even on failure. Staged identical copies can be reused on retry.
    Re-serialize via catalog IO to rebase relative media paths across drives.
    """
    import scene_core as core
    source=ensure_draft_directory(directory,old_custom)
    dest=ensure_draft_directory(directory,new_custom)
    if source.resolve()==dest.resolve():return []
    # Test actual write access even if there are no drafts yet.
    with tempfile.NamedTemporaryFile(dir=dest,prefix='.sceneslate-probe-') as probe:
        probe.write(b'SceneSlate');probe.flush();os.fsync(probe.fileno())
    files=available_drafts(directory,old_custom)
    plan=[]
    for _,ident,old in files:
        raw=old.read_bytes()
        catalog=core.load_catalog(old)
        new=draft_path(directory,ident,new_custom)
        if new.exists() and core.load_catalog(new)!=catalog:
            raise ValueError(f'Conflicting recovery draft: {new}')
        plan.append((old,new,raw,catalog))
    for old,new,raw,catalog in plan:
        if old.read_bytes()!=raw:raise OSError(f'Draft changed during migration: {old}')
        if not new.exists():
            # Exclusive reservation prevents overwriting an unrelated existing file.
            with new.open('xb'):pass
            try:core.save_catalog(catalog,new)
            except Exception:
                # The reservation is ours. Remove only an empty reservation;
                # a partially written nonempty file is retained for inspection.
                if new.exists() and new.stat().st_size==0:new.unlink()
                raise
        if core.load_catalog(new)!=catalog:raise ValueError(f'Draft readback mismatch: {new}')
    for old,new,raw,catalog in plan:
        if old.read_bytes()!=raw or core.load_catalog(new)!=catalog:
            raise OSError(f'Draft changed before preference update: {old}')
    return [(old,new,raw) for old,new,raw,_ in plan]


def archive_migrated_drafts(plan):
    """After preference commit, archive only the unchanged source copies.
    Never delete a user's original recovery data; report any cleanup failures.
    """
    from uuid import uuid4
    archives={}
    warnings=[]
    for old,new,raw in plan:
        try:
            if old.read_bytes()!=raw:raise OSError('Source changed; retained')
            import scene_core as core
            if core.load_catalog(old)!=core.load_catalog(new):
                raise OSError('Destination changed; retained')
            if old.parent not in archives:
                archive=old.parent/('migrated_backup_'+uuid4().hex)
                archive.mkdir()
                archives[old.parent]=archive
            # Rebase paths within the archive as well, retaining the original
            # until a verified copy exists; remove only the exact old file.
            archive_file=archives[old.parent]/old.name
            catalog=core.load_catalog(old)
            core.save_catalog(catalog,archive_file)
            if core.load_catalog(archive_file)!=catalog or old.read_bytes()!=raw:
                raise OSError('Archive verification failed; retained')
            old.unlink()
        except (OSError,ValueError,TypeError,KeyError) as exc:
            warnings.append(f'{old}: {exc}')
    return warnings
