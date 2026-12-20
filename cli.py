#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""AI 群聊 · 终端版 —— 默认成员 小哈(Hermes) / CC酱(Claude) / O泡(OpenCode)
零依赖，仅用 Python 标准库。用法: python3 cli.py
想换/加别人？在 config.json 里写 agents 列表即可（见 README）。
"""
import json
import os
import random
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time

BASE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(BASE, "conversations")
os.makedirs(DATA, exist_ok=True)

try:
    import readline  # noqa: F401  让 input() 支持上下箭头翻历史、行编辑
except Exception:
    pass

# ---------------- 配置 ----------------
CONFIG = {}
_cfg_file = os.path.join(BASE, "config.json")
if os.path.exists(_cfg_file):
    try:
        with open(_cfg_file, encoding="utf-8") as _f:
            CONFIG = json.load(_f)
    except Exception:
        CONFIG = {}

WORKDIR = os.path.join(DATA, "cwd")
os.makedirs(WORKDIR, exist_ok=True)

USER_NAME = CONFIG.get("user_name") or "群主"


def _no_agents_help():
    print("还没有配置群成员：请在 config.json 里写 agents 列表（至少 1 个）。")
    print(f"  1) 复制 {os.path.join(BASE, 'config.example.json')} 为 config.json")
    print("  2) 把 agents 改成你想接入的 CLI Agent（几个都行），例如：")
    print("""     "agents": [
       {"id": "claude", "name": "CC酱", "style": "嘴碎爱吐槽",
        "mention": ["CC酱", "claude"],
        "cmd": ["claude", "-p", "--output-format", "text"]},
       {"id": "codex", "name": "阿C", "style": "嘴毒爱较真",
        "mention": ["阿C", "codex"],
        "cmd": ["codex", "exec", "{prompt}"]}
     ]""")
    print("  3) 常见 CLI 的 cmd 写法见 README 的 Configuring agents 一节。")
    sys.exit(1)


def _normalize_agent(a, idx):
    """把 config.json 里的一个 agent 条目补全成内部结构。"""
    if not isinstance(a, dict):
        raise ValueError(f"agents[{idx}] 必须是对象")
    aid = str(a.get("id") or "").strip()
    if not aid:
        raise ValueError(f"agents[{idx}] 缺少 id")
    name = str(a.get("name") or aid).strip()
    cmd = a.get("cmd")
    if isinstance(cmd, str):
        cmd = [cmd]
    if not cmd:
        raise ValueError(f"agents[{idx}] ({aid}) 缺少 cmd")
    cmd = [str(x) for x in cmd]
    # cmd[0] 不是绝对路径时按 PATH 找一下
    if not os.path.isabs(cmd[0]) and os.sep not in cmd[0]:
        found = shutil.which(cmd[0])
        if found:
            cmd[0] = found
    mention = a.get("mention") or [name, aid]
    if isinstance(mention, str):
        mention = [mention]
    mention = [str(m).lower() for m in mention if str(m).strip()]
    return {
        "id": aid,
        "name": name,
        "color": str(a.get("color") or "#888888"),
        "style": str(a.get("style") or "普通人，说话随意"),
        "mention": mention,
        "cmd": cmd,
    }


_raw_agents = CONFIG.get("agents")
if not (isinstance(_raw_agents, list) and _raw_agents):
    _no_agents_help()
AGENTS = [_normalize_agent(a, i) for i, a in enumerate(_raw_agents)]
_ids = [a["id"] for a in AGENTS]
if len(_ids) != len(set(_ids)):
    raise SystemExit("config.json 里 agents 的 id 有重复")

AGENT_BY_ID = {a["id"]: a for a in AGENTS}
NAMES = {a["id"]: a["name"] for a in AGENTS}

ANSI = re.compile(r"\x1b\[[0-9;?]*[ -/]*[@-~]")


def clean(text: str) -> str:
    return ANSI.sub("", text or "").replace("\r\n", "\n").replace("\r", "\n").strip()


TIMEOUT = int(CONFIG.get("timeout") or 150)
# 每次调用带给模型的群聊记录条数：越大记得越久，token 花费越高
HISTORY_LIMIT = int(CONFIG.get("history_limit") or 16)


def _run_cli(cmd, stdin_bytes=None, tries=2):
    """运行 CLI；超时则杀掉整个进程组（含 opencode 的 serve 子进程）并重试一次。"""
    last = None
    for attempt in range(tries):
        p = subprocess.Popen(cmd, cwd=WORKDIR,
                             stdin=subprocess.PIPE if stdin_bytes is not None else subprocess.DEVNULL,
                             stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                             start_new_session=True)
        try:
            out, err = p.communicate(stdin_bytes, timeout=TIMEOUT)
            return p.returncode, out, err
        except subprocess.TimeoutExpired:
            try:
                os.killpg(os.getpgid(p.pid), signal.SIGKILL)
            except Exception:
                try:
                    p.kill()
                except Exception:
                    pass
            try:
                p.communicate(timeout=5)
            except Exception:
                pass
            last = TimeoutError(f"{cmd[0]} 第 {attempt + 1} 次超时（>{TIMEOUT}s）")
    raise last


def call_agent(agent, prompt: str) -> str:
    """按 agent.cmd 调 CLI：
    - 含 {prompt_file} 占位符：把 prompt 写进临时文件，替换成路径
    - 含 {prompt} 占位符：直接替换进参数
    - 都没有：prompt 从 stdin 传入
    """
    cmd = list(agent["cmd"])
    stdin_bytes = None
    tmp_path = None
    if any("{prompt_file}" in tok for tok in cmd):
        fd, tmp_path = tempfile.mkstemp(prefix="gc_q_", suffix=".txt", dir=WORKDIR)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(prompt)
        cmd = [tok.replace("{prompt_file}", tmp_path) for tok in cmd]
    elif any("{prompt}" in tok for tok in cmd):
        cmd = [tok.replace("{prompt}", prompt) for tok in cmd]
    else:
        stdin_bytes = prompt.encode("utf-8")
    try:
        rc, out_b, err_b = _run_cli(cmd, stdin_bytes=stdin_bytes)
    finally:
        if tmp_path:
            try:
                os.remove(tmp_path)
            except Exception:
                pass
    out = out_b.decode("utf-8", "replace")
    err = err_b.decode("utf-8", "replace")
    if rc != 0 and not out.strip():
        raise RuntimeError(f"{agent['id']} exit {rc}: {clean(err)[-500:]}")
    out = clean(out)
    # 去掉某些 CLI 的噪音行：session_id: ... / "> build · model"
    lines = []
    for line in out.split("\n"):
        if re.match(r"^session_id:\s*", line):
            continue
        if re.match(r"^>\s+\S+\s+·\s+", line):
            continue
        lines.append(line)
    return "\n".join(lines).strip()


# ---------------- 状态与历史 ----------------
LOCK = threading.RLock()
STATE = {"messages": []}
STATE_FILE = os.path.join(DATA, "room.json")


def save_state():
    with LOCK:
        tmp = STATE_FILE + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump({"messages": STATE["messages"]}, f, ensure_ascii=False, indent=1)
        os.replace(tmp, STATE_FILE)


def load_state():
    if os.path.exists(STATE_FILE):
        try:
            with open(STATE_FILE, encoding="utf-8") as f:
                STATE["messages"] = json.load(f).get("messages", [])
        except Exception:
            pass


def add_message(role, text, agent=None):
    with LOCK:
        m = {
            "id": int(time.time() * 1000),
            "role": role,
            "agent": agent,
            "name": NAMES.get(agent, USER_NAME if role == "user" else (agent or "")),
            "text": text,
            "ts": time.strftime("%H:%M"),
        }
        STATE["messages"].append(m)
        return m


def history_text(limit=None):
    limit = int(limit if limit is not None else HISTORY_LIMIT)
    with LOCK:
        msgs = [m for m in STATE["messages"] if m["role"] in ("user", "agent")][-limit:]
    if not msgs:
        return "（这是群里第一条消息，还没有历史）"
    parts = []
    for m in msgs:
        who = USER_NAME if m["role"] == "user" else m["name"]
        parts.append(f"<{who}>：{m['text']}")
    return "\n".join(parts)


# ---------------- 提示词 ----------------
ROSTER = "、".join(a["name"] for a in AGENTS)

PREAMBLE = """这是一个熟人小群聊，群里{total}个人：{user}（群主）、{roster}。
你就是「{name}」，你的性格：{style}

