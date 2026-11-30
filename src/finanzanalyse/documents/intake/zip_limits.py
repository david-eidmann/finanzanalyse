"""The limits of unpacking a ZIP archive - the one place for them. A ZIP is hostile input by default
(a mail attachment): a limit is checked on the bytes the archive actually yields while they are
written, never on the sizes its headers declare.

- MAX_MEMBERS: entries of one archive file (folders included), 2000;
- MAX_MEMBER_BYTES: bytes of one member, 200 MB;
- MAX_TOTAL_BYTES: bytes of all members of one archive as dropped or attached, nested archives and
  their members included, 1 GB;
- RATIO / RATIO_FLOOR: a member that has yielded more than RATIO_FLOOR (10 MB) and more than RATIO
  (200) times its compressed size is a zip bomb;
- MAX_DEPTH: levels unpacked, 2 - an archive inside an archive is unpacked, an archive inside that is
  not (its entry says 'zu tief verschachtelt').
Over any of the first four: the archive as dropped or attached is refused as a whole (one entry
'zu_gross' naming the number), nothing of it is taken."""
from __future__ import annotations


class ZipLimits:
    MB = 1_000_000
    MAX_MEMBERS = 2000
    MAX_MEMBER_BYTES = 200 * MB
    MAX_TOTAL_BYTES = 1000 * MB
    RATIO = 200
    RATIO_FLOOR = 10 * MB
    MAX_DEPTH = 2
    CHUNK = 1 << 20                     # bytes read per step while streaming a member
