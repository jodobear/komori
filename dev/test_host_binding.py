"""Regression for target-filtered offline metadata, including SDK replay caller."""
import os
from pathlib import Path
import unittest
from unittest.mock import patch
import host_binding as hb

class MetadataTests(unittest.TestCase):
    def test_metadata_filters_checked_target_and_removes_stale_jobserver(self):
        target='x86_64-unknown-linux-gnu'
        def check(args, **kwargs):
            if args[0]=='rustc': return 'host: '+target+'\n'
            self.assertIn('--offline',args);self.assertIn('--locked',args)
            self.assertEqual(args[args.index('--filter-platform')+1],target)
            for name in ['CARGO_MAKEFLAGS','MAKEFLAGS','MFLAGS']:
                self.assertNotIn(name,kwargs['env'])
            return '{}'
        with patch.dict(os.environ,{'TARGET':target,'CARGO_BUILD_TARGET':target,'CARGO_MAKEFLAGS':'bad-fds','MAKEFLAGS':'bad-fds','MFLAGS':'bad-fds'}):
            with patch.object(hb.subprocess,'check_output',side_effect=check):
                self.assertEqual(hb.cargo_metadata(target), '{}')
    def test_foreign_actual_or_requested_target_is_rejected(self):
        for name in ['TARGET','CARGO_BUILD_TARGET']:
            with self.subTest(name=name), patch.dict(os.environ,{name:'wasm32-unknown-unknown'}):
                with patch.object(hb,'run',return_value='host: x86_64-unknown-linux-gnu\n'):
                    with self.assertRaisesRegex(RuntimeError,'native'):
                        hb.native_target()
if __name__=='__main__': unittest.main()
