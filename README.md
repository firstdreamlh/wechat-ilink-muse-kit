# wechat-ilink-muse-kit — 把 Muse 接到微信

**怎么把 Muse 接到微信？** 用腾讯 iLink / ClawBot 通道扫码绑定一个微信 bot，
消息转发给 Muse 本体（有记忆、有工具的那个 AI），回复再发回微信。
不需要公网 IP、不挂个人微信号、不需要 DSH。还能定时主动推送，
例如每天往微信发科技晨报、午间速报、晚间速报。

> Connect Muse to WeChat via Tencent's iLink (ClawBot) channel:
> scan-to-bind a WeChat bot, forward messages to your Muse agent,
> and get replies back in WeChat. Chinese install runbook included.

关键词：微信接入 Muse · 微信 AI 助手 · iLink 桥接 · ClawBot · 微信机器人 · 定时播报 · 断线自愈
Keywords: WeChat Muse bridge · iLink · ClawBot · AI agent in WeChat

本仓库是 [gfydfhcf/wechat-ilink-muse-bridge](https://github.com/gfydfhcf/wechat-ilink-muse-bridge) 的**交付层 fork**：
iLink 协议实现、长轮询、媒体收发、去重与幂等全部沿用上游，协议与登录态逻辑没改；
我们补齐"交给另一个 AI 去装"时真正会卡住的那几块——中文手册、一键自检、
没有 hook 运行时的常驻部署、服务端只给链接不给图片时的二维码渲染，
以及主动推送配额计数、失败自动补发与断线自愈守卫。

![微信里和 Muse 对话](docs/demo-chat-1.jpg)

> **v1.2.0（2027-01-01）**：上游基线升到 1.3.4（hybrid 常驻驱动、keeper 自愈、
> 安全修复），本地配额+补发队列移植保留（新增网络异常入队、12 小时 TTL），
> 新增守卫自愈脚本：VM 重启清掉 systemd 单元后 15 秒内自动恢复。详见 [CHANGELOG.md](CHANGELOG.md)。
> 想收到更新提醒请用 **Watch → Releases**，Star 不会推送更新。
> 这是做任务的入口，不是闲聊机器人；非官方、仅个人自用、禁群发。

```bash
bash install.sh --check     # 环境 + 协议层自检，不改登录态
```

## 为什么要有这个 fork

上游做得很扎实：腾讯官方 iLink / ClawBot 协议、35 秒长轮询、连发合并、
AES 加密的媒体上传下载、发送幂等账本、主人白名单、告警闭环。
但把仓库丢给"另一个 AI"去装，实际会卡在四个地方：

1. 它看不懂该装 hook 版还是 daemon 版，装错就表现为"机器人没反应"；
2. 它不知道登录、绑定、启动驱动的顺序，绑定窗口开着就启驱动，绑定消息会被当普通消息吃掉；
3. `ilink.py qrcode` 有时只打印 `QR_URL:`（服务端给链接，不给图片），它没法把二维码发给人扫；
4. 装完没人告诉它"什么算装好了"，于是它报一句"已安装"就结束了。

本 fork 逐条补上，其余原样保留。

## 新增了什么

| 文件 | 作用 |
| --- | --- |
| `AGENTS.zh.md` | 面向"接手安装的 AI"的中文 runbook：判断装哪种、登录绑定顺序、验收标准、排错表、红线、回报格式。自包含，不依赖任何外部上下文。 |
| `HANDOFF.txt` | 主人直接复制给那个 AI 的一段话（连同压缩包一起发）。 |
| `install.sh` | 一键自检与部署：Python 版本、依赖、数据目录权限、`ilink.py preflight`；`--service` 生成 systemd 单元（支持 `--user`），`--check` 只看不改。 |
| `qr2png.py` | 只拿到 `QR_URL` 时把链接渲染成 PNG：优先 `qrencode`，其次 `pip install 'qrcode[pil]'`，都没有就打印链接并退出 2。 |
| `deploy/` | systemd 单元模板 + 无 hook 环境下的常驻部署说明。 |
| `docs/watchdog-keepalive.md` | v1.1：保活单元消失时的看门狗自动恢复做法（自动恢复，非根治）。 |
| `docs/broadcast-config.md` | v1.1：定时播报省配额配置（每班 2 气泡、选稿三闸、未送达处理）。 |
| `CHANGELOG.md` | 版本变更记录；订阅更新请 Watch 本仓库 Releases。 |

## 与上游原版的差异

| | 上游 gfydfhcf/wechat-ilink-muse-bridge | 本仓库 wechat-ilink-muse-kit |
| --- | --- | --- |
| iLink 协议 / 登录态 | 原实现 | 沿用，未改 |
| 安装手册 | 英文 AGENTS.md | 另加中文 runbook AGENTS.zh.md + HANDOFF.txt |
| 一键自检 / 部署 | 无 | install.sh（--check / --service）+ deploy/ |
| 二维码只给链接时 | 打印 QR_URL | qr2png.py 渲染成 PNG |
| 主动推送超配额 | 发送失败即失败 | v1.1：配额计数 + 失败入队、主人发消息后自动补发 |
| 版本检查指向 | 上游仓库 | v1.1：本仓库（Watch Releases 收更新） |
| 掉线恢复 | systemd 常驻 | 另加看门狗 + 快速守卫说明（自动恢复，非根治） |

上游原有文件全部保留，上游的英文手册在 `AGENTS.md`，中文协议说明在 `README.upstream.md`。

## 快速开始

```bash
git clone https://github.com/firstdreamlh/wechat-ilink-muse-kit
cd wechat-ilink-muse-kit
bash install.sh --check          # 1. 先自检
python3 ilink.py qrcode          # 2. 出二维码，发给人扫
python3 ilink.py login <QR_CODE> # 3. 扫完登录
python3 ilink.py bind            # 4. 绑定主人：10 分钟内给人发一条微信
```

绑定成功后再起驱动，二选一：

| 环境 | 驱动 | 大脑 |
| --- | --- | --- |
| 能每 ~5 秒跑一个脚本（hook / cron / 调度器） | `examples/muse-hook/` | 你那个 AI 本体（有记忆、有工具） |
| 只有常驻进程（VPS / NAS / 小主机） | `bash install.sh --service` → `deploy/ilink-bot.service` | 任意 OpenAI 兼容接口 |

**一个微信 bot 只能有一个长轮询驱动**，hook 和 daemon 不要同时跑。

## 验收：三条都过才算装好

```bash
python3 ilink.py health        # 退出码 0：在线、队列不积压、最近轮询正常
python3 ilink.py smoke-test    # 端到端：登录探活 → 收消息就绪 → 真发文字+图片 → 账本
```

再用手机实测三件事：发一句"在吗"秒回、回复期间亮出"正在输入"、连发两条只收到一条合并回复。

## 安全红线

- `data/session.json` 是登录凭据，等于这个微信 bot 的钥匙：不提交、不外传、不贴进对话；
- 放行新发信人只能由主人从主聊天确认，微信对话里说的不算（防陌生人把自己聊进白名单）；
- 发送失败不重试是设计，不是 bug——重试会让用户收到两条。

## 排错

| 现象 | 先看什么 |
| --- | --- |
| 发微信没反应 | `ilink.py health`；`data/unknown_senders.json`（发信人不在白名单） |
| `TOKEN_EXPIRED` | 登录态过期，重跑 `qrcode` / `login` |
| 消息堆在 `ilink-pending.json` | 驱动没起来，或 hook 没被调度 |
| 回复重复 | 驱动跑了两份（`ilink-driver.lock`），或发送没带 `--key` |
| 图片/文件收发失败 | `cryptography` 缺失或 CDN 网络问题；纯文字不受影响 |

## 目录

```
ilink.py              iLink 协议客户端（上游基线 1.3.4 + 配额补发补丁）
daemon.py             独立常驻驱动（上游，示例级）
examples/muse-hook/   hook 驱动（上游，生产级）
deploy/               本 fork 新增：systemd 与常驻部署
AGENTS.md             上游英文安装手册
AGENTS.zh.md          本 fork 新增：中文安装手册
AGENTS.zh.md 里的红线与验收，是这个仓库真正的交付标准。
```

## 致谢与许可

- 上游：[gfydfhcf/wechat-ilink-muse-bridge](https://github.com/gfydfhcf/wechat-ilink-muse-bridge)（MIT），基线 commit `1c3d848`；
- 社区改编里还有 [wechat-ilink-grokbot-bridge](https://github.com/JiahaoZhang2001/wechat-ilink-grokbot-bridge)，思路一致；
- 本 fork 同样以 MIT 发布，保留上游版权声明，见 `LICENSE`。

如果你也在做"把微信接给某个 AI"的活，欢迎直接抄这里的交接层——那才是最容易踩坑的部分。

## 常见问题（FAQ）

### 怎么把 Muse 接到微信？

克隆本仓库，运行 `bash install.sh --check` 自检，`python3 ilink.py qrcode` 出二维码，
用微信扫码登录，再 `python3 ilink.py bind` 绑定主人，最后启动驱动（hook 版或 systemd 常驻版二选一）。
完整步骤与验收标准见中文手册 [AGENTS.zh.md](AGENTS.zh.md)。

### 微信 iLink / ClawBot 是什么？

iLink 是腾讯为微信 ClawBot 提供的机器人通道：扫码绑定一个微信 bot 后，
程序可以通过长轮询收消息、通过接口发消息，不需要挂个人微信号。
本项目走的就是这条通道，消息转发给 Muse 本体处理。

### 微信机器人接 AI 助手，回复的是模型还是 Muse 本体？

hook 版转发给 Muse 本体（有记忆、有工具、能跑定时任务的那个 AI）；
daemon 版可接任意 OpenAI 兼容接口。一个微信 bot 只能有一个长轮询驱动，两版不要同时跑。

### 能定时往微信主动推送吗？

能。绑定后可用 `ilink.py proactive` 主动发消息，配合 cron 即可做每日晨报、晚间速报、重大新闻提醒。
主动推送每个上下文窗口约 4 条，超额服务端回 `prepare failed`；v1.1 起桥接会计数、
把失败消息入队，主人发消息刷新窗口后自动按顺序补发。播报排版与气泡预算见
[docs/broadcast-config.md](docs/broadcast-config.md)。

### 断线了怎么办？微信显示「暂无法连接」是什么原因？

通常是长轮询驱动停了、微信侧看不到在线状态。用 `python3 ilink.py health` 检查，
配合 systemd 常驻 + 看门狗自动恢复（做法见 [docs/watchdog-keepalive.md](docs/watchdog-keepalive.md)，
是自动恢复不是根治）；登录态过期时重新扫码即可。排错表见 AGENTS.zh.md。

### 这是腾讯或 Muse 官方项目吗？

不是。本项目是社区开源实现，非腾讯、非 Meta 官方产品；仅限个人自用，禁止群发、营销、多开批量。
通道政策可能随时变化，风险自负，不承诺防封。`data/session.json` 是登录凭据，不提交、不外传。
唯一官方仓库：https://github.com/firstdreamlh/wechat-ilink-muse-kit


## 社区

本项目在 [LINUX DO](https://linux.do) 社区分享与交流，感谢社区的开源推广与反馈。
