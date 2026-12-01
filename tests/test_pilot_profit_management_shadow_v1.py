from scanner.pilot_profit_management_shadow_v1 import ProfitManagement
def test_trail():
 p=ProfitManagement()
 assert p.update(.65) is None
 assert p.update(1.3) is None
 assert p.update(1.1)=='LOCK'
def test_mode_time():
 p=ProfitManagement(regime=1,profile='MODE')
 assert all(p.update(0) is None for _ in range(4))
 assert p.update(0)=='TIME'
def test_validation():
 p=ProfitManagement(profile='MODE_VALIDATION')
 assert p.update(-.7) is None
 assert p.update(-.7)=='FAILED_VALIDATION'
def test_stop():
 p=ProfitManagement(stop=2)
 assert p.update(-2.1)=='STOP'
