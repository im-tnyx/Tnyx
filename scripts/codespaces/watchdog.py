"""Independent local watchdog loop; requires an external trusted supervisor.

Run as a separate supervised Linux process. The supervisor must not be the
controller itself. Containment is a controller-independent trusted callback.
"""

import os
import select
import signal
import time
import uuid


class WatchdogError(ValueError):
    pass


class WatchdogService:
    def __init__(self, *, tick, contain, heartbeat, poll_seconds=30,
                 tick_timeout_seconds=15, heartbeat_timeout_seconds=5,
                 contain_timeout_seconds=20, sleeper=time.sleep,
                 monotonic=time.monotonic, progress=None):
        if (os.name != 'posix' or not all(callable(x) for x in
                (tick, contain, heartbeat, sleeper, monotonic))
                or progress is not None and not callable(progress)
                or not 0 < poll_seconds <= 60
                or not 0 < tick_timeout_seconds
                or not 0 < heartbeat_timeout_seconds
                or tick_timeout_seconds + heartbeat_timeout_seconds >= poll_seconds
                or not 0 < contain_timeout_seconds < 120
                or poll_seconds + tick_timeout_seconds + heartbeat_timeout_seconds
                   + contain_timeout_seconds > 120):
            raise WatchdogError('Bounded independent Linux watchdog required')
        self.tick, self.contain, self.heartbeat = tick, contain, heartbeat
        self.poll_seconds, self.tick_timeout_seconds = poll_seconds, tick_timeout_seconds
        self.heartbeat_timeout_seconds = heartbeat_timeout_seconds
        self.contain_timeout_seconds = contain_timeout_seconds
        self.sleeper, self.monotonic = sleeper, monotonic
        self.progress = progress
        self.boot = uuid.uuid4().hex

    def _bounded(self, operation, seconds, *, require_true=False):
        pid = os.fork()
        if pid == 0:
            try:
                outcome = operation()
                if require_true and outcome is not True:
                    os._exit(1)
            except BaseException:
                os._exit(1)
            os._exit(0)
        deadline = self.monotonic() + seconds
        while True:
            finished, status = os.waitpid(pid, os.WNOHANG)
            if finished:
                return os.WIFEXITED(status) and os.WEXITSTATUS(status) == 0
            if self.monotonic() >= deadline:
                try:
                    os.kill(pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
                os.waitpid(pid, 0)
                return False
            self.sleeper(min(.05, max(0, deadline - self.monotonic())))

    def run_once(self):
        """Bound all callbacks; any unsuccessful check attempts containment."""
        if self._bounded(self.tick, self.tick_timeout_seconds):
            if self._bounded(lambda: self.heartbeat(self.boot),
                             self.heartbeat_timeout_seconds):
                return True
        if not self._bounded(self.contain, self.contain_timeout_seconds,
                             require_true=True):
            raise WatchdogError('Watchdog tick and containment unverified')
        raise WatchdogError('Watchdog tick failed; owned worker contained')

    def run_forever(self):
        while True:
            started = self.monotonic()
            self.run_once()
            if self.progress is not None:
                self.progress()
            elapsed = self.monotonic() - started
            if elapsed >= self.poll_seconds:
                if not self._bounded(self.contain, self.contain_timeout_seconds,
                                     require_true=True):
                    raise WatchdogError('Watchdog cadence and containment unverified')
                raise WatchdogError('Watchdog poll cadence exceeded')
            self.sleeper(self.poll_seconds - elapsed)


def run_monitored(factory, *, max_silence_seconds=75, monotonic=time.monotonic):
    """PID1 parent exits on child crash/hang so Docker can apply restart policy.

    The factory must build the existing watchdog from protected installed code.
    A completed run_once sends one progress byte only after its durable heartbeat.
    """
    if (os.name != 'posix' or not callable(factory) or not callable(monotonic)
            or not 5 <= max_silence_seconds <= 120):
        raise WatchdogError('Bounded watchdog parent required')
    read_fd, write_fd = os.pipe()
    child = os.fork()
    if child == 0:
        os.close(read_fd)
        try:
            service = factory()
            if not isinstance(service, WatchdogService):
                os._exit(1)
            service.progress = lambda: os.write(write_fd, b'.')
            service.run_forever()
        except BaseException:
            os._exit(1)
        os._exit(1)
    os.close(write_fd)
    reaped = False
    try:
        deadline = monotonic() + max_silence_seconds
        while True:
            ended, _status = os.waitpid(child, os.WNOHANG)
            if ended:
                reaped = True
                raise WatchdogError('Watchdog child exited; supervisor restart required')
            remaining = deadline - monotonic()
            if remaining <= 0:
                raise WatchdogError('Watchdog progress deadline exceeded')
            readable, _, _ = select.select([read_fd], [], [], min(remaining, 1))
            if readable:
                if not os.read(read_fd, 4096):
                    raise WatchdogError('Watchdog progress pipe closed')
                deadline = monotonic() + max_silence_seconds
    finally:
        os.close(read_fd)
        if not reaped:
            try:
                os.kill(child, signal.SIGKILL)
            except ProcessLookupError:
                pass
            try:
                os.waitpid(child, 0)
            except ChildProcessError:
                pass
