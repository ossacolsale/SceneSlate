import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import scene_core as core
import scene_session as session

class DraftFolderTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.base=Path(self.temp.name)
        self.config=self.base/'config'
        self.raid=self.base/'raid';self.raid.mkdir()
        self.ident=session.new_draft_id()
        self.c=core.new_catalog();self.c['name']='First'
        core.add_scene(self.c,3);core.add_shot(self.c,3,1)
        media=self.base/'video.mov';media.write_bytes(b'original')
        core.add_media(self.c,3,1,media,'video')
        session.save_draft(self.c,self.config,self.ident)

    def test_move_and_return(self):
        source=session.draft_path(self.config,self.ident)
        plan=session.copy_drafts(self.config,None,str(self.raid))
        dest=session.draft_path(self.config,self.ident,str(self.raid))
        self.assertTrue(source.exists())
        self.assertEqual(core.load_catalog(source),core.load_catalog(dest))
        session.write_state({'draft_directory':str(self.raid)},self.config)
        self.assertEqual(session.read_state(self.config)['draft_directory'],str(self.raid))
        self.assertEqual(session.archive_migrated_drafts(plan),[])
        self.assertFalse(source.exists())
        archived=list(source.parent.glob('migrated_backup_*/*.sceneslate.json'))
        self.assertEqual(len(archived),1)
        self.assertEqual(core.load_catalog(archived[0]),core.load_catalog(dest))
        self.assertEqual(len(session.available_drafts(self.config,str(self.raid))),1)
        plan=session.copy_drafts(self.config,str(self.raid),None)
        self.assertTrue(source.exists())
        self.assertEqual(session.archive_migrated_drafts(plan),[])
        self.assertFalse(dest.exists())
        self.assertEqual(core.load_catalog(source)['name'],'First')

    def test_conflict_and_missing_disk(self):
        other=core.new_catalog();other['name']='Do not overwrite'
        dest=session.draft_path(self.config,self.ident,str(self.raid))
        core.save_catalog(other,dest)
        with self.assertRaises(ValueError):session.copy_drafts(self.config,None,str(self.raid))
        self.assertEqual(core.load_catalog(dest)['name'],'Do not overwrite')
        self.assertTrue(session.draft_path(self.config,self.ident).exists())
        absent=str(self.base/'disconnected')
        with self.assertRaises(OSError):session.save_draft(self.c,self.config,self.ident,absent)
        self.assertFalse(Path(absent).exists())
        with self.assertRaises(OSError):session.available_drafts(self.config,absent)

    def test_copy_failure_keeps_source(self):
        with patch('scene_core.save_catalog',side_effect=OSError('disk full')):
            with self.assertRaises(OSError):session.copy_drafts(self.config,None,str(self.raid))
        self.assertTrue(session.draft_path(self.config,self.ident).exists())
        self.assertFalse(session.draft_path(self.config,self.ident,str(self.raid)).exists())

@unittest.skipUnless(bool(os.environ.get('DISPLAY')) or os.name=='nt','Display required')
class DraftFolderGuiTests(unittest.TestCase):
    def test_change_folder_restart_and_save(self):
        import tkinter as tk
        from scene_slate import SceneSlateApp
        with tempfile.TemporaryDirectory() as t,patch.dict(os.environ,{'SCENESLATE_CONFIG_DIR':str(Path(t)/'config')}):
            raid=Path(t)/'raid';raid.mkdir()
            config=Path(t)/'config'
            root=tk.Tk();app=SceneSlateApp(root)
            try:
                app.startup();app.catalog['name']='First'
                core.add_scene(app.catalog,3);app.changed()
                ident=app._draft_id
                with patch('scene_slate.messagebox.showinfo'),patch('scene_slate.messagebox.showwarning'):
                    self.assertTrue(app._change_draft_directory(str(raid)))
                self.assertEqual(app._draft_id,ident)
                core.add_scene(app.catalog,4);app.changed()
                self.assertIsNotNone(core.scene_for(core.load_catalog(session.draft_path(config,ident,str(raid))),4))
                self.assertEqual(session.read_state(config)['draft_directory'],str(raid))
                # Failed preference write leaves the old directory authoritative.
                with patch('scene_session.write_state',side_effect=OSError('config failure')),patch('scene_slate.messagebox.showerror'):
                    self.assertFalse(app._change_draft_directory(None))
                self.assertEqual(app._draft_directory,str(raid))
                app.save_session()
            finally:
                app._sync_worker.close()
                if app._sync_timer:root.after_cancel(app._sync_timer)
                if app._session_after_id:root.after_cancel(app._session_after_id)
                root.destroy()
            root=tk.Tk();app=SceneSlateApp(root)
            try:
                app.startup()
                self.assertEqual(app._draft_directory,str(raid))
                self.assertEqual(app._draft_id,ident)
                self.assertIsNone(app.filepath)
                self.assertIsNotNone(core.scene_for(app.catalog,4))
                named=Path(t)/'First.sceneslate.json'
                with patch('scene_slate.filedialog.asksaveasfilename',return_value=str(named)):
                    self.assertTrue(app.save_as())
                self.assertFalse(session.draft_path(config,ident,str(raid)).exists())
                self.assertTrue(named.exists())
            finally:
                app._sync_worker.close()
                if app._sync_timer:root.after_cancel(app._sync_timer)
                if app._session_after_id:root.after_cancel(app._session_after_id)
                root.destroy()
