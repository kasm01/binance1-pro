import pytest
from scanner.pilot_live_paper_engine_v2 import validate_catchup,Signals
def row(t):return [t,1,1,1,1,1,t+59999]
def test_exact_catchup():
 validate_catchup([row(0),row(60000)],0,120000)
 validate_catchup([],0,0)
@pytest.mark.parametrize('rows',[[row(60000)],[row(0),row(0)],[row(0),row(120000)]])
def test_gap(rows):
 with pytest.raises(ValueError):validate_catchup(rows,0,120000)
def test_wrong_end():
 x=row(0);x[6]=60000
 with pytest.raises(ValueError):validate_catchup([x],0,60000)
