"""
OpenRouter Chat — single-file Flask app
----------------------------------------
A polished, ChatGPT-style streaming chat interface backed by OpenRouter
(default model: nvidia/nemotron-3-super-120b-a12b:free).

Setup:
    pip install flask openai python-dotenv

    Create a .env file next to this script:
        OPENROUTER_API_KEY=sk-or-xxxxxxxx

Run:
    python app.py

Then open http://127.0.0.1:5000
"""

import os
import json
import time
from dotenv import load_dotenv
from openai import OpenAI
from flask import Flask, request, Response, render_template_string, jsonify

load_dotenv()

API_KEY = os.getenv("OPENROUTER_API_KEY")
if not API_KEY:
    raise ValueError("OPENROUTER_API_KEY is missing from .env")

DEFAULT_MODEL = "nvidia/nemotron-3-super-120b-a12b:free"

client = OpenAI(
    base_url="https://openrouter.ai/api/v1",
    api_key=API_KEY,
)

app = Flask(__name__)

# ----------------------------------------------------------------------------
# Backend: streams tokens back to the browser as Server-Sent Events (SSE)
# ----------------------------------------------------------------------------

@app.route("/api/chat", methods=["POST"])
def chat():
    data = request.get_json(force=True) or {}
    messages = data.get("messages", [])
    model = data.get("model") or DEFAULT_MODEL

    if not messages:
        return jsonify({"error": "No messages provided"}), 400

    def generate():
        try:
            stream = client.chat.completions.create(
                model=model,
                messages=messages,
                stream=True,
                extra_headers={
                    "HTTP-Referer": "http://localhost",
                    "X-Title": "OpenRouter Chat",
                },
            )
            for chunk in stream:
                if not chunk.choices:
                    continue
                delta = chunk.choices[0].delta
                token = getattr(delta, "content", None)
                if token:
                    payload = json.dumps({"token": token})
                    yield f"data: {payload}\n\n"
            yield f"data: {json.dumps({'done': True})}\n\n"
        except Exception as e:
            err = json.dumps({"error": str(e)})
            yield f"data: {err}\n\n"

    return Response(generate(), mimetype="text/event-stream", headers={
        "Cache-Control": "no-cache",
        "X-Accel-Buffering": "no",
    })


@app.route("/api/models", methods=["GET"])
def models():
    # A short curated list; user can still type a custom model id in the UI.
    return jsonify([
        DEFAULT_MODEL,
        "meta-llama/llama-3.3-70b-instruct:free",
        "google/gemini-2.0-flash-exp:free",
        "deepseek/deepseek-chat-v3.1:free",
        "qwen/qwen-2.5-72b-instruct:free",
    ])


# ----------------------------------------------------------------------------
# Frontend: single-page chat UI (dark, minimal, streaming, markdown-lite)
# ----------------------------------------------------------------------------

