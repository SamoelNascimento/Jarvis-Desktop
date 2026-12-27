# Modified for Jarvis PT-BR, derived from Open Ultron. See NOTICE.
import json
import httpx
import pytest
from ultron.core.types import Message, Role
from ultron.engine.ollama import OllamaEngine

TOOLS = [{'type':'function','function':{'name':'read_status','parameters':{'type':'object','properties':{}}}}]
ERROR = {'error':'XML syntax error on line 8: unexpected EOF'}

def test_sync_retries_once_with_tools_and_more_budget():
    requests=[]
    def handler(request):
        payload=json.loads(request.content);requests.append(payload)
        if len(requests)==1:return httpx.Response(500,json=ERROR)
        return httpx.Response(200,json={'message':{'content':'ok'}})
    engine=OllamaEngine(host='http://test')
    engine._client.close()
    engine._client=httpx.Client(base_url='http://test',transport=httpx.MockTransport(handler))
    result=engine.generate([Message(role=Role.USER,content='Status')],model='test',tools=TOOLS,max_tokens=128)
    assert result['content']=='ok'
    assert len(requests)==2
    assert requests[1]['tools']==requests[0]['tools']==TOOLS
    assert requests[1]['messages']==requests[0]['messages']
    assert requests[1]['options']['num_predict']==2048
    engine._client.close()

@pytest.mark.parametrize('body,expected_calls', [(ERROR,2),({'error':'GPU out of memory'},1)])
def test_retry_bounded_and_unrelated_errors_unchanged(body,expected_calls):
    requests=[]
    def handler(request):
        requests.append(request)
        return httpx.Response(500,json=body)
    engine=OllamaEngine(host='http://test')
    engine._client.close()
    engine._client=httpx.Client(base_url='http://test',transport=httpx.MockTransport(handler))
    with pytest.raises(RuntimeError):
        engine.generate([Message(role=Role.USER,content='Status')],model='test',tools=TOOLS)
    assert len(requests)==expected_calls
    engine._client.close()

@pytest.mark.asyncio
async def test_stream_retries_before_yielding_with_tools():
    requests=[]
    def handler(request):
        requests.append(json.loads(request.content))
        if len(requests)==1:return httpx.Response(500,json=ERROR)
        return httpx.Response(200,text=json.dumps({'message':{'content':'ok'},'done':True})+'\n')
    engine=OllamaEngine(host='http://test')
    engine._async_transport=httpx.MockTransport(handler)
    chunks=[c async for c in engine.stream_full([Message(role=Role.USER,content='Status')],model='test',tools=TOOLS)]
    assert any(c.content=='ok' for c in chunks)
    assert len(requests)==2
    assert requests[0]['tools']==requests[1]['tools']==TOOLS
