import base64, json, os, random, re, subprocess, sys, tempfile, time, winsound

# 캐릭터 알림 hook (Windows 전용). 사용: notify_done.py start | tick | done | block env|secret  (인자 없으면 done)
#   start (UserPromptSubmit): 작업 시작 시각을 기록한다.
#   tick  (PostToolUse):      작업 시작 FIRST_TICK_SEC 뒤 첫 "아직 하는 중" 말풍선, 이후 TICK_SEC마다 띄운다.
#   done  (Stop):             LONG_SEC 이상 걸린 작업이 끝났을 때만 소리 + 말풍선을 띄운다.
#   block (block_env.py가 호출): .env 접근(env)이나 비밀키(secret)를 막았을 때 캐릭터가 알린다.
# 캐릭터를 추가하려면 BUDDIES에 항목만 넣으면 된다.
LONG_SEC = 60        # 이 시간 이상 걸린 작업만 끝났을 때 알린다
FIRST_TICK_SEC = 60  # 작업 중 첫 알림 시각
TICK_SEC = 180       # 첫 알림 이후 알림 간격

BUDDIES = {
    "야크": {
        "완료": ["음메... 끝났어.", "다 됐어. 벨트 풀어도 돼.", "...됐다.", "되새김 끝.", "털 한 올 안 빠뜨리고 끝냈어.", "벨트 단단히 맸지? 도착했어."],
        "중간": ["음메... 아직 가는 중이야.", "벨트 매고 기다려.", "천천히 되새기는 중."],
        "차단_env": ["음메! 그 파일은 못 열어.", "벨트 단단히 맸어. .env는 안 돼."],
        "차단_secret": ["털에 비밀이 묻었어. 올리지 마.", "음메... 키가 보여. 멈췄어."],
    },
    "고양이": {
        "완료": ["...끝났어.", "뭐, 나쁘지 않네.", "다 했으니 쓰다듬어도 돼.", "내가 시킨 대로 됐네. 잘했어.", "햇볕 쬐러 갈 시간이야."],
        "중간": ["...아직이야. 보채지 마.", "하품 한 번 하고 올게.", "기다리는 것도 실력이야."],
        "차단_env": ["...그건 안 돼. 건드리지 마.", ".env? 발톱으로 막았어."],
        "차단_secret": ["...키가 보이네. 올리면 안 돼.", "내가 먼저 봤어. 커밋은 취소."],
    },
    "강아지": {
        "완료": ["다 했어요!", "끝났어요! 잘했죠?", "멍! 완료!", "꼬리가 멈추질 않아요! 다 됐어요!!", "산책 가요! 일 끝났어요!"],
        "중간": ["열심히 하고 있어요!", "조금만요! 거의 다 왔어요!", "멍멍! 힘내는 중!"],
        "차단_env": ["안 돼요! 그건 비밀이에요!", ".env는 제가 지킬게요! 멍!"],
        "차단_secret": ["멍! 키 발견! 못 올리게 막았어요!", "비밀키 냄새가 나요! 멈췄어요!"],
    },
    "올빼미": {
        "완료": ["수고했어.", "작업 끝. 물 한 잔 마셔.", "부엉, 다 됐다.", "이 시간까지 고생이야. 이제 눈 좀 붙여.", "오늘 코드는 여기까지 해도 좋아."],
        "중간": ["부엉, 아직 진행 중이야.", "물 한 잔 마시고 와도 돼.", "눈은 쉬어. 내가 보고 있을게."],
        "차단_env": ["그 파일은 내가 지켜볼게. 열지 마.", ".env는 밤에도 안 열려."],
        "차단_secret": ["부엉, 키가 섞여 있어. 막았다.", "올리기 전에 .env로 옮겨."],
    },
    "거북이": {
        "완료": ["천천히 와도 도착은 해.", "다 됐어. 서두를 것 없어.", "느리지만 끝냈어.", "토끼는 지금 자고 있을걸.", "등껍질 속에서 잠깐 쉬어."],
        "중간": ["천천히, 천천히...", "아직 가는 중이야. 서두르지 마.", "한 걸음씩 가는 중."],
        "차단_env": ["천천히... 그건 열면 안 돼.", ".env는 등껍질 안에 있어."],
        "차단_secret": ["잠깐, 키가 보여. 멈춰.", "서두르지 마. 키부터 옮기자."],
    },
}
DEFAULT_WORKING = ["아직 작업 중이야...", "조금만 기다려 줘.", "열심히 하는 중이야."]
DEFAULT_BLOCK = {"env": ["그 파일은 열 수 없어요."], "secret": ["비밀키가 보여서 막았어요."]}

mode = sys.argv[1] if len(sys.argv) > 1 else "done"
raw = "" if sys.stdin.isatty() else sys.stdin.read()
data = json.loads(raw) if raw.strip() else {}
sid = data.get("session_id")

# 작업 시작 시각은 임시 폴더에 세션별로 저장한다.
STATE_DIR = os.path.join(tempfile.gettempdir(), "claude-buddy")
state_path = os.path.join(STATE_DIR, re.sub(r"\W", "_", sid) + ".json") if sid else None


def load_state():
    if state_path and os.path.exists(state_path):
        with open(state_path, encoding="utf-8") as f:
            return json.load(f)
    return None


def save_state(state):
    os.makedirs(STATE_DIR, exist_ok=True)
    with open(state_path, "w", encoding="utf-8") as f:
        json.dump(state, f)


