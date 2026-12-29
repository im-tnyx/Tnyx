import copy
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch
from local_session import Session, admission


class Backend:
    def __init__(self):
        self.active = None
        self.failure = False
        self.cleanup_failure = False
    def start(self, generation, selected):
        if self.failure:
            raise TimeoutError('Synthetic startup timeout')
        self.active = {'id': generation}
        return self.active
    def healthy(self, runtime, generation, selected):
        return not self.failure and runtime == self.active and runtime['id'] == generation
    def stop(self):
        if self.cleanup_failure:
            raise RuntimeError('Synthetic cleanup failure')
        self.active = None


def selected(pr=3, head='a'):
    return {'repositoryId':1496080772,'pr':pr,'head':head*40,'base':'b'*40,
            'archiveSha256':'c'*64,'lockSha256':'d'*64}


class Tests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(); self.addCleanup(self.temp.cleanup)
        self.backend = Backend()
        self.session = Session('synthetic-workspace', Path(self.temp.name)/'state.json', self.backend)
    def test_start_reuse_switch_stop_live(self):
        first=self.session.live(selected()); again=self.session.live(selected())
        self.assertEqual(first['generation'],again['generation'])
        other=self.session.live(selected(4,'e'));self.assertNotEqual(other['generation'],first['generation'])
        self.session.stop();self.session.stop()
        self.assertNotEqual(self.session.live(selected())['generation'],first['generation'])
    def test_stale_observer_no_resurrection(self):
        old=self.session.live(selected());self.session.stop()
        with self.assertRaises(ValueError):self.session.live(selected(),expected=old['generation'],observer=True)
        self.assertIsNone(self.backend.active)
    def test_observer_refresh_eligibility_selection(self):
        old=self.session.live(selected())
        with self.assertRaises(ValueError):self.session.live(selected(4),expected=old['generation'],observer=True)
        new=self.session.live(selected(3,'e'),expected=old['generation'],observer=True)
        self.assertNotEqual(old['generation'],new['generation'])
        self.session.live(selected(3,'e'),expected=new['generation'],observer=True,eligible=False)
        self.assertEqual(self.session.state['state'],'STOPPED')
    def test_failed_runtime_not_reused(self):
        self.session.live(selected());self.backend.failure=True
        with self.assertRaises(ValueError):self.session.live(selected())
    def test_start_timeout_and_cleanup_failure(self):
        self.backend.failure=True
        with self.assertRaises(TimeoutError):self.session.live(selected())
        self.assertEqual(self.session.state['state'],'FAILED')
        self.backend.failure=False;self.session.live(selected());self.backend.cleanup_failure=True
        with self.assertRaises(RuntimeError):self.session.live(selected(4))
        self.assertEqual(self.session.state['state'],'FAILED')
    def test_concurrent_refresh_and_stop(self):
        current=self.session.live(selected());errors=[]
        def refresh():
            try:self.session.live(selected(3,'e'),expected=current['generation'],observer=True)
            except ValueError:errors.append('stale')
        a=threading.Thread(target=refresh);b=threading.Thread(target=self.session.stop)
        a.start();b.start();a.join();b.join()
        self.assertEqual(self.session.state['state'],'STOPPED')
    def test_restart_state_is_not_silently_adopted(self):
        with self.assertRaises(ValueError):Session('synthetic-workspace',self.session.path,self.backend)
    def test_stop_persistence_failure_still_tears_down(self):
        self.session.live(selected())
        with patch.object(self.session,'save',side_effect=OSError('synthetic disk failure')):
            with self.assertRaises(OSError):self.session.stop()
        self.assertIsNone(self.backend.active)
        self.assertEqual(self.session.state['state'],'FAILED')
    def test_running_persistence_failure_still_tears_down(self):
        original=self.session.save
        def save():
            if self.backend.active:raise OSError('synthetic disk failure')
            return original()
        with patch.object(self.session,'save',side_effect=save):
            with self.assertRaises(OSError):self.session.live(selected())
        self.assertIsNone(self.backend.active)
    def test_health_exception_still_tears_down(self):
        self.session.live(selected())
        with patch.object(self.backend,'healthy',side_effect=OSError('synthetic daemon error')):
            with self.assertRaises(OSError):self.session.live(selected())
        self.assertIsNone(self.backend.active)
        self.assertEqual(self.session.state['state'],'FAILED')
    def test_source_symlink_rejected_before_resolution(self):
        p=Path(self.temp.name)/'source.tar';p.write_bytes(b'synthetic')
        with patch.object(Path,'is_symlink',return_value=True):
            with self.assertRaises(ValueError):admission(3,'a'*40,'b'*40,p,'c'*64)
    def test_forged_source_and_returned_state_cannot_mutate_controller(self):
        bad=selected();bad['repositoryId']=1
        with self.assertRaises(ValueError):self.session.live(bad)
        result=self.session.live(selected());result['selected']['head']='forged'
        self.assertEqual(self.session.state['selected']['head'],'a'*40)

if __name__=='__main__':unittest.main()
