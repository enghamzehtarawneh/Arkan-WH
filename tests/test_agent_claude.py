# Eid with current Claude models: thinking blocks, max_tokens, longer timeout, workspace error message
import io, json, os, sys, tempfile, urllib.error, urllib.request
os.environ['WMS_DATA'] = tempfile.mkdtemp(prefix='wms_agent_')
sys.path.insert(0, '/home/claude/wms')
from app import agent, db
db.init()
FAILS = []
def check(c, m):
    print(('ok   ' if c else 'FAIL ') + m); (None if c else FAILS.append(m))

user = {'id': 1, 'role': 'admin', 'full_name': 'مدير النظام'}
settings = {'ai_provider': 'anthropic', 'ai_api_key': 'sk-ant-api03-test', 'company_name': 'أركان', 'currency': 'د.أ'}
THINK = {'type': 'thinking', 'thinking': 'أبحث عن الصنف أولاً', 'signature': 'SIG-123'}
RED = {'type': 'redacted_thinking', 'data': 'ENC-456'}
seen = []

def fake(url, body, headers):
    seen.append({'body': json.loads(json.dumps(body)), 'headers': dict(headers)})
    if len(seen) == 1:
        return {'stop_reason': 'tool_use', 'content': [THINK, RED, {'type': 'tool_use', 'id': 't1', 'name': 'search_items', 'input': {'query': '1R-0750'}}]}
    return {'stop_reason': 'end_turn', 'content': [{'type': 'thinking', 'thinking': '...', 'signature': 'S2'}, {'type': 'text', 'text': 'لا يوجد صنف بهذا الرقم.'}]}

res = agent.Agent(user, settings, caller=fake).chat([{'role': 'user', 'content': 'كم رصيد 1R-0750؟'}])
check(res['reply'] == 'لا يوجد صنف بهذا الرقم.', 'answer text returned (thinking not shown)')
check(all(s['body']['max_tokens'] == 16000 for s in seen), 'max_tokens leaves room for thinking (16000)')
prev = seen[1]['body']['messages'][-2]
check(prev['role'] == 'assistant' and prev['content'][0] == THINK and prev['content'][1] == RED, 'thinking blocks passed back unchanged with the tool call')
check(seen[1]['body']['messages'][-1]['content'][0]['type'] == 'tool_result', 'tool result follows')
check(not any(k in seen[0]['body'] for k in ('temperature', 'top_p', 'top_k', 'tool_choice')), 'no parameters that current models reject')

def stop_empty(url, body, headers):
    return {'stop_reason': 'max_tokens', 'content': [{'type': 'thinking', 'thinking': 'x' * 50, 'signature': 'S'}]}
try:
    agent.Agent(user, settings, caller=stop_empty).chat([{'role': 'user', 'content': 'سؤال طويل'}]); msg = ''
except agent.AppError as e:
    msg = str(e)
check('تفكيراً أطول' in msg, 'clear message when the limit is reached with no answer')

def stop_text(url, body, headers):
    return {'stop_reason': 'max_tokens', 'content': [{'type': 'text', 'text': 'جزء من الإجابة'}]}
check(agent.Agent(user, settings, caller=stop_text).chat([{'role': 'user', 'content': 'س'}])['reply'] == 'جزء من الإجابة', 'partial answer still shown')

# real HTTP path: timeout and error messages
captured = {}
def fake_urlopen_err(code, message):
    def f(req, timeout=None):
        captured['timeout'] = timeout; captured['headers'] = dict(req.header_items())
        raise urllib.error.HTTPError(req.full_url, code, 'err', {}, io.BytesIO(json.dumps({'type': 'error', 'error': {'type': 'invalid_request_error', 'message': message}}).encode()))
    return f
orig = urllib.request.urlopen
try:
    urllib.request.urlopen = fake_urlopen_err(400, 'anthropic-workspace-id header is required for API keys not scoped to a workspace')
    try:
        agent.Agent(user, settings).chat([{'role': 'user', 'content': 'مرحبا'}]); msg = ''
    except agent.AppError as e:
        msg = str(e)
    check('Workspace' in msg and 'platform.claude.com' in msg, 'workspace error explained in Arabic')
    check(captured.get('timeout') == 300, 'longer timeout for thinking models (300 s)')
    check(captured['headers'].get('X-api-key') == 'sk-ant-api03-test', 'API key sent in x-api-key')
    urllib.request.urlopen = fake_urlopen_err(401, 'invalid x-api-key')
    try:
        agent.Agent(user, settings).chat([{'role': 'user', 'content': 'مرحبا'}]); msg = ''
    except agent.AppError as e:
        msg = str(e)
    check('غير صحيح' in msg, 'wrong key message unchanged')
finally:
    urllib.request.urlopen = orig
print('\nALL PASSED' if not FAILS else '\n%d FAILED' % len(FAILS))