# /buddy 펫 정보는 hook 입력에 없어서, 대화 기록(transcript)에 /buddy가 붙여 둔 문장에서 찾는다.
# 예: "/buddy pet, a yak named Seatbelt". 문장 형식이 바뀌면 못 찾고 내장 캐릭터로 대신한다.
PET = re.compile(r"/buddy pet, an? ([A-Za-z][A-Za-z -]*?) named ([^\s.,\"\\]+)")
SPECIES = {"yak": "야크", "cat": "고양이", "dog": "강아지", "owl": "올빼미",
           "turtle": "거북이", "tortoise": "거북이"}  # 영어 종류 → 내장 캐릭터 말투


# 펫 문장은 대화 기록에 매번 있는 게 아니라 가끔만 나온다. 한 번 찾은 펫은 임시 폴더에 기억해 둔다.
PET_CACHE = os.path.join(STATE_DIR, "pet.json")


def transcript_pet():
    """대화 기록 전체에서 가장 최근의 (종류, 이름). 기록에 없으면 마지막으로 찾은 펫, 그것도 없으면 None."""
    path = data.get("transcript_path")
    if path and os.path.exists(path):
        with open(path, "rb") as f:
            found = PET.findall(f.read().decode("utf-8", errors="replace"))
        if found:
            os.makedirs(STATE_DIR, exist_ok=True)
            with open(PET_CACHE, "w", encoding="utf-8") as f:
                json.dump(found[-1], f)
            return found[-1]
    if os.path.exists(PET_CACHE):
        with open(PET_CACHE, encoding="utf-8") as f:
            return tuple(json.load(f))
    return None


def pick_buddy():
    """(이름, 완료 문구 풀, 중간 문구, 차단 문구) 반환. 우선순위: buddy.json > 내 /buddy 펫 > 세션별 내장 캐릭터."""
    buddy_file = os.path.join(os.path.expanduser("~"), ".claude", "hooks", "buddy.json")
    if os.path.exists(buddy_file):
        # 형식: {"name": "펫 이름", "완료": [...], "중간": [...],
        #        "차단_env": [...], "차단_secret": [...]}  ("완료"만 필수)
        with open(buddy_file, encoding="utf-8") as f:
            mine = json.load(f)
        pool = mine["완료"]
        block = {k: mine.get("차단_" + k) or DEFAULT_BLOCK[k] for k in DEFAULT_BLOCK}
        return mine["name"], pool, mine.get("중간") or DEFAULT_WORKING, block
    # session_id를 시드로 쓰면 같은 세션에서는 항상 같은 캐릭터. 입력이 없으면 매번 랜덤.
    key = random.Random(sid).choice(list(BUDDIES)) if sid else random.choice(list(BUDDIES))
    pet = transcript_pet()
    if pet:  # 내 펫 종류의 말투를 쓰고, 모르는 종류면 위에서 고른 말투를 쓴다. 이름은 내 펫 이름.
        key = SPECIES.get(pet[0].lower(), key)
    b = BUDDIES[key]
    return (pet[1] if pet else key), b["완료"], b["중간"], {k: b["차단_" + k] for k in DEFAULT_BLOCK}


def ps_str(s):
    return "'" + s.replace("'", "''") + "'"


def popup(title, line, beep):  # beep: winsound 소리 코드, None이면 무음
    ps = (
        "Add-Type -AssemblyName System.Windows.Forms,System.Drawing;"
        "$n = New-Object System.Windows.Forms.NotifyIcon;"
        "$n.Icon = [System.Drawing.SystemIcons]::Information;"
        "$n.Visible = $true;"
        f"$n.ShowBalloonTip(5000, {ps_str(title)}, {ps_str(line)}, 'None');"
        "Start-Sleep -Seconds 6;"
        "$n.Dispose()"
    )
    encoded = base64.b64encode(ps.encode("utf-16-le")).decode()
    if beep is not None:
        winsound.MessageBeep(beep)
    subprocess.Popen(
        ["powershell", "-NoProfile", "-WindowStyle", "Hidden", "-EncodedCommand", encoded],
        creationflags=0x08000000 | 0x00000200,  # CREATE_NO_WINDOW | CREATE_NEW_PROCESS_GROUP
        stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )


now = time.time()

if mode == "start":
    if sid:
        os.makedirs(STATE_DIR, exist_ok=True)
        for f in os.listdir(STATE_DIR):  # 하루 넘은 옛 상태 파일 정리
            p = os.path.join(STATE_DIR, f)
            if f != "pet.json" and now - os.path.getmtime(p) > 86400:
                os.remove(p)
        save_state({"start": now, "last": now - (TICK_SEC - FIRST_TICK_SEC)})  # 첫 알림만 FIRST_TICK_SEC에

elif mode == "tick":
    state = load_state()
    if state and now - state["last"] >= TICK_SEC:
        state["last"] = now
        save_state(state)
        name, _, working, _ = pick_buddy()
        popup(name, random.choice(working), beep=None)

elif mode == "block":
    kind = sys.argv[2]
    name, _, _, block = pick_buddy()
    popup(name + " 🚫", random.choice(block[kind]), beep=winsound.MB_ICONHAND)

else:  # done
    if sid:
        state = load_state()
        if state is None or now - state["start"] < LONG_SEC:
            sys.exit(0)  # 시작 기록이 없거나 짧은 작업이면 조용히 끝낸다
        os.remove(state_path)
    name, pool, _, _ = pick_buddy()
    popup(name, random.choice(pool), beep=winsound.MB_OK)

sys.exit(0)
