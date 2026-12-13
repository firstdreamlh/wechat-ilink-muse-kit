# deploy/ — 没有 hook 运行时就用这里

`daemon.py --llm` 是常驻长轮询驱动：一个进程收微信、调一个 OpenAI 兼容接口、回微信。
它适合没有「每 5 秒跑一段脚本」能力的机器（VPS / NAS / 家里的小主机）。

和 hook 版的差别（别选错）：

| | hook 版（`examples/muse-hook/`） | 本目录（systemd + daemon） |
| --- | --- | --- |
| 大脑 | 装有本插件的那个 AI 本体（有记忆、有工具） | 任意 OpenAI 兼容接口 |
| 可靠性 | 落盘队列、崩溃恢复、告警闭环 | 单进程，重启即恢复，队列在内存 |
| 适用 | 能挂 hook、每 ~5 秒被唤醒 | 只能跑常驻服务 |

## 用

```bash
bash install.sh --service          # 系统级
bash install.sh --service --user   # 用户级（没有 root）
```

会做三件事：生成 `~/.config/ilink-bot.env`（chmod 600）、把单元装到
`/etc/systemd/system/ilink-bot.service`、`enable --now`。

填好 env 再启动：

```
LLM_BASE_URL=https://api.openai.com/v1
LLM_API_KEY=sk-...
LLM_MODEL=gpt-4o-mini
LLM_SYSTEM_PROMPT=你是主人的微信助理，回答简短、先给结论。
```

然后 `systemctl status ilink-bot`、`python3 ilink.py health`。

## 手装（没有 systemd）

```bash
nohup python3 daemon.py --llm >> daemon.log 2>&1 &
python3 ilink.py health
```

## 注意

- 先完成登录和绑定（`AGENTS.zh.md` 第 2、3 节）再启服务，否则绑定消息会被当普通消息吃掉；
- 一个微信 bot 同时只能有一个驱动：别和 hook 版一起跑（`ilink-driver.lock` 会拦，但别赌）；
- `daemon.py` 是示例驱动，发送幂等与队列持久化不如 hook 版，宠物级自用够，别拿来当客服系统。
