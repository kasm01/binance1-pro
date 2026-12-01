from scanner.pilot_quality_shadow_v1 import score
def fixture():
 return {'micro':{'ret_pct':.15,'flow':.4,'retrace':.1},'decision':{'state':'REIGNITION_SHADOW'},'evidence':{'phase':{'extension5_partial_noise':0,'prior3_noise':-1},'book_change':{'state':'BOOK_EVIDENCE','directional_delta5':.1}}}
def test_quality_bounds_and_extension():
 q=fixture();a=score(q);assert 0<=a<=100
 q['evidence']['phase']['extension5_partial_noise']=3;assert score(q)<a
def test_missing():
 q=fixture();q['micro']['flow']=None;assert score(q) is None
