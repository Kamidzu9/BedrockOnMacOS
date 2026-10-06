"""Extract only the checksum-pinned Xbox threading DLL from a local GDK-Proton archive."""
import argparse
from threading_runtime import ROOT, prepare_delegate

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--archive', default=ROOT / 'artifacts/runtimes/downloads/GDK-Proton10-32.tar.gz')
args = parser.parse_args()
print('Verified Xbox threading DLL:', prepare_delegate(args.archive))
