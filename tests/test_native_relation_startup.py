"""Verify optional native-relations composition, without acquiring data or opening a socket."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch, Mock
from pipeline import explorer
from pipeline.native_relation_view import NativeRelationView
from pipeline.work_explorer import WorkExplorer

class TestStartup(unittest.TestCase):
    def run_main(self, manifest, *, relation=None):
        with TemporaryDirectory() as td:
            path=Path(td)/'work.json';path.write_text(json.dumps(manifest))
            rome=Mock(name='rome');lot=Mock(name='lot');context=Mock(name='context')
            server=Mock(name='server',server_port=12345)
            if relation is None:relation=SimpleNamespace(rome=rome,lot=lot,native_context=context)
            with patch('sys.argv',['explorer','--work-manifest',str(path)]), patch.object(explorer,'LazyExplorer'), patch.object(explorer,'ThreadingHTTPServer',return_value=server), patch.object(explorer,'make_handler'), patch('pipeline.work_explorer.read_pinned',return_value=b'fixture'), patch('pipeline.rome_graph.load',return_value=rome), patch('pipeline.private_lot.PrivateLot',return_value=lot), patch('pipeline.native_work_context.NativeWorkContext.from_manifest',return_value=context), patch.object(NativeRelationView,'from_manifest',return_value=relation) as load, patch('pipeline.work_explorer.WorkExplorer') as work:
                explorer.main()
                return load,work,server,(rome,lot,context,relation)
    def test_old_manifest_unchanged(self):
        load,work,server,_=self.run_main({})
        load.assert_not_called();self.assertIsNone(work.call_args.kwargs['native_relations']);server.serve_forever.assert_called_once()
    def test_manifest_wiring(self):
        m={'rome':{'path':'fixture','sha256':'fixture'},'esco':{'path':'fixture','sha256':'fixture'},'native_context':{},'native_relations':{'root':'fixture'}}
        load,work,server,(rome,lot,context,view)=self.run_main(m)
        load.assert_called_once_with(m['native_relations'],lot,context,rome)
        self.assertIs(work.call_args.kwargs['native_relations'],view)
        self.assertIs(work.call_args.kwargs['native_context'],context)
        self.assertEqual(work.call_args.args[1:3],(rome,lot));server.serve_forever.assert_called_once()
    def test_require_context(self):
        m={'rome':{'path':'fixture','sha256':'fixture'},'esco':{'path':'fixture','sha256':'fixture'},'native_relations':{'root':'fixture'}}
        with self.assertRaisesRegex(ValueError,'NATIVE_RELATIONS_REQUIRE_ROME_ESCO_CONTEXT'):self.run_main(m)
    def test_require_sources(self):
        with self.assertRaisesRegex(ValueError,'NATIVE_RELATIONS_REQUIRE_ROME_ESCO_CONTEXT'):self.run_main({'native_relations':{'root':'fixture'}})
    def test_private_root_fail_closed(self):
        with self.assertRaisesRegex(ValueError,'NATIVE_RELATIONS_PRIVATE_ROOT'):
            NativeRelationView.from_manifest({'root':str(Path(__file__).resolve().parents[1])},None,None,None)
    def test_manifest_extra_fields_rejected(self):
        with self.assertRaisesRegex(ValueError,'NATIVE_RELATIONS_MANIFEST'):
            NativeRelationView.from_manifest({'root':'fixture','extra':True},None,None,None)
    def test_unconfigured_route(self):
        w=WorkExplorer()
        self.assertNotIn('native_relations_available',w.dispatch('/api/work/sources',{}))
        with self.assertRaisesRegex(ValueError,'NATIVE_RELATIONS_UNAVAILABLE'):w.dispatch('/api/work/native-relations/audit',{})
    def test_wrong_instance_rejected(self):
        view=SimpleNamespace(rome=object(),lot=object(),native_context=object())
        with self.assertRaisesRegex(ValueError,'NATIVE_RELATIONS_GRAPH_MISMATCH'):WorkExplorer(native_relations=view)
