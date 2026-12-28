import ctypes
import os
import signal
import subprocess

WINDOWS = os.name == "nt"


class ProcessGroup:
    """
    A command together with everything it starts, so all of it can be stopped at once.

    Stopping only the shell would leave the programs it started running, and us
    waiting for their output. Windows calls such a group a job.
    """

    def __init__(self, process: subprocess.Popen) -> None:
        self.process = process
        if WINDOWS:
            self.kernel = ctypes.WinDLL("kernel32")
            self.kernel.CreateJobObjectW.restype = ctypes.c_void_p
            self.job = ctypes.c_void_p(self.kernel.CreateJobObjectW(None, None))
            handle = ctypes.c_void_p(int(process._handle))
            self.kernel.AssignProcessToJobObject(self.job, handle)

    def stop(self) -> None:
        """End every process in the group."""
        if WINDOWS:
            self.kernel.TerminateJobObject(self.job, 1)
        else:
            os.killpg(self.process.pid, signal.SIGKILL)

    def close(self) -> None:
        """Give the job back to Windows."""
        if WINDOWS:
            self.kernel.CloseHandle(self.job)
