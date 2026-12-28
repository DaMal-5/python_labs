import os
import runpy
import sys

import psutil


def peak_memory_bytes(me: psutil.Process) -> int:
    if sys.platform == "win32":
        return me.memory_info().peak_wset       

def main() -> None:
    script, *args = sys.argv[1:]
    sys.argv = [script, *args]                    
    sys.path.insert(0, os.path.dirname(os.path.abspath(script)))
    code = 0
    try:
        runpy.run_path(script, run_name="__main__")
    except SystemExit as e:                          
        code = e.code if isinstance(e.code, int) else (0 if e.code is None else 1)
    finally:
        sys.stdout.flush()
        me = psutil.Process()
        cpu = me.cpu_times()                        
        print(f"RUNNER {cpu.user} {cpu.system} {peak_memory_bytes(me)}", file=sys.stderr)
    sys.exit(code)


if __name__ == "__main__":
    main()
