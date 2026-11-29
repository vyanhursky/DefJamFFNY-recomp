"""Shared app contract: inspect, explicit apply, cancellation and one-time completion."""
from argparse import Namespace
import json
import os
import subprocess
import sys
import types
from pathlib import Path

import pytest

from test_setup_engine import engine, installer


def fixture(tmp_path):
    obj = installer(tmp_path)
    (obj.data / 'save').mkdir()
    path = obj.data / 'save/Partition1.img'
    path.write_bytes(b'header' + bytes(4 * 1024**2))
    engine.write_json(obj.install / 'installed.json', dict(schema=1, source=str(obj.source), data=str(obj.data)))
    args = Namespace(install_dir=str(obj.install), apply_compaction=False, log=str(tmp_path / 'log.txt'),
                     cancel_file=str(tmp_path / 'cancel'), optimization_result=str(tmp_path / 'result.json'))
    return obj, path, args


def test_inspect_reports_space_and_capability_but_never_creates_completion_marker(tmp_path):
    obj, path, args = fixture(tmp_path)
    before = path.read_bytes()
    result = engine.run_disk_optimization(args)
    assert result['allocated_bytes'] > 0
    supported = engine.save_storage().apply_supported()
    assert result['apply_supported'] == supported
    assert result['status'] == ('ready' if supported else 'unavailable')
    assert path.read_bytes() == before and not (obj.data / 'disk-optimization.json').exists()
    assert json.loads(Path(args.optimization_result).read_text()) == result


@pytest.mark.skipif(not engine.save_storage().apply_supported(), reason='Apply has no qualified backend on this OS')
def test_apply_publishes_success_and_one_time_marker_only_after_verification(tmp_path):
    obj, path, args = fixture(tmp_path)
    before = path.read_bytes()
    args.apply_compaction = True
    result = engine.run_disk_optimization(args)
    assert result['status'] == 'complete' and result['freed_bytes'] > 0
    assert path.read_bytes() == before
    marker = json.loads((obj.data / 'disk-optimization.json').read_text())
    assert marker['kind'] == 'disk-optimization-v1' and marker['status'] == 'complete'
    assert engine.run_disk_optimization(args)['freed_bytes'] == 0


def test_cancelled_inspection_reports_cancelled_and_cannot_suppress_future_offer(tmp_path):
    obj, path, args = fixture(tmp_path)
    Path(args.cancel_file).touch()
    with pytest.raises(engine.SetupError) as error:
        engine.run_disk_optimization(args)
    assert error.value.code == 6
    assert json.loads(Path(args.optimization_result).read_text())['status'] == 'cancelled'
    assert not (obj.data / 'disk-optimization.json').exists()


def test_unsupported_apply_reports_unavailable_without_marking_success(tmp_path, monkeypatch):
    obj, path, args = fixture(tmp_path)
    before = path.read_bytes()
    real = engine.save_storage()
    monkeypatch.setattr(engine, 'save_storage', lambda: types.SimpleNamespace(
        apply_supported=lambda: False, UNAVAILABLE=real.UNAVAILABLE))
    args.apply_compaction = True
    with pytest.raises(engine.SetupError, match='not available'):
        engine.run_disk_optimization(args)
    assert json.loads(Path(args.optimization_result).read_text())['status'] == 'failed'
    assert path.read_bytes() == before and not (obj.data / 'disk-optimization.json').exists()


@pytest.mark.skipif(not engine.save_storage().apply_supported(), reason='Apply has no qualified backend on this OS')
def test_locked_image_failure_has_result_but_no_completion_marker(tmp_path):
    obj, path, args = fixture(tmp_path)
    args.apply_compaction = True
    if os.name == 'nt':
        with path.open('r+b'):
            with pytest.raises(OSError):
                engine.run_disk_optimization(args)
    else:
        # A running 1.3.0+ game holds data/save.lock shared.
        holder = subprocess.Popen([sys.executable, '-c', 'import fcntl,os,sys,time\n'
                                   'fd=os.open(sys.argv[1],os.O_RDWR|os.O_CREAT,0o644)\n'
                                   'fcntl.flock(fd,fcntl.LOCK_SH);print(1,flush=True);time.sleep(60)',
                                   str(obj.data / 'save.lock')], stdout=subprocess.PIPE, text=True)
        try:
            holder.stdout.readline()
            with pytest.raises(ValueError, match='Close the game'):
                engine.run_disk_optimization(args)
        finally:
            holder.kill(); holder.wait()
    assert json.loads(Path(args.optimization_result).read_text())['status'] == 'failed'
    assert not (obj.data / 'disk-optimization.json').exists()
