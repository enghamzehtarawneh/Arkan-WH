# Eid offline with Ollama: its own API (context size + thinking off), short tool results, long timeout; LM Studio keeps the OpenAI format
import io, json, os, sys, tempfile, urllib.error, urllib.request
os.environ['WMS_DATA'] = tempfile.mkdtemp(prefix='wms_local_')
sys.path.insert(0, '/home/claude/wms')
from app import agent, db
db.init()
FAILS = []
def check(c, m):
    print(('ok   ' if c else 'FAIL ') + m); (None if c else FAILS.append(m))
user = {'id': 1, 'role': 'admin', 'full_name': 'مدير النظام'}
seen = []
def fake_ollama(url, body, headers):
    seen.append((url, json.loads(json.dumps(body))))
    if len(seen) == 1:
        return {'model': body['model'], 'done': True, 'message': {'role': 'assistant', 'content': '', 'thinking': '',
                'tool_calls': [{'function': {'name': 'low_stock_items', 'arguments': {}}}]}}
    return {'model': body['model'], 'done': True, 'message': {'role': 'assistant', 'content': 'لا توجد أصناف تحت الحد الأدنى.'}}
res = agent.Agent(user, {'ai_provider': 'openai', 'ai_model': 'qwen3.5:4b'}, caller=fake_ollama).chat([{'role': 'user', 'content': 'شو الناقص؟'}])
url, b = seen[0]
check(url == 'http://localhost:11434/api/chat', 'default setting uses Ollama\'s own API (%s)' % url)
check(b['think'] is False and b['stream'] is False and b['options']['num_ctx'] == 16384, 'thinking off, context 16384, no streaming')
check(b['messages'][0]['role'] == 'system' and b['tools'][0]['type'] == 'function', 'system prompt and tools sent')
tool_msg = seen[1][1]['messages'][-1]
check(tool_msg['role'] == 'tool' and tool_msg['tool_name'] == 'low_stock_items' and len(tool_msg['content']) <= 8000, 'tool result returned with its name, kept short')
check(seen[1][1]['messages'][-2]['tool_calls'][0]['function']['name'] == 'low_stock_items', 'assistant tool call passed back')
check(res['reply'] == 'لا توجد أصناف تحت الحد الأدنى.', 'final answer returned')
check(b['keep_alive'] == '24h' and b['options']['num_predict'] == 1024, 'model kept in memory between questions; reply length capped')
sysmsg = b['messages'][0]['content']
check('الساعة' not in sysmsg and 'مدير النظام' not in sysmsg, 'fixed instructions: no time or user name (Ollama can reuse its cache)')
check(b['messages'][-1]['content'].startswith('[اليوم') and 'شو الناقص؟' in b['messages'][-1]['content'], 'date, time and user go with the question')
check(seen[1][1]['messages'][0]['content'] == sysmsg, 'same fixed instructions on every call')
seen.clear()
agent.Agent(user, {'ai_provider': 'openai', 'ai_model': 'qwen3.5:4b', 'ai_base_url': 'http://127.0.0.1:11434'}, caller=fake_ollama).chat([{'role': 'user', 'content': 'س'}])
check(seen[0][0] == 'http://127.0.0.1:11434/api/chat', 'address without /v1 also works')
# history kept short for a local model; English users share the same fixed instructions
seen.clear()
hist = []
for i in range(5):
    hist += [{'role': 'user', 'content': 'سؤال %d ' % i + 'س' * 3000}, {'role': 'assistant', 'content': 'جواب %d' % i}]
