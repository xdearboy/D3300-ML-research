#!/usr/bin/env python3
"""Build a host EGL/OpenVG sample from Khronos's pinned public RI source."""
import argparse
import hashlib
from io import BytesIO
from pathlib import Path
import shutil
import subprocess
import tempfile
import zipfile

ARCHIVE_SHA256 = "790cc43a5c8566e83b854caafd6a5435f9be73cdfc0503a66674b5c8c2e82594"
ROOT = "ri_package_1.1/"
SAMPLE = Path(__file__).with_name("d3300_openvg_ri.cpp")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path, help="official OpenVG 1.1 RI ZIP")
    parser.add_argument("output", type=Path, help="path for the rebuilt host executable")
    parser.add_argument("--cxx", default="g++")
    args = parser.parse_args()
    output = args.output.resolve()
    data = args.archive.read_bytes()
    if hashlib.sha256(data).hexdigest() != ARCHIVE_SHA256:
        parser.error("archive does not match the pinned Khronos source package")
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="d3300-khronos-ri-") as work, zipfile.ZipFile(BytesIO(data)) as z:
        work = Path(work)
        for name in z.namelist():
            if not name.startswith(ROOT) or name.endswith("/"):
                continue
            path = Path(name[len(ROOT):])
            if (path == Path("license.txt")
                    or (path.parts[:2] == ("ri", "include") and path.suffix == ".h")
                    or (path.parts[:2] == ("ri", "src") and len(path.parts) == 3
                        and path.suffix in {".h", ".cpp"})
                    or path == Path("ri/src/null/riEGLOS.cpp")):
                dest = work / path
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_bytes(z.read(name))
        ri = work / "ri"
        header = ri / "include/VG/openvg.h"
        raw = header.read_bytes()
        old = b"typedef VGuint VGHandle;"
        if raw.count(old) != 1:
            parser.error("reference header layout changed")
        # RI handles are actual pointers cast to integers. Fix only the width
        # of this host build's handles; pixel words remain 32-bit VGuint.
        header.write_bytes(raw.replace(old, b"#include <stdint.h>\r\ntypedef uintptr_t VGHandle;"))
        includes = (ri / "include", ri / "include/EGL", ri / "include/VG", ri / "src")
        sources = [*sorted((ri / "src").glob("*.cpp")), ri / "src/null/riEGLOS.cpp"]
        subprocess.run(
            [args.cxx, "-std=c++11", "-O2", "-DEGL_STATIC_LIBRARY", "-DOPENVG_STATIC_LIBRARY",
             "-include", "cstring", *[f"-I{path}" for path in includes],
             SAMPLE, *sources, "-o", output],
            check=True,
        )
        shutil.copyfile(work / "license.txt", output.with_name(output.name + ".khronos-license.txt"))


if __name__ == "__main__":
    main()
