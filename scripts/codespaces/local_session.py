"""Local process-owned session foundation. No remote Codespace or public transport API."""
import hashlib
import json
from pathlib import Path
import re
import threading
import uuid
import copy


def require(ok, message):
    if not ok:
        raise ValueError(message)


def admission(pr, head, base, source, lock):
    require(type(pr) is int and pr > 0, 'Invalid PR identity')
    require(all(re.fullmatch('[a-f0-9]{40}', x) for x in (head, base)), 'Exact head/base required')
    source = Path(source)
    require(source.is_file() and not source.is_symlink(), 'Regular immutable snapshot required')
    source = source.resolve()
    require(re.fullmatch('[a-f0-9]{64}', lock), 'Lock digest required')
    return {'repositoryId': 1496080772, 'pr': pr, 'head': head, 'base': base,
            'archiveSha256': hashlib.sha256(source.read_bytes()).hexdigest(), 'lockSha256': lock}


class Session:
    """One trusted process owns lock, backend and state. Restart recovery deliberately unsupported."""
    def __init__(self, workspace, state_path, backend):
        require(re.fullmatch('[a-z][a-z0-9-]{2,60}', workspace), 'Invalid managed workspace')
        self.path = Path(state_path)
        require(not self.path.exists(), 'Existing state requires explicit reconciliation')
        self.path.parent.mkdir(parents=True, exist_ok=True)
        try:
            with self.path.with_suffix('.owner').open('x') as owner:
                owner.write(uuid.uuid4().hex)
        except FileExistsError:
            raise ValueError('Existing controller ownership requires reconciliation') from None
        self.lock = threading.Lock()
        self.backend = backend
        self.state = {'workspace': workspace, 'state': 'STOPPED', 'generation': uuid.uuid4().hex,
                      'selected': None, 'runtime': None, 'transport': 'UNAVAILABLE'}
        self.save()

    def save(self):
        temporary = self.path.with_suffix('.tmp')
        with temporary.open('w', encoding='utf-8') as stream:
            json.dump(self.state, stream, sort_keys=True)
        temporary.replace(self.path)

    def enter(self):
        require(self.lock.acquire(timeout=5), 'Session controller busy')

    def live(self, selected, *, expected=None, observer=False, eligible=True):
        selected = copy.deepcopy(selected)
        require(set(selected) == {'repositoryId','pr','head','base','archiveSha256','lockSha256'}
                and selected['repositoryId'] == 1496080772 and type(selected['pr']) is int and selected['pr'] > 0
                and all(re.fullmatch('[a-f0-9]{40}', selected[k]) for k in ('head','base'))
                and all(re.fullmatch('[a-f0-9]{64}', selected[k]) for k in ('archiveSha256','lockSha256')),
                'Invalid source admission')
        self.enter()
        try:
            require(expected is None or expected == self.state['generation'], 'Stale generation')
            if observer:
                require(expected is not None and self.state['state'] == 'RUNNING', 'Observer cannot wake session')
                require(selected['pr'] == self.state['selected']['pr'], 'Observer cannot change selection')
                if not eligible:
                    return self._stop()
            require(eligible, 'Source is ineligible')
            if self.state['state'] == 'RUNNING' and self.state['selected'] == selected:
                try:
                    require(self.backend.healthy(self.state['runtime'], self.state['generation'], selected),
                            'Runtime identity/health mismatch')
                except BaseException:
                    self.failed()
                    raise
                return copy.deepcopy(self.state)
            self._stop()
            generation = uuid.uuid4().hex
            self.state.update(state='STARTING', generation=generation, selected=selected, runtime=None)
            self.save()
            try:
                runtime = self.backend.start(generation, selected)
                self.state['runtime'] = runtime
                require(self.backend.healthy(runtime, generation, selected), 'Startup health failed')
                self.state['state'] = 'RUNNING'
                self.save()
            except BaseException:
                self.failed()
                raise
            return copy.deepcopy(self.state)
        finally:
            self.lock.release()

    def _stop(self):
        # Tombstone invalidates every old observer before daemon teardown.
        self.state.update(state='STOPPING', generation=uuid.uuid4().hex)
        try:
            try:
                self.save()
            finally:
                self.backend.stop()
        except BaseException:
            self.state['state'] = 'FAILED'
            try:self.save()
            except Exception:pass
            raise
        self.state.update(state='STOPPED', runtime=None, selected=None)
        self.save()
        return dict(self.state)

    def failed(self):
        self.state.update(state='FAILED', generation=uuid.uuid4().hex)
        try:
            self.backend.stop()
        finally:
            try:self.save()
            except Exception:pass

    def stop(self):
        self.enter()
        try:
            return self._stop()
        finally:
            self.lock.release()
