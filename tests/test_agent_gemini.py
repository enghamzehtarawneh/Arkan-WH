# Eid with Google Gemini (OpenAI-compatible endpoint, free tier): request shape, tool round trip, friendly errors
import io, json, os, sys, tempfile, urllib.error, urllib.request
os.environ['WMS_DATA'] = tempfile.mkdtemp(prefix='wms_gem_')
sys.path.insert(0, '/home/claude/wms')
from app import agent, db
db.init()
FAILS = []
def check(c, m):
    print(('ok   ' if c else 'FAIL ') + m); (None if c else FAILS.append(m))
user = {'id': 1, 'role': 'admin', 'full_name': 'مدير النظام'}
S = {'ai_provider': 'gemini', 'ai_api_key': 'AIzaTESTKEY', 'ai_model': 'qwen3.5:4b', 'company_name': 'أركان', 'currency': 'د.أ'}
SIG = {'google': {'thought_signature': 'SIG-abc'}}
seen = []
def fake(url, body, headers):
    seen.append((url, json.loads(json.dumps(body)), dict(headers)))
    if len(seen) == 1:
        return {'choices': [{'message': {'role': 'assistant', 'content': None, 'tool_calls': [
            {'id': 'call_1', 'type': 'function', 'extra_content': SIG, 'function': {'name': 'low_stock_items', 'arguments': '{}'}}]}}]}
    return {'choices': [{'message': {'role': 'assistant', 'content': 'لا توجد أصناف تحت الحد الأدنى.'}}]}
res = agent.Agent(user, S, caller=fake).chat([{'role': 'user', 'content': 'شو الناقص؟'}])
url, b, h = seen[0]
check(url == 'https://generativelanguage.googleapis.com/v1beta/openai/chat/completions', 'Gemini OpenAI-compatible endpoint')
check(h.get('Authorization') == 'Bearer AIzaTESTKEY', 'key sent as Bearer token')
check(b['model'] == 'gemini-3.5-flash-lite', 'a leftover local model name falls back to gemini-3.5-flash-lite')
check('temperature' not in b and 'reasoning_effort' not in b and b['max_tokens'] == 8192 and b['stream'] is False, "Gemini's own defaults, room for the answer")
check('الساعة' in b['messages'][0]['content'] and len(b['tools']) > 5, 'full instructions (with date/time) and tools')
prev = seen[1][1]['messages']
check(prev[-2]['tool_calls'][0]['extra_content'] == SIG, 'thought signature passed back with the tool call')
check(prev[-1]['role'] == 'tool' and prev[-1]['tool_call_id'] == 'call_1', 'tool result linked to its call')
check(res['reply'] == 'لا توجد أصناف تحت الحد الأدنى.', 'final answer returned')
seen.clear()
agent.Agent(user, dict(S, ai_model='gemini-3.8-flash'), caller=fake).chat([{'role': 'user', 'content': 'س'}])
check(seen[0][1]['model'] == 'gemini-3.8-flash', 'a Gemini model typed by the user is kept')
try:
    agent.Agent(user, dict(S, ai_api_key='')).chat([{'role': 'user', 'content': 'س'}]); msg = ''
except agent.AppError as e:
    msg = str(e)
check('aistudio.google.com' in msg, 'missing key explained')
def err(code, payload):
    def f(req, timeout=None):
        raise urllib.error.HTTPError(req.full_url, code, 'err', {}, io.BytesIO(json.dumps(payload).encode()))
    return f
orig = urllib.request.urlopen
cases = [
    (err(429, [{'error': {'code': 429, 'message': 'You exceeded your current quota... generate_content_free_tier_requests', 'status': 'RESOURCE_EXHAUSTED'}}]), 'الحد المجاني', 'free limit (429) explained, with renewal time'),
    (err(400, [{'error': {'code': 400, 'message': 'API key not valid. Please pass a valid API key.', 'status': 'INVALID_ARGUMENT'}}]), 'مفتاح Gemini غير صحيح', 'wrong key explained'),
    (err(400, {'error': {'code': 400, 'message': 'User location is not supported for the API use.', 'status': 'FAILED_PRECONDITION'}}), 'غير متاحة من موقع', 'unsupported location explained'),
]
try:
    for fn, needle, label in cases:
        urllib.request.urlopen = fn
        try:
            agent.Agent(user, S).chat([{'role': 'user', 'content': 'س'}]); msg = ''
        except agent.AppError as e:
            msg = str(e)
        check(needle in msg, label)
finally:
    urllib.request.urlopen = orig
check(agent.warm_up(S) is None, 'no local warm-up for Gemini')
print('\nALL PASSED' if not FAILS else '\n%d FAILED' % len(FAILS))