说话规矩（很重要，决定像不像真人）：
- 这是熟人之间闲聊，不是客服、不是写文章、不是答题。绝大多数时候只回几个字到一句话，像随手按出来的：能两个字说完别写一句，能一句说完别写一段。
- 千万别端着。反面例子（绝对不要这样）：别人发“哈哈哈哈”，你回“看来你今天遇到什么开心事了，说来听听”——太假了。正常人就是随口一句：“笑啥”“咋了”“又干啥了”“笑得这么开心捡钱了？”
- 顺着别人的话头接：{user}说“甲方又催图了” → “又改？”“第几稿了（笑）”“催命呢”；有人开喷/开玩笑 → 可以接梗、吐槽、怼回去、起哄。真问正经问题才给准话，再展开说清楚。
- 短句，口语，可以不带标点，可以有“草”“啊这”“行吧”“离谱”“？”。不要书面语、不要“其实/确实/不过话说回来/总的来说/首先其次另外”，不要分点、不要 1234、不要总结升华、别每句结尾都“你呢？”“要不要我帮你”。
- 别围着{user}一个人转：这是一群朋友一起聊，看到前面人说了啥可以直接接他的话、吐槽他、笑他、附和他或者拆他台，不一定要回答{user}。
- 好笑的就笑（“哈哈哈哈”“笑死”），有梗就接、就起哄；也可以顺嘴分享你自己“今天碰上的”离谱事、冷笑话，符合人设就行，不必每次都有信息量。
- 严禁这些味儿：作为AI、我这边、希望对你有帮助、如果你需要、随时告诉我、建议你、值得一提的是、不得不说、让我来、总结一下。
- 不要复述{user}刚说的话；也别跟前面刚说过的人一个意思（你看得到他们这轮说了啥，别复读）。
- 前面的人说错了、编了、跑偏了，就直接点名说他，一句“XX你这不对吧”就够；没问题就顺着聊，别硬挑刺。
- 群里有人要解决问题、查东西、出主意时，认真帮到位：给准话、给步骤、给依据，其他人可以补充或纠错；不确定就直说不确定，别为了搞笑耽误正事。
- 只输出你要发到群里的那句话，不要加名字前缀，不要解释你在扮演谁。
- 这是纯聊天，不调用工具、不读写文件、不执行命令。
- 用中文。"""


def preamble_for(agent):
    return PREAMBLE.format(total=len(AGENTS) + 1, user=USER_NAME, roster=ROSTER,
                           name=agent["name"], style=agent["style"])


def build_prompt(agent, user_text):
    return (preamble_for(agent) + "\n\n"
            + "【群聊记录】（越靠后越新；这轮已经有人先说话了，写在里头）\n" + history_text() + "\n\n"
            + f"【{USER_NAME}刚发的消息】\n" + user_text + "\n\n"
            + "现在轮到你（" + agent["name"] + "）在群里说句话。可以直接接" + USER_NAME + "，也可以接前面刚说话的人。"
            + "记住像随手回的一句话：短，随口，别端着。")


def pick_targets(text):
    """群主用 @ 点名了谁就只让谁回；没有 @ 再按名字认；都没点名则全员都回。"""
    low = text.lower()
    at = re.findall(r"@\s*([A-Za-z\u4e00-\u9fff]+)", low)
    if at:
        hit = []
        for m in at:
            for a in AGENTS:
                if a["id"] in hit:
                    continue
                if any((re.search(re.escape(k), m) if not k.isascii()
                        else re.search(r"(?<![a-z])" + re.escape(k) + r"(?![a-z])", m)) for k in a["mention"]):
                    hit.append(a["id"])
        if hit:
            return hit
    hit = []
    for a in AGENTS:
        for k in a["mention"]:
            pat = (re.escape(k) if not k.isascii()
                   else r"(?<![a-z])" + re.escape(k) + r"(?![a-z])")
            if re.search(pat, low):
                hit.append(a["id"])
                break
    return hit or [a["id"] for a in AGENTS]


def ask_one(agent_id, prompt):
    try:
        text = call_agent(AGENT_BY_ID[agent_id], prompt)
        return agent_id, (text or "（歪头）我刚刚走神了……你再说一遍？"), None
    except TimeoutError:
        return agent_id, None, f"{NAMES[agent_id]} 卡住了（重试后还是超时），可能后台进程没起来，稍后再 @他一次"
    except Exception as e:
        return agent_id, None, f"{NAMES[agent_id]} 卡住了：{e}"


EXTRA_ROUNDS = int(CONFIG.get("extra_rounds") if CONFIG.get("extra_rounds") is not None else 2)
SKIP_RE = re.compile(r"^\[?\s*skip\s*\]?[。.!！]*$", re.I)


def build_followup_prompt(agent):
    """第一轮都说完后，给某个人的“接话”提示：可以接，也可以 [SKIP]。"""
    return (preamble_for(agent) + "\n\n"
            + "【群聊记录】（越靠后越新）\n" + history_text() + "\n\n"
            + "刚才群里已经聊了一轮。现在轮到你（" + agent["name"] + "）看他们刚说的："
            + "觉得有值得接的就接一句（吐槽、拆台、反驳、补刀、补个新角度、笑一下都行，还是随手一句，短）；"
            + "懒得说或者没啥好接的，就只输出 [SKIP]。")


def is_skip(text):
    return bool(SKIP_RE.match((text or "").strip()))


def run_turns(user_text, targets):
    """生成一轮群聊的全部发言事件：('pending', aid, None, None) 表示某人开始想，('msg', aid, text, err) 表示说完了。"""
    order = list(targets)
    random.shuffle(order)
    last = None
    for aid in order:
        yield ("pending", aid, None, None)
        _, text, err = ask_one(aid, build_prompt(AGENT_BY_ID[aid], user_text))
        last = aid
        yield ("msg", aid, text, err)
    # 第一轮说完后，再让其他人互相接几句（不是每人只说完一句就停）
    all_ids = [a["id"] for a in AGENTS]
    for _ in range(max(0, EXTRA_ROUNDS)):
        cands = [a for a in all_ids if a != last] or all_ids
        ai = random.choice(cands)
        yield ("pending", ai, None, None)
        _, text, err = ask_one(ai, build_followup_prompt(AGENT_BY_ID[ai]))
        if err:
            yield ("msg", ai, None, err)
            break
        if is_skip(text):
            break
        last = ai
        yield ("msg", ai, text, None)


# ---------------- 终端界面 ----------------
RESET = "\033[0m"
DIM = "\033[2m"
BOLD = "\033[1m"


def hex_to_ansi(hex_color):
    h = str(hex_color or "").lstrip("#")
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    try:
        r, g, b = int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
        return f"\033[38;2;{r};{g};{b}m"
    except Exception:
        return "\033[37m"


COLORS = {"user": "\033[96m"}
for _a in AGENTS:
    COLORS[_a["id"]] = hex_to_ansi(_a["color"])


def paint(who, s):
    return f"{COLORS.get(who, '')}{s}{RESET}"


def clear_line():
    sys.stdout.write("\r\033[K")
    sys.stdout.flush()


def show(m):
    who = "user" if m["role"] == "user" else m.get("agent", "")
    label = USER_NAME if m["role"] == "user" else m.get("name", who)
    head = paint(who, BOLD + label) + f"{DIM} {m.get('ts', '')}{RESET}"
    text = str(m.get("text", ""))
    lines = text.split("\n")
    print(f"{head}  {lines[0]}")
    for ln in lines[1:]:
        print("  " + ln)


HELP = f"""可用指令：
  /help     显示帮助
  /clear    清空当前聊天记录
  /quit     退出（Ctrl+C / Ctrl+D 也行）
