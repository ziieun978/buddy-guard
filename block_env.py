import json, os, re, subprocess, sys

# .env, .env.local, .env.production 등은 차단. .env.example/.sample/.template은 허용.
ENV = re.compile(r'(?:^|[\s/\\"\'=])\.env(?:\.(?!example|sample|template)[\w.-]+)?(?=$|[\s"\';|&)<>])', re.I)

# git add/commit/push 직전에 비밀키가 들어 있는지 검사 (CLAUDE.md: Secrets & Git Safety)
GIT = re.compile(r'\bgit\b.*?\b(add|commit|push)\b')
SECRETS = [
    ("Groq 키", re.compile(r'gsk_[A-Za-z0-9]{20,}')),
    ("OpenAI 키", re.compile(r'sk-[A-Za-z0-9_-]{20,}')),
    ("Google API 키", re.compile(r'AIza[0-9A-Za-z_-]{35}')),
    ("GitHub 토큰", re.compile(r'gh[pousr]_[A-Za-z0-9]{36,}')),
    ("AWS 키", re.compile(r'AKIA[0-9A-Z]{16}')),
    ("Slack 토큰", re.compile(r'xox[baprs]-[A-Za-z0-9-]{10,}')),
    ("키/비밀번호 대입", re.compile(
        r'(?i)(api[_-]?key|secret|token|passw(?:or)?d|app[_-]?pass\w*)\s*[=:]\s*["\']([^"\']{8,})["\']')),
]
PLACEHOLDER = re.compile(r'(?i)your|example|xxx|<|\*\*\*|changeme|placeholder|os\.environ|getenv')


def git(args, cwd):
    r = subprocess.run(["git"] + args, cwd=cwd, capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    return r.stdout if r.returncode == 0 else ""


def buddy_says(kind):
    """차단했을 때 캐릭터 팝업을 띄운다 (같은 폴더의 notify_done.py). 없으면 팝업만 건너뛴다."""
    script = os.path.join(os.path.dirname(os.path.abspath(__file__)), "notify_done.py")
    if os.path.exists(script):
        subprocess.run([sys.executable, script, "block", kind], text=True, encoding="utf-8",
                       input=json.dumps({k: data.get(k) for k in ("session_id", "transcript_path")}),
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def find_secrets(cmd, cwd):
    """staged 변경(add면 아직 안 올린 변경과 새 파일도)에서 비밀키를 찾아 설명 목록으로 반환."""
    names = git(["diff", "--cached", "--name-only"], cwd).splitlines()
    diffs = [git(["diff", "--cached", "-U0"], cwd)]
    untracked = []
    if re.search(r'\badd\b|\bcommit\b.*\s-\w*a', cmd):
        names += git(["diff", "--name-only"], cwd).splitlines()
        untracked = git(["ls-files", "--others", "--exclude-standard"], cwd).splitlines()
        names += untracked
        diffs.append(git(["diff", "-U0"], cwd))
    found = [f"{n}: .env 파일이 포함됨" for n in names if ENV.search(" " + n)]

    lines, path = [], ""  # (파일, 추가된 줄)
    for line in "\n".join(diffs).splitlines():
        if line.startswith("+++ b/"):
            path = line[6:]
        elif line.startswith("+") and not line.startswith("+++"):
            lines.append((path, line))
    root = git(["rev-parse", "--show-toplevel"], cwd).strip()
    for n in untracked:  # 새 파일은 diff에 안 나오므로 내용을 직접 읽는다
        try:
            with open(os.path.join(root, n), encoding="utf-8") as f:
                lines += [(n, l) for l in f.read(1_000_000).splitlines()]
        except (OSError, UnicodeDecodeError):
            pass  # 읽을 수 없는 파일/바이너리는 검사에서 제외

    for path, line in lines:
        for label, rx in SECRETS:
            m = rx.search(line)
            if m and not PLACEHOLDER.search(m.group(0)):
                found.append(f"{path}: {label} 의심 ({m.group(0)[:6]}...)")
                break
    return list(dict.fromkeys(found))


sys.stderr.reconfigure(encoding="utf-8")  # Windows 기본(cp949)이면 한글 메시지가 깨진다
data = json.load(sys.stdin)
tool = data.get("tool_name", "")
inp = data.get("tool_input", {}) or {}

if tool == "Bash":
    target = inp.get("command", "")
elif tool in ("Read", "Grep", "Glob"):
    target = " ".join(str(inp.get(k, "")) for k in ("file_path", "path", "pattern", "glob"))
else:
    sys.exit(0)

if ENV.search(" " + target):
    print("Blocked: reading .env files is not allowed. Ask the user instead.", file=sys.stderr)
    buddy_says("env")
    sys.exit(2)

if tool == "Bash" and GIT.search(target):
    hits = find_secrets(target, data.get("cwd") or None)
    if hits:
        print("Blocked: 비밀키 의심 항목이 있어요. .env로 옮긴 뒤 다시 시도하세요.\n  "
              + "\n  ".join(hits), file=sys.stderr)
        buddy_says("secret")
        sys.exit(2)
