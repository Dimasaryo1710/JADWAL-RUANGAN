"""Run actual assertions for the video checklist; nonzero exit on failure."""
import os
os.environ['KRS_DB_PATH']=':memory:'
os.environ['OPENAI_API_KEY']=''
from pathlib import Path
import unittest
if __name__=='__main__':
    suite=unittest.defaultTestLoader.discover(str(Path(__file__).resolve().parent),'test_*.py')
    result=unittest.TextTestRunner(verbosity=2).run(suite)
    raise SystemExit(0 if result.wasSuccessful() else 1)
