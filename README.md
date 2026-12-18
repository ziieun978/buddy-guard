# claude-hooks

Claude Code용 hook 2개 모음. **Windows + Python 3** 전용이에요.

| 파일 | 이벤트 | 하는 일 |
|---|---|---|
| `block_env.py` | `PreToolUse` | `.env` 읽기를 막고, `git add/commit/push` 직전에 비밀키(API 키, 비밀번호 대입 등)를 검사해서 있으면 막아요. 막을 때는 캐릭터가 팝업으로 알려요 (`notify_done.py`와 같은 폴더에 있을 때) |
| `notify_done.py` | `UserPromptSubmit` `PostToolUse` `Stop` | **긴 작업**(1분 이상)일 때만 캐릭터가 말해요. 작업 중에는 1분이 지나면 첫 "아직 하는 중" 팝업, 이후 3분마다, 끝나면 소리와 완료 팝업이에요. 말하는 캐릭터는 내 `/buddy` 펫(이름은 펫 이름, 말투는 펫 종류)이에요. 문구는 매번 랜덤이에요 |

## 설치

1. 파일을 `~/.claude/hooks`에 복사해요. 같은 이름의 파일이 있으면 덮어써지니 먼저 확인하세요.

   ```powershell
   New-Item -ItemType Directory -Force "$HOME\.claude\hooks"
   Copy-Item .\*.py "$HOME\.claude\hooks\"
   ```

2. `~/.claude/settings.json`에 아래를 추가해요. 이미 `hooks`가 있으면 항목만 합쳐 주세요.

   ```json
   {
     "hooks": {
       "PreToolUse": [
         {
           "matcher": "Read|Grep|Glob|Bash",
           "hooks": [{ "type": "command", "command": "python ~/.claude/hooks/block_env.py" }]
         }
       ],
       "UserPromptSubmit": [
         { "hooks": [{ "type": "command", "command": "python ~/.claude/hooks/notify_done.py start" }] }
       ],
       "PostToolUse": [
         { "hooks": [{ "type": "command", "command": "python ~/.claude/hooks/notify_done.py tick" }] }
       ],
       "Stop": [
         { "hooks": [{ "type": "command", "command": "python ~/.claude/hooks/notify_done.py done" }] }
       ]
     }
   }
   ```

3. Claude Code를 새로 시작하고 `/hooks`에서 hook들이 보이는지 확인해요.

긴 작업의 기준은 `notify_done.py` 맨 위 `LONG_SEC`(완료 알림 기준, 60초), `FIRST_TICK_SEC`(첫 중간 알림, 60초), `TICK_SEC`(이후 간격, 180초)로 바꿀 수 있어요.

## 캐릭터 정하는 순서

1. `~/.claude/hooks/buddy.json`이 있으면 그 캐릭터를 써요 (아래).
2. 없으면 내 `/buddy` 펫을 써요. hook 입력에는 펫 정보가 없어서, 대화 기록 파일에 `/buddy`가 남긴 문장(`/buddy pet, a yak named Seatbelt`)에서 종류와 이름을 읽어요. 말투는 yak/cat/dog/owl/turtle(tortoise)만 준비돼 있고, 다른 종류는 이름만 쓰고 말투는 내장 캐릭터 중 세션마다 하나로 정해져요. `/buddy` 문장 형식이 바뀌면 못 찾을 수 있어요.
3. 둘 다 없으면 내장 5종 중 세션마다 하나가 정해져요.

## 내 캐릭터 직접 쓰기 (선택)

`~/.claude/hooks/buddy.json`을 만들면 그 캐릭터만 나와요. `"완료"`(작업이 끝났을 때 문구)만 필수예요. `"중간"`은 작업 중 팝업, `"차단_env"`와 `"차단_secret"`은 `.env`/비밀키를 막았을 때 문구이고, 없으면 기본 문구를 써요.

```json
{
  "name": "내 펫",
  "완료": ["다 됐어.", "오늘도 수고했어."],
  "중간": ["아직 하는 중이야."],
  "차단_env": ["그 파일은 안 돼."], "차단_secret": ["키가 보여서 막았어."]
}
```

내장 캐릭터를 늘리려면 `notify_done.py` 맨 위 `BUDDIES`에 항목을 추가하세요.

## 한계

- 비밀키 검사는 정규식이라 모르는 형식의 키는 놓칠 수 있고, `password = "..."` 같은 패턴은 가짜 경고가 날 수 있어요.
- `git push`는 staged 변경만 검사해요. 이미 커밋된 키는 못 잡아요. 키가 올라갔다면 키를 폐기(rotate)하세요.
- 작업 중 팝업은 도구가 실행될 때만 확인해서, 도구 하나가 오래 도는 동안에는 늦게 뜰 수 있어요.
- 작업 시작 시각은 임시 폴더(`claude-buddy`)에 세션별로 저장돼요. 하루가 지난 기록은 자동으로 지워져요.
- `/buddy` 펫의 말풍선 내용은 읽을 수 없어요. hook 입력, 환경변수, 상태줄 입력에 말풍선 정보가 없어서, 펫의 이름과 종류만 가져오고 말은 hook이 정한 문구예요.
- 팝업이 안 뜨면 Windows 알림 설정과 집중 지원(방해 금지)을 확인하세요.
