import sys
from pathlib import Path
project_root = Path(__file__).parent.parent.resolve()
print(f'project_root: {project_root}')
sys.path.insert(0, str(project_root))
import core.fetcher
print('Import successful!')
