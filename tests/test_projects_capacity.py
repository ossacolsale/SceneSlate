import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import shutil
import subprocess
import scene_core as core
import scene_session as session
from scene_resolve_capacity import make_probe,CapacitySearch,MAX_PROBE
import scene_resolve_library as lib

class ProjectsAndCapacity(unittest.TestCase):
    def test_project_names(self):
        self.assertEqual(core.catalog_name(core.new_catalog(),'ATTESA.sceneslate.json'),'ATTESA')
        self.assertEqual(core.safe_component('CON'),'_CON')
        self.assertNotIn('/',core.safe_component('A/B:C'))
        self.assertEqual(lib.scene_scope([3,4,7]),'S003-004+007')
        self.assertEqual(lib.scene_scope([3,4],True),'ALL_S003-004')

    def test_drafts_do_not_overwrite(self):
        with tempfile.TemporaryDirectory() as t:
            a,b=core.new_catalog(),core.new_catalog()
            a['name']='First';b['name']='Second'
            core.add_scene(a,3);core.add_scene(b,7)
            core.save_catalog(a,session.draft_file(t))
            migrated=session.adopt_legacy_drafts(t)
            self.assertEqual(len(migrated),1)
            ident=session.new_draft_id()
            core.save_catalog(b,session.draft_path(t,ident))
            self.assertEqual(len(session.available_drafts(t)),2)
            self.assertEqual(core.load_catalog(session.draft_path(t,migrated[0]))['name'],'First')
            self.assertEqual(core.load_catalog(session.draft_path(t,ident))['name'],'Second')
            with self.assertRaises(ValueError):session.draft_path(t,'../other')

    def test_capacity_search(self):
        s=CapacitySearch()
        self.assertEqual(s.next_size,32768)
        s.record(True);self.assertEqual(s.next_size,65536)
        s.record(False);self.assertEqual(s.next_size,49152)
        while s.next_size is not None:s.record(s.next_size<=50000)
        self.assertEqual(s.low,49152)
        self.assertLess(s.budget,s.low)
        s=CapacitySearch()
        while s.next_size is not None:s.record(True)
        self.assertEqual(s.low,MAX_PROBE)

    def test_probe_size_and_response(self):
        for size in (16384,32768,65536,1024*1024):
            cmd,expected=make_probe(size,'a'*32)
            self.assertEqual(len(cmd.encode('utf-8')),size)
            self.assertNotIn('\n',cmd)
            self.assertNotIn(expected,cmd)
        lua=shutil.which('lua5.4') or shutil.which('lua')
        if lua:
            cmd,expected=make_probe(65536,'b'*32)
            p=subprocess.run([lua,'-'],input=cmd,text=True,encoding='utf-8',capture_output=True,timeout=10)
            self.assertEqual(p.returncode,0,p.stderr)
            self.assertEqual(p.stdout.strip(),expected)


@unittest.skipUnless(bool(os.environ.get('DISPLAY')) or os.name=='nt','Display required')
class ProjectGuiRecovery(unittest.TestCase):
    def test_switch_drafts_and_saved_project(self):
        import tkinter as tk
        from scene_slate import SceneSlateApp
        with tempfile.TemporaryDirectory() as t,patch.dict(os.environ,{'SCENESLATE_CONFIG_DIR':t}):
            root=tk.Tk()
            app=SceneSlateApp(root)
            try:
                app.startup()
                app.catalog['name']='First'
                core.add_scene(app.catalog,3);app.changed()
                first=app._draft_id
                with patch('scene_slate.simpledialog.askstring',return_value='Second'):
                    app.new_project()
                self.assertNotEqual(app._draft_id,first)
                self.assertIsNone(app.filepath)
                core.add_scene(app.catalog,7);app.changed()
                second=app._draft_id
                self.assertEqual(len(session.available_drafts(t)),2)
                app._open_catalog_path(session.draft_path(t,first),first)
                self.assertEqual(app.catalog['name'],'First')
                self.assertIsNotNone(core.scene_for(app.catalog,3))
                self.assertIsNone(core.scene_for(app.catalog,7))
                path=Path(t)/'First.sceneslate.json'
                with patch('scene_slate.filedialog.asksaveasfilename',return_value=str(path)):
                    self.assertTrue(app.save_as())
                self.assertFalse(session.draft_path(t,first).exists())
                self.assertTrue(session.draft_path(t,second).exists())
                self.assertEqual(core.load_catalog(path)['name'],'First')
                app._open_catalog_path(session.draft_path(t,second),second)
                self.assertEqual(app.catalog['name'],'Second')
                self.assertIsNotNone(core.scene_for(app.catalog,7))
                # An I/O error cannot switch away or drop the active catalog.
                with patch('scene_core.save_catalog',side_effect=OSError('disk full')),patch('scene_slate.messagebox.showerror'),patch('scene_slate.simpledialog.askstring',return_value='Third'):
                    app.new_project()
                self.assertEqual(app._draft_id,second)
                self.assertEqual(app.catalog['name'],'Second')
            finally:
                app._sync_worker.close()
                if app._sync_timer:root.after_cancel(app._sync_timer)
                if app._session_after_id:root.after_cancel(app._session_after_id)
                root.destroy()
