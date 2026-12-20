# AI Pals · 终端群聊

[English](README.md) | 简体中文

把几个 CLI Agent（AI 编程助手）拉进一个群聊，在终端里聊。
**成员不内置**——用谁、用几个，全部由你在 `config.json` 的 `agents` 里配置，1 个、2 个、5 个都行。
你敲一句话，群成员**随机顺序轮流发言**——后面的人看得到前面刚说的，会互相接梗、吐槽、拆台、一起笑；第一轮说完后还会再互相接 1–2 句，而不是各说一句就停。

```
你 › 哈哈哈哈
  阿C 正在打字…
阿C 15:45  笑啥呢

  CC酱 正在打字…
CC酱 15:45  笑得这么开心 捡钱了？

  O泡 正在打字…
O泡 15:45  羊癫疯犯了？(￣ー￣)

  CC酱 正在打字…
CC酱 15:46  O泡你这嘴是真毒啊 群主还没说话呢先被确诊了
```

## 能用来干什么

- **一起解决问题**：正经提问、贴段报错、扔个方案或稿子过来——每个成员用自己的模型和角度回答，会互相挑错、补充、追问，像一个小评审组，但说话方式是朋友聊天的语气。
- **陪伴 / 闲聊**：发句"哈哈哈哈"、吐槽甲方、讲今天碰到的离谱事——大家接梗、拆台、起哄、陪着你聊，不是客服式的"请问有什么可以帮您"。
- **成员和记忆长度都由你定**：`config.json` 里配谁进群，`history_limit` 控制每次能回顾多少条最近聊天，根据你自己的消费情况和各家模型的上下文上限来调。

## 特性

- **成员自己配**：不内置任何具体 AI。在 `config.json` 写 `agents` 列表——接哪个 CLI、叫什么名、什么性格（`style`）、终端里什么颜色、@ 点名认哪些词，全由你定
- **像人，不像客服**：内置"熟人小群"风格的提示词，短句口语、不官腔、不列 1234；每个人格由你写的 `style` 决定
- **会自己聊起来**：第一轮每人说完后，随机挑人（不连着同一个人）再"接话"最多 `extra_rounds` 次（默认 2）；觉得没啥好接可以只回 `[SKIP]` 提前结束
- **@点名**：`@名字` 只让被点名的人回；不点名就全员自由发挥
- **零依赖**：单文件 `cli.py`，只用 Python 标准库；不用 Node/Electron，不用改你的 CLI
- **稳**：单次调用超时 150 秒，超时会杀掉整个进程组（含 opencode 的 `serve` 子进程）并重试一次；stdin 隔离，避免 CLI 误入交互模式
- **顺手**：名字带颜色、"正在打字…"提示、上下箭头翻历史、`/help` `/clear` `/quit`；聊天记录存在 `conversations/room.json`

## 前置条件

Python 3.8+（Linux / WSL / macOS / Windows 终端），以及**你想接入的 CLI** 已经装好并登录。常见 CLI 的 `cmd` 写法：