hist.append({'role': 'user', 'content': 'السؤال الأخير'})
agent.Agent(user, {'ai_provider': 'openai', 'ai_model': 'qwen3.5:4b'}, caller=fake_ollama, lang='en').chat(hist)
msgs = seen[0][1]['messages']
check(len(msgs) <= 1 + 6 and all(len(m['content']) <= 2000 + 400 for m in msgs[1:]), 'short history: last 6 messages, 2000 characters each')
check(msgs[0]['content'] == sysmsg and 'English' in msgs[-1]['content'], 'English users: same instructions, language note goes with the question')
# warm-up: loads the model + fixed instructions + tools in the background
warm = []
th = agent.warm_up({'ai_provider': 'openai', 'ai_model': 'qwen3.5:4b'}, caller=lambda u, b, h: warm.append((u, b)) or {'message': {'content': ''}})
th.join(5)
wu, wb = warm[0]
check(wu == 'http://localhost:11434/api/chat' and wb['options']['num_predict'] == 1 and wb['keep_alive'] == '24h', 'warm-up sends a one-token request that keeps the model loaded')
check(wb['messages'][0]['content'] == sysmsg and len(wb['tools']) == 18 and wb['options']['num_ctx'] == 16384, 'warm-up uses the very same instructions, tools and context size')
check(agent.warm_up({'ai_provider': 'anthropic', 'ai_model': 'x'}) is None and agent.warm_up({'ai_provider': 'openai', 'ai_model': 'm', 'ai_base_url': 'http://localhost:1234/v1'}) is None,
      'no warm-up for Claude or LM Studio')
lm = []
def fake_lm(url, body, headers):
    lm.append((url, body)); return {'choices': [{'message': {'role': 'assistant', 'content': 'تمام'}}]}
r = agent.Agent(user, {'ai_provider': 'openai', 'ai_model': 'local-model', 'ai_base_url': 'http://localhost:1234/v1'}, caller=fake_lm).chat([{'role': 'user', 'content': 'س'}])
check(lm[0][0] == 'http://localhost:1234/v1/chat/completions' and 'think' not in lm[0][1] and r['reply'] == 'تمام', 'LM Studio keeps the OpenAI format')
check(lm[0][1]['max_tokens'] == 1024 and 'keep_alive' not in lm[0][1], 'LM Studio: reply length capped, no Ollama-only fields')
# real HTTP path: timeout + friendly errors
cap = {}
def err(code, payload):
    def f(req, timeout=None):
        cap['timeout'] = timeout; cap['url'] = req.full_url
        raise urllib.error.HTTPError(req.full_url, code, 'err', {}, io.BytesIO(json.dumps(payload).encode()))
    return f
orig = urllib.request.urlopen
try:
    urllib.request.urlopen = err(500, {'error': 'model requires more system memory (9.1 GiB) than is available (5.2 GiB)'})
    try:
        agent.Agent(user, {'ai_provider': 'openai', 'ai_model': 'qwen3.5:9b'}).chat([{'role': 'user', 'content': 'س'}]); msg = ''
    except agent.AppError as e:
        msg = str(e)
    check('ذاكرة الكمبيوتر لا تكفي' in msg and cap['timeout'] == 600, 'not enough memory explained; 600 s timeout for slow PCs')
    urllib.request.urlopen = err(404, {'error': "model 'qwen3.5:4b' not found"})
    try:
        agent.Agent(user, {'ai_provider': 'openai', 'ai_model': 'qwen3.5:4b'}).chat([{'role': 'user', 'content': 'س'}]); msg = ''
    except agent.AppError as e:
        msg = str(e)
    check('اسم النموذج' in msg and 'not found' in msg, 'model not downloaded yet explained')
    def refused(req, timeout=None):
        raise urllib.error.URLError(ConnectionRefusedError(10061, 'refused'))
    urllib.request.urlopen = refused
    try:
        agent.Agent(user, {'ai_provider': 'openai', 'ai_model': 'qwen3.5:4b'}).chat([{'role': 'user', 'content': 'س'}]); msg = ''
    except agent.AppError as e:
        msg = str(e)
    check('Ollama' in msg, 'Ollama not running explained')
finally:
    urllib.request.urlopen = orig
print('\nALL PASSED' if not FAILS else '\n%d FAILED' % len(FAILS))
