import sys
sys.path.insert(0,'/usr/local/lib/comenergy-credits')
from landing import apply
from pathlib import Path
apply(Path(sys.argv[2]),Path(sys.argv[3]))