PAGE = """
<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>OpenRouter Chat</title>
<style>
  :root{
    --bg:#0d0f14; --panel:#151822; --panel-2:#1b1f2b; --border:#262b3a;
    --text:#e7e9ef; --muted:#8b91a5; --accent:#7c9fff; --accent-2:#5b7fff;
    --user-bubble:#2a3350; --bot-bubble:#171b26; --radius:14px;
    --danger:#ff6b6b;
  }
  *{box-sizing:border-box;}
  html,body{height:100%;}
  body{
    margin:0; background:var(--bg); color:var(--text);
    font-family:-apple-system,BlinkMacSystemFont,"Segoe UI",Inter,Roboto,sans-serif;
    display:flex; flex-direction:column;
  }
  header{
    padding:14px 20px; border-bottom:1px solid var(--border);
    display:flex; align-items:center; justify-content:space-between;
    background:linear-gradient(180deg,var(--panel),transparent);
    flex-shrink:0;
  }
  .brand{display:flex; align-items:center; gap:10px; font-weight:600; font-size:15px;}
  .dot{width:9px;height:9px;border-radius:50%;background:var(--accent);
    box-shadow:0 0 12px var(--accent); animation:pulse 2s infinite;}
  @keyframes pulse{0%,100%{opacity:1;}50%{opacity:.4;}}
  select{
    background:var(--panel-2); color:var(--text); border:1px solid var(--border);
    border-radius:8px; padding:6px 10px; font-size:12px; outline:none; cursor:pointer;
  }
  main{
    flex:1; overflow-y:auto; padding:24px 16px 8px;
    display:flex; justify-content:center;
  }
  .chat-col{width:100%; max-width:780px; display:flex; flex-direction:column; gap:18px;}
  .msg{display:flex; gap:12px; animation:rise .25s ease;}
  @keyframes rise{from{opacity:0; transform:translateY(6px);} to{opacity:1; transform:translateY(0);}}
  .avatar{
    width:30px; height:30px; border-radius:9px; flex-shrink:0;
    display:flex; align-items:center; justify-content:center;
    font-size:14px; font-weight:700;
  }
  .msg.user .avatar{background:var(--accent-2); color:#fff;}
  .msg.bot .avatar{background:#2c3550; color:var(--accent);}
  .bubble{
    padding:12px 15px; border-radius:var(--radius); line-height:1.55;
    font-size:14.5px; max-width:100%; white-space:pre-wrap; word-wrap:break-word;
  }
  .msg.user .bubble{background:var(--user-bubble); border:1px solid #37426b;}
  .msg.bot .bubble{background:var(--bot-bubble); border:1px solid var(--border);}
  .bubble code{
    background:#0b0d13; padding:2px 6px; border-radius:5px; font-size:13px;
    font-family:"SFMono-Regular",Consolas,Menlo,monospace;
  }
  .bubble pre{
    background:#0b0d13; padding:12px; border-radius:10px; overflow-x:auto;
    border:1px solid var(--border); margin:8px 0;
  }
  .bubble pre code{background:none; padding:0;}
  .typing{display:flex; gap:4px; padding:4px 0;}
  .typing span{
    width:6px; height:6px; border-radius:50%; background:var(--muted);
    animation:bounce 1.2s infinite;
  }
  .typing span:nth-child(2){animation-delay:.15s;}
  .typing span:nth-child(3){animation-delay:.3s;}
  @keyframes bounce{0%,60%,100%{transform:translateY(0); opacity:.4;} 30%{transform:translateY(-5px); opacity:1;}}
  footer{
    padding:14px 16px 20px; display:flex; justify-content:center; flex-shrink:0;
    background:linear-gradient(0deg,var(--bg) 60%,transparent);
  }
  .input-wrap{
    width:100%; max-width:780px; display:flex; gap:10px; align-items:flex-end;
    background:var(--panel-2); border:1px solid var(--border); border-radius:16px;
    padding:10px 10px 10px 16px;
  }
  textarea{
    flex:1; background:transparent; border:none; outline:none; color:var(--text);
    font-size:14.5px; font-family:inherit; resize:none; max-height:160px; line-height:1.5;
  }
  textarea::placeholder{color:var(--muted);}
  button.send{
    background:var(--accent); border:none; color:#0d0f14; font-weight:700;
    width:38px; height:38px; border-radius:11px; cursor:pointer; flex-shrink:0;
    display:flex; align-items:center; justify-content:center; transition:transform .15s, background .15s;
  }
  button.send:hover{background:var(--accent-2); transform:scale(1.05);}
  button.send:disabled{opacity:.4; cursor:not-allowed; transform:none;}
  .hint{text-align:center; color:var(--muted); font-size:11px; margin-top:8px;}
  .empty{
    display:flex; flex-direction:column; align-items:center; justify-content:center;
    height:100%; color:var(--muted); text-align:center; gap:8px; padding-top:15vh;
  }
  .empty h1{font-size:22px; color:var(--text); margin:0;}
  .error-bubble{border-color:var(--danger)!important; color:var(--danger);}
  ::-webkit-scrollbar{width:8px;}
  ::-webkit-scrollbar-thumb{background:var(--border); border-radius:8px;}
</style>
</head>
<body>

<header>
  <div class="brand"><span class="dot"></span> OpenRouter Chat</div>
  <select id="modelSelect"></select>
</header>

<main>
  <div class="chat-col" id="chatCol">
    <div class="empty" id="emptyState">
      <h1>What's on your mind?</h1>
      <div>Ask anything — powered by Nemotron via OpenRouter.</div>
    </div>
  </div>
</main>

<footer>
  <div>
    <div class="input-wrap">
      <textarea id="input" rows="1" placeholder="Message the model..."></textarea>
      <button class="send" id="sendBtn" title="Send">➤</button>
    </div>
    <div class="hint">Enter to send · Shift+Enter for new line</div>
  </div>
</footer>

<script>
const chatCol = document.getElementById('chatCol');
const emptyState = document.getElementById('emptyState');
const input = document.getElementById('input');
const sendBtn = document.getElementById('sendBtn');
const modelSelect = document.getElementById('modelSelect');

let history = [];
let busy = false;

// Load model list
fetch('/api/models').then(r => r.json()).then(models => {
  modelSelect.innerHTML = models.map(m => `<option value="${m}">${m.split('/')[1] || m}</option>`).join('');
});

input.addEventListener('input', () => {
  input.style.height = 'auto';
  input.style.height = Math.min(input.scrollHeight, 160) + 'px';
});

input.addEventListener('keydown', e => {
  if (e.key === 'Enter' && !e.shiftKey) {
    e.preventDefault();
    send();
  }
});
sendBtn.addEventListener('click', send);

function escapeHtml(str){
  return str.replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
}

// Very small markdown-lite renderer: code fences + inline code + bold
function renderMarkdown(text){
  let html = escapeHtml(text);
  html = html.replace(/```(\\w*)\\n([\\s\\S]*?)```/g, (_, lang, code) => `<pre><code>${code}</code></pre>`);
  html = html.replace(/`([^`]+)`/g, '<code>$1</code>');
  html = html.replace(/\\*\\*([^*]+)\\*\\*/g, '<strong>$1</strong>');
  return html;
}

function addMessage(role, content){
  emptyState.remove();
  const msg = document.createElement('div');
  msg.className = 'msg ' + role;
  msg.innerHTML = `
    <div class="avatar">${role === 'user' ? 'U' : 'AI'}</div>
    <div class="bubble">${renderMarkdown(content)}</div>
  `;
  chatCol.appendChild(msg);
  window.scrollTo(0, document.body.scrollHeight);
  document.querySelector('main').scrollTop = document.querySelector('main').scrollHeight;
  return msg.querySelector('.bubble');
}

function addTyping(){
  emptyState.remove?.();
  const msg = document.createElement('div');
  msg.className = 'msg bot';
  msg.innerHTML = `<div class="avatar">AI</div><div class="bubble"><div class="typing"><span></span><span></span><span></span></div></div>`;
  chatCol.appendChild(msg);
  document.querySelector('main').scrollTop = document.querySelector('main').scrollHeight;
  return msg;
}

async function send(){
  const text = input.value.trim();
  if (!text || busy) return;
  busy = true;
  sendBtn.disabled = true;

  addMessage('user', text);
  history.push({ role: 'user', content: text });
  input.value = '';
  input.style.height = 'auto';

  const typingEl = addTyping();
  let bubble = null;
  let full = '';

  try {
    const res = await fetch('/api/chat', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ messages: history, model: modelSelect.value })
    });

    const reader = res.body.getReader();
    const decoder = new TextDecoder();
    let buffer = '';

    while (true) {
      const { done, value } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });
      const lines = buffer.split('\\n\\n');
      buffer = lines.pop();

      for (const line of lines) {
        if (!line.startsWith('data: ')) continue;
        const payload = JSON.parse(line.slice(6));

        if (payload.error) {
          typingEl.remove();
          const b = addMessage('bot', 'Error: ' + payload.error);
          b.classList.add('error-bubble');
          busy = false; sendBtn.disabled = false;
          return;
        }
        if (payload.done) continue;

        if (!bubble) {
          typingEl.remove();
          bubble = addMessage('bot', '');
        }
        full += payload.token;
        bubble.innerHTML = renderMarkdown(full);
        document.querySelector('main').scrollTop = document.querySelector('main').scrollHeight;
      }
    }

    history.push({ role: 'assistant', content: full });
  } catch (err) {
    typingEl.remove();
    const b = addMessage('bot', 'Connection error: ' + err.message);
    b.classList.add('error-bubble');
  }

  busy = false;
  sendBtn.disabled = false;
  input.focus();
}
</script>
</body>
</html>
"""


@app.route("/")
def index():
    return render_template_string(PAGE)


if __name__ == "__main__":
    app.run(debug=True, port=5000)