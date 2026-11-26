"""Scan all Thunderbird mbox files for messages matching a pattern and dump them as .eml + index.json.

Usage: py -3 -I thunderbird_scan.py <Thunderbird Profiles dir> <out dir>
Header match, or match within the first 200 KB of the raw message (catches body mentions, broad).
"""
import email
import email.policy
import json
import logging
import os
import re
import sys

PATTERN = re.compile(rb'generali|560-K-984367840|984367840|DVAG|verm.gensberatung|Vogler', re.I)
BODY_SCAN_BYTES = 200_000

logging.basicConfig(level=logging.INFO, format='%(message)s')
log = logging.getLogger(__name__)


class MboxScanner:
    def __init__(self, root: str, out: str, pattern: re.Pattern = PATTERN):
        self.root, self.out, self.pattern = root, out, pattern
        self.hits: list[dict] = []
        os.makedirs(out, exist_ok=True)

    def _flush(self, buf: list[bytes], path: str) -> None:
        if not buf:
            return
        raw = b''.join(buf)
        if not self.pattern.search(raw[:BODY_SCAN_BYTES]):
            return
        msg = email.message_from_bytes(raw, policy=email.policy.default)
        idx = len(self.hits)
        with open(os.path.join(self.out, f'{idx:04d}.eml'), 'wb') as fh:
            fh.write(raw)
        self.hits.append(dict(i=idx, folder=path.replace(self.root, ''), date=str(msg['date']),
                              frm=str(msg['from']), to=str(msg['to']), subj=str(msg['subject'])))

    def scan(self) -> list[dict]:
        for dp, _, fns in os.walk(self.root):
            for f in fns:
                if '.' in f:  # mbox files have no extension (.msf, .dat etc. are indexes)
                    continue
                path = os.path.join(dp, f)
                buf: list[bytes] = []
                with open(path, 'rb') as fh:
                    for line in fh:
                        if line.startswith(b'From ') and (not buf or buf[-1].strip() == b''):
                            self._flush(buf, path)
                            buf = [line]
                        else:
                            buf.append(line)
                self._flush(buf, path)
        with open(os.path.join(self.out, 'index.json'), 'w', encoding='utf-8') as fh:
            json.dump(self.hits, fh, indent=1, ensure_ascii=False)
        return self.hits


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    for h in MboxScanner(sys.argv[1], sys.argv[2]).scan():
        log.info('%s %s | %s | %s', h['i'], h['date'], h['frm'][:50], h['subj'][:90])
