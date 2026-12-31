"""Carry's Q6 memory estimate must not treat a GPU copy as freed host RAM."""
from pathlib import Path
import sys
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'packaging/strata'))
import autofit

q6=(49567,20752*autofit.MIB,3342336,3712,1048576)
def plan(budget,context=0,slots=0,free=15934,dims=q6):
    return autofit.choose(16384,free,budget,context,slots,dims)

def refused(*args,**kwargs):
    try:
        plan(*args,**kwargs)
    except ValueError:
        return
    raise AssertionError('unsafe plan accepted')

with patch.object(autofit.resource,'getrlimit',return_value=(0,8*autofit.MIB)):
    assert plan(48000)==(98304,2090,3518)
    for count in (1,2000):
        assert plan(48000,65536,count)==(65536,count,3518)
        refused(42000,65536,count)
    assert plan(43500)[0]==65536
    refused(48000,65536,5400)
    refused(48000,free=7000)
    refused(48000,dims=(*q6[:-1],16384))
    refused(48000,20095)
    assert plan(48000,20096)[0]==20096
    refused(48000,32768,dims=(*q6[:-1],16384))
with patch.object(autofit.resource,'getrlimit',return_value=(-1,-1)):
    refused(48000)
    assert plan(56000)[0]==98304
print('OK')
