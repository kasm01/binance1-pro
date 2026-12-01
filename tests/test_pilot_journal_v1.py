import json,pytest
from scanner.pilot_journal_v1 import PilotJournal
def test_append_and_exclusive(tmp_path):
 p=tmp_path/'test.jsonl';j=PilotJournal(p,min_free=0)
 j.append('CANDIDATE',{'order_authorized':False});j.close()
 assert json.loads(p.read_text())['payload']['order_authorized'] is False
 with pytest.raises(FileExistsError):PilotJournal(p)
def test_bound(tmp_path):
 j=PilotJournal(tmp_path/'x',max_bytes=5,min_free=0)
 with pytest.raises(OSError):j.append('END',{})
 j.close()