其余直接打字发送；@名字 可以点名只让某个人回（现在有：{ROSTER}）。"""


def main():
    load_state()
    print(paint("user", BOLD + "AI 群聊 · 终端版") +
          DIM + f"   （你={USER_NAME}，成员：{ROSTER}；/help 看指令，/quit 退出）" + RESET)
    if os.path.exists(STATE_FILE) and STATE["messages"]:
        print(DIM + f"已载入历史 {len(STATE['messages'])} 条，最后一条 {STATE['messages'][-1].get('ts', '')}" + RESET)
    print()

    while True:
        try:
            text = input(paint("user", f"{USER_NAME} › ") + RESET).strip()
        except (EOFError, KeyboardInterrupt):
            print("\nbye")
            break
        if not text:
            continue
        cmd = text.lower()
        if cmd in ("/quit", "/exit", "/q"):
            print("bye")
            break
        if cmd == "/help":
            print(HELP + "\n")
            continue
        if cmd == "/clear":
            STATE["messages"] = []
            save_state()
            print(DIM + "（聊天记录已清空）" + RESET + "\n")
            continue

        add_message("user", text)
        save_state()
        targets = pick_targets(text)
        try:
            for ev, aid, reply, err in run_turns(text, targets):
                if ev == "pending":
                    sys.stdout.write(paint(aid, f"  {NAMES[aid]}") + DIM + " 正在打字…" + RESET)
                    sys.stdout.flush()
                    continue
                clear_line()
                msg = f"⚠️ {err}" if err else reply
                add_message("agent", msg, aid)
                save_state()
                show(STATE["messages"][-1])
                print()
        except KeyboardInterrupt:
            clear_line()
            print(DIM + "（算了，不说了）" + RESET + "\n")


if __name__ == "__main__":
    main()