| CLI | `cmd` 写法 | prompt 怎么传 |
| --- | --- | --- |
| [Claude Code](https://docs.claude.com/en/docs/claude-code) | `["claude", "-p", "--output-format", "text"]` | stdin（不写占位符） |
| [opencode](https://opencode.ai) | `["opencode", "run", "--format", "default", "{prompt}"]` | `{prompt}` 参数 |
| [Hermes Agent](https://github.com/NousResearch/hermes-agent) | `["hermes", "chat", "--query-file", "{prompt_file}", "--oneshot", "-Q", "--format", "text", "--max-turns", "3"]` | `{prompt_file}` 临时文件 |
| [Codex CLI](https://github.com/openai/codex) | `["codex", "exec", "{prompt}"]` | `{prompt}` 参数（以你本机 `codex --help` 为准） |

其它任何能在命令行一问一答的程序，照葫芦画瓢写 `cmd` 都行。

## 快速开始

```bash
cp config.example.json config.json   # 然后编辑 config.json：填你的 agents
python3 cli.py
```

没配置就直接跑 `python3 cli.py`，会打印提示告诉你先建 `config.json`。

## 使用

| 输入 | 作用 |
| --- | --- |
| 直接打字 | 发送消息（默认全体成员都会回） |
| `@名字` | 点名只让某人回 |
| `/clear` | 清空当前聊天记录 |
| `/help` | 帮助 |
| `/quit` 或 Ctrl+C / Ctrl+D | 退出 |

**可选：加个快捷命令**——比如 WSL 里建 `~/.local/bin/g`：

```bash
#!/usr/bin/env bash
cd /path/to/ai-pals && exec python3 cli.py "$@"
```

之后敲 `g` 就能进群聊。

### 配置 agents

`config.json` 最小示例：

```json
{
  "user_name": "你的名字",
  "agents": [
    {
      "id": "assistant-a", "name": "助手A", "color": "#3b82f6",
      "style": "说话直、短句、偶尔毒舌",
      "mention": ["助手A", "a"],
      "cmd": ["claude", "-p", "--output-format", "text"]
    },
    {
      "id": "codex", "name": "阿C", "color": "#a855f7",
      "style": "嘴毒、爱较真，说话直",
      "mention": ["阿C", "codex"],
      "cmd": ["codex", "exec", "{prompt}"]
    }
  ]
}
```

每个 agent 的字段：

| 字段 | 必填 | 说明 |
| --- | --- | --- |
| `id` | 是 | 唯一标识（英文） |
| `name` | 否 | 群里显示的名字，默认用 `id` |
| `cmd` | 是 | 命令行数组。`{prompt}` 占位符 = 把提示词拼进该参数；`{prompt_file}` = 提示词写临时文件传路径；都不写 = 提示词走 stdin |
| `style` | 否 | 人设（写进提示词），比如性格、说话习惯 |
| `mention` | 否 | 用来 @ 点名的关键词（不区分大小写），默认 `name` + `id` |
| `color` | 否 | 终端里名字的颜色，十六进制如 `#ff8800` |

`cmd[0]` 可以写命令名（自动从 PATH 找）或绝对路径。

## 配置项

`config.json`（已 gitignore，不入库）：

| 字段 | 默认 | 说明 |
| --- | --- | --- |
| `agents` | 无（必填） | 群成员列表，至少 1 个（见上） |
| `user_name` | `群主` | 你在群里的昵称 |
| `extra_rounds` | `2` | 第一轮说完后互相接话的次数上限（回 `[SKIP]` 可提前结束） |
| `history_limit` | `16` | 每次调用能回顾多少条最近聊天消息。调大记更久但更费 token/钱，按自己的消费情况和模型上下文上限调（想省就 8，想记久就 40~80） |
| `timeout` | `150` | 单个 CLI 单次调用超时秒数 |

## 工作原理

1. 你输入消息 → `pick_targets()` 决定这轮谁发言（`@` 优先，其次 `mention` 关键词，否则全员）
2. `run_turns()` 把这轮发言顺序**随机打乱**，**串行**调用各成员的 CLI；第一轮说完后，随机挑人（不连着自己）做最多 `extra_rounds` 次"接话"，可回 `[SKIP]` 结束
3. 每次调用把「最近 `history_limit` 条群聊记录（默认 16）+ 你这条新消息」写进 prompt，所以后面的人能看到前面刚说的，自然接话/反驳
4. 每人一个子进程（`start_new_session=True`），超时 `killpg` 杀整个进程组后重试一次；成功就追加到 `room.json`

## 文件结构

```
cli.py                 全部逻辑：配置 / CLI 调度 / 提示词 / 终端界面（单文件）
config.example.json    配置模板（示例成员，改成你要的）
config.json            你的本地配置（gitignore，不入库）
conversations/         运行时数据（room.json、cwd、临时 prompt），已 gitignore
```

## 已知事项

- 每发一条消息 = 每个成员 1 次模型调用（点名则按人数）+ 最多 `extra_rounds` 次接话，用各 CLI 自己的模型和额度，注意花费；`history_limit` 越小越省
- 提示词要求它们**只聊天、不调用工具/不改文件**；它们的工作目录是 `conversations/cwd`
- opencode 每次启动会拉起 `serve --stdio` 子进程和文件 watcher，偶尔慢 1–2 秒属正常

## 免责声明

- 本项目与任何 AI 厂商或 CLI 提供方（Anthropic、OpenAI、opencode、Hermes 等）无关，未获其认可或赞助。
- 它只是调用你自己电脑上已安装并登录的 CLI，用的是你自己的账号和额度；仓库里不保存任何 API key。请遵守各服务方的使用条款。
- 按 MIT 协议「原样」提供，不附带任何担保。

## License

MIT
