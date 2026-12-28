"""Keep isolated native application captures from sharing a generic shot folder."""
import hashlib
from pathlib import Path
import re


def run_label(root,*,isolated):
    root=Path(root)
    if not isolated:return 'djtt-'+root.name
    canonical=root.resolve()
    readable=re.sub(r'[^A-Za-z0-9_.-]+','-',canonical.parent.name+'-'+canonical.name).strip('.-_')or'native'
    token=hashlib.sha256(str(canonical).encode('utf-8')).hexdigest()[:12]
    return 'djtt-'+readable[-52:]+'-'+token
