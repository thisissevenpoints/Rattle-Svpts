"""Extract the anthropics/rattle tarball on Windows.

Handles the three things a plain `tar xzf` cannot do here:
  * DOS device names (con.rs / Con.antt) -> created through \\?\ long paths
  * one file whose name contains `*`      -> renamed to `_`
  * 1281 symlinks                         -> hardlinks (files) / junctions (dirs)

Usage: python extract_tarball.py <tarball> <dest-dir>
"""

import os
import shutil
import subprocess
import sys
import tarfile

BAD = '*<>?|:"'
RENAMES = []


def lp(p):
    p = os.path.abspath(p)
    if not p.startswith("\\\\?\\"):
        p = "\\\\?\\" + p
    return p


def sanitize(name):
    out = []
    for part in name.split('/'):
        if part in ('.', '..'):
            out.append(part)
            continue
        np = ''.join('_' if c in BAD else c for c in part).rstrip('. ')
        if np != part:
            RENAMES.append((name, name.replace(part, np, 1)))
        out.append(np)
    return '/'.join(out)


def ensure_dir(p):
    os.makedirs(lp(p), exist_ok=True)


def main(src, dest):
    tf = tarfile.open(src)
    members = tf.getmembers()
    print("members:", len(members), flush=True)

    for i, m in enumerate(members):
        if m.issym():
            continue
        tgt = os.path.join(dest, sanitize(m.name))
        if m.isdir():
            ensure_dir(tgt)
        elif m.isfile() or m.islnk():
            ensure_dir(os.path.dirname(tgt))
            f = tf.extractfile(m)
            if f is None:
                shutil.copyfile(lp(os.path.join(dest, sanitize(m.linkname))), lp(tgt))
            else:
                with open(lp(tgt), "wb") as out:
                    shutil.copyfileobj(f, out)
        if i % 20000 == 0:
            print("extract", i, flush=True)

    pending = [m for m in members if m.issym()]
    rounds = 0
    while pending and rounds < 12:
        rounds += 1
        nxt = []
        for m in pending:
            link = os.path.join(dest, sanitize(m.name))
            tgt = m.linkname
            if not os.path.isabs(tgt):
                tgt = os.path.normpath(os.path.join(os.path.dirname(link), sanitize(tgt)))
            if not os.path.exists(lp(tgt)):
                nxt.append(m)
                continue
            ensure_dir(os.path.dirname(link))
            try:
                if os.path.isdir(lp(tgt)):
                    r = subprocess.run(["cmd", "/c", "mklink", "/J", lp(link), lp(tgt)],
                                       capture_output=True, text=True)
                    if r.returncode != 0:
                        print("JUNCTION FAIL", m.name, r.stderr.strip()[:100])
                else:
                    os.link(lp(tgt), lp(link))
            except FileExistsError:
                pass
            except OSError as e:
                print("LINK FAIL", m.name, e)
        pending = nxt
        print("symlink round", rounds, "remaining", len(pending), flush=True)

    print("dangling symlinks:", len(pending))
    for m in pending[:10]:
        print("  DANGLING", m.name, "->", m.linkname)
    print("renamed:", len(RENAMES))
    for a, b in RENAMES:
        print("  RENAME", a, "->", b)
    return 0 if not pending else 1


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    sys.exit(main(sys.argv[1], sys.argv[2]))
