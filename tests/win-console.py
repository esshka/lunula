"""Exercise real console input records in a private Windows console."""
import ctypes as c
import msvcrt
import re
import struct
import subprocess
import sys
import time

kernel = c.WinDLL('kernel32', use_last_error=True)


def mode(handle):
    value = c.c_uint()
    if not kernel.GetConsoleMode(handle, c.byref(value)):
        raise c.WinError(c.get_last_error())
    return value.value


def exercise(stream, end, expected_status):
    h = c.c_void_p(msvcrt.get_osfhandle(stream.fileno()))
    before = mode(h)
    assert before & 6 == 6
    assert kernel.FlushConsoleInputBuffer(h)
    proc = subprocess.Popen([sys.argv[1], end], stdin=stream, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    try:
        deadline = time.monotonic() + 15
        while mode(h) == before and proc.poll() is None and time.monotonic() < deadline:
            time.sleep(.02)
        assert mode(h) == before & ~6, (mode(h), before)
        events = [(65, 97, 2, 0), (13, 13, 1, 0), (38, 0, 1, 0), (39, 0, 1, 8),
                  (0, 0xe9, 1, 0), (0, 0xd83d, 1, 0), (0, 0xde00, 1, 0), (81, 113, 1, 0)]
        records = b''.join(struct.pack('<H2xIHHHHI', 1, 1, count, key, 0, unit, flags)
                           for key, unit, count, flags in events)
        written = c.c_uint()
        assert kernel.WriteConsoleInputW(h, records, len(events), c.byref(written))
        assert written.value == len(events)
        lines = proc.communicate(timeout=15)[0].decode().splitlines()
        assert proc.returncode == expected_status and mode(h) == before, (proc.returncode, lines)
        assert re.fullmatch(r'size [1-9]\d*x[1-9]\d*', lines[0]), lines
        assert lines[1:10] == ['ready', '<61>', '<61>', '<0a>', '<1b5b41>', '<1b5b313b3543>',
                               '<c3a9>', '<f09f9880>', '<71>'], lines
        if end != 'exit':
            assert lines[10].startswith({'': 'end', 'early': 'error: cannot list', 'panic': 'panic: stop'}[end]), lines
    finally:
        if proc.poll() is None:
            proc.kill()
        proc.wait()


if not __debug__:
    raise SystemExit('console tests require assertions')
with open('CONIN$', 'rb+', buffering=0) as console:
    for ending, status in [('', 0), ('early', 0), ('exit', 5), ('panic', 1)]:
        exercise(console, ending, status)
