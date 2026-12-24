# Nalmai · 在 QQ 里同步舞萌 DX 成绩、查看 B50

玩家在私聊绑定水鱼账号，配对后就能在群里用 `@Nalmai /b50` 查看成绩图。已有水鱼成绩的玩家可以直接查图。需要更新成绩时，再根据手头的凭据选择机台或微信路线。

[English](README.en.md)

## 先在本机跑一次

使用 Python 3.11 至 3.13，在项目根目录打开 PowerShell。下面的演示用内存里的测试数据完成绑定、上传、回读和绘图，不连接 QQ、水鱼或机台，也不需要填写密钥。

```powershell
python -m venv .venv
.\.venv\Scripts\python -m pip install -e ".[dev]"
.\.venv\Scripts\python scripts\demo.py
```

四个进程同时拿同一张授权票上传，会提交几次？[并发测试](tests/test_wechat_multiprocess.py)让四个进程各自打开 SQLite，等它们全部就绪再一起放行。只有一个进程能写入模拟上传记录，另外三个收到 `WECHAT_TOKEN_INVALID`。测试还覆盖写入后进程崩溃的情形。

```powershell
.\.venv\Scripts\python -m pytest -q tests/test_wechat_multiprocess.py
```

看到“上传 1 条”后，打开 `data/demo-b50.png` 查看示例。

[离线演示](scripts/demo.py) · [同步状态](src/nalmai/services/sync.py) · [成绩图](src/nalmai/services/b50.py) · [并发测试](tests/test_wechat_multiprocess.py)

## 玩家第一次使用

私聊发送 `/bind <QQ号码> <Import-Token>`，绑定成功后再私聊发送 `/pair`。五分钟内回到目标群，发送 `@Nalmai /pair <配对码>`，然后发送 `@Nalmai /b50`。请勿将 Import-Token、机台凭据或微信授权链接发到群里。

| 命令 | 推荐会话 | 行为 |
|---|---|---|
| `@Nalmai /help` | 群聊或私聊 | 查看指令说明、使用位置和当前开放状态 |
| `/bind <QQ号码> <Import-Token>` | 私聊 | 验证并加密保存水鱼绑定 |
| `/pair` | 私聊 | 生成 8 位、5 分钟有效的一次性配对码 |
| `@Nalmai /pair <配对码>` | QQ 群 | 将当前群身份关联到私聊绑定；用后即失效 |
| `SGWCMAID...` | 私聊/安全入口 | 启用机台适配器后读取基础成绩并热更新水鱼 |
| `/wechat` | 私聊 | 创建 5 分钟有效的本机 Windows 微信 OAuth 更新任务 |
| `@Nalmai /b50` 或 `@Nalmai b50` | 群聊或私聊 | 查询并生成同一套高信息密度 B50 PNG |
| `@Nalmai /status` | 群聊或私聊 | 查看 QQ 连接和绑定状态 |
| `@Nalmai /unbind` | 私聊 | 删除本地绑定和加密凭据 |

## 成绩提交后如何判断结果

在同一个同步服务实例内，同一用户的任务依次运行。不同用户同时提交相同凭据时，后一个任务会等待前一个完成，水鱼确认接收全部记录后，凭据在默认五分钟内不能重复使用，即使随后的回读超时。这个去重记录保存在进程内，重启后不会保留。

水鱼已经接收成绩、但重新查询超时或 B50 核对失败时，任务会标为 `UPLOADED_UNVERIFIED`。先检查水鱼上的实际成绩，再决定是否重新提交。

### 微信回传中途超时

共享同一个 SQLite 文件的服务进程会先在 `wechat_oauth_sessions.operation_id` 上原子领取回传令牌，再处理成绩、玩家资料或谱面详情。同一令牌只有一个进程能进入外部上传；成绩提交成功后，先传玩家资料，再传详情。详情保存成功会结束会话，此后重复回传会得到 `WECHAT_TOKEN_INVALID`。

领取记录在外部上传前提交。进程在上传开始后退出或请求被取消时，不会自动释放领取记录或重试不确定的外部写入；该令牌在原有效期内保持拒绝状态。先核对水鱼与任务结果，再从 QQ 私聊创建新的微信任务。这个保证只覆盖共享同一 SQLite 文件的进程；使用不同数据库文件或不同主机的部署需要一个共享的事务存储。

成绩和详情接口要求使用 JSON 数值。把游玩次数写成 `true` 或 `"8"` 会返回 HTTP 422。修正为整数后，仍可在当前有效会话中提交。

## 群里多人同时查图时

同一个客户端会合并正在进行的曲目目录请求和同一首歌的曲绘下载。取消一次查图不会打断其他人。内存保留最近使用的 256 张曲绘，超出的图片仍可从磁盘读取。磁盘缓存不可写时，本次查图可以继续使用下载结果。目录或曲绘请求失败后，下次查图会重新尝试。

AstrBot 中，`/nalmai b50` 和 `@机器人 b50` 共用绘图入口。头像优先使用发送者的 QQ 头像，其次是已采集的华立头像，最后使用默认头像。

## 两条华立数据路线的边界

`SGWCMAID...` 机台路线使用可选的 `maimai-py + maimai-ffi`。其中
`maimai-ffi` 是闭源二进制模块；当前返回数据明确只有基础成绩，不包含新的
FC、FS、PC 次数。Nalmai 的处理规则是：

1. 只上传实际取得的基础成绩。
2. FC/FS 缺失时保留水鱼已有值，不清空，也不推测。
3. PC 在 B50 中显示为 `—`，除非响应中存在明确整数值。
4. 二维码必须由已绑定用户在私聊主动提交；这代表写入授权，但不声称华立
   账号与水鱼账号存在可由接口验证的同一身份字段。

Windows 微信 OAuth 路线是独立的全开源网页路线。2026-09-23 的真实脱敏页面
已验证：成绩列表含达成率、DX 分、FC、FS、评级与 SD/DX 类型；曲目详情页含
单谱面游戏次数（PC）及 DX 星数。两种凭据不能互换，因此只发送 SGWC 时不能
从微信网页补出这些字段。
玩家成绩更新通过 `/wechat` 明确创建一次性关联；授权参数和 Cookie
仅存在于采集器内存，本地数据库只保存任务状态、令牌 HMAC 摘要与
B50 谱面的 PC/网页星数。

公共美术资源与玩家成绩分开处理：管理员运行一次采集器即可把收藏页列出的
公共图片写入 AstrBot 的 `data/plugin_data/astrbot_plugin_nalmai/shared_assets/`。
该目录是服务器共享缓存，不保存 Cookie 或 OAuth 参数，也不会进入公开插件包。
素材清单记录原始路径并标记 `redistribution_granted: false`。

## 部署前配置

完成上面的虚拟环境安装后，再生成部署用密钥。

```powershell
.\.venv\Scripts\python scripts\generate_keys.py
```

把输出写入本机 `.env`。不要把 `.env`、`Import-Token` 或 `SGWCMAID...` 提交到仓库或聊天记录。

## 运行测试

```powershell
.\.venv\Scripts\python -m pytest
```

## 启动安全提交 API

```powershell
$env:PYTHONPATH = "src"
.\.venv\Scripts\python -m nalmai.main
```

默认监听 `127.0.0.1:8000`。生产环境必须由 Caddy/Nginx 提供 HTTPS，禁止直接暴露 SQLite、Redis 或内部 API。

## 接入真实 QQ Bot

安装锁定的 QQ 依赖：

```powershell
.\.venv\Scripts\python -m pip install -e ".[qq,dev]"
```

如果要启用 SGWC 基础成绩热更新，额外安装锁定的机台依赖：

```powershell
.\.venv\Scripts\python -m pip install -e ".[qq,arcade,dev]"
```

然后在现有 `.env` 中增加：

```text
NALMAI_ARCADE_PROVIDER=maimai_py
NALMAI_ARCADE_HTTP_PROXY=
```

`maimai-ffi` 是上游发布的闭源平台 wheel，Nalmai 不打包或反编译它；不接受
该依赖时保持 `NALMAI_ARCADE_PROVIDER=unavailable`。

复制 `.env.example` 为 `.env`，完成已有的 Nalmai 密钥配置，然后只在本机填写
`QQ_BOTS` 中的 `id` 与 `secret`。它们分别对应 QQ 管理端的 AppID 与
AppSecret。当前锁定的 `nonebot-adapter-qq==1.7.2` 配置模型还要求存在
小写 `token` 兼容字段；该字段必须按模板保留为空字符串，不填写其他凭据。

启动 WebSocket：

```powershell
.\.venv\Scripts\python -m nalmai.qq_main
```

或者在已安装命令入口后运行：

```powershell
nalmai-qq
```

运行器固定使用 `~httpx+~websockets`，并把框架日志级别限制为 `ERROR`，避免
NoneBot 的普通事件日志或解析警告输出用户标识和消息正文。连接与断开状态由
Nalmai 自己输出不含标识符的提示。首次验证只发送：

```text
群聊：@Nalmai /help
私聊：/status
测试群：@Nalmai /status
```

首次验证通过后，按以下顺序使用：

```text
私聊：/bind <QQ号码> <Import-Token>
私聊：SGWCMAID...
私聊：/pair
目标群：@Nalmai /pair <8位配对码>
目标群：@Nalmai /status
目标群：@Nalmai /b50
```

Import-Token 和 `SGWCMAID...` 不得发送到群聊。

### 面向群友开放

程序没有群友白名单。QQ 管理端允许公开使用后，每位群友按以下流程建立
自己的独立绑定：

```text
1. 私聊 Nalmai：/bind <自己的QQ号码> <自己的Import-Token>
2. 私聊 Nalmai：/pair
3. 5 分钟内在目标群：@Nalmai /pair <8位配对码>
4. 群内：@Nalmai /status
5. 群内：@Nalmai /b50
```

每个 QQ 私聊身份、每个群成员身份以及水鱼绑定均单独隔离。群友不能读取
或覆盖其他人的绑定。配对码只有 8 位、5 分钟有效且只能使用一次。

公开运行默认使用以下保护值：

```text
NALMAI_QQ_EXPENSIVE_COOLDOWN_SECONDS=30
NALMAI_QQ_MAX_CONCURRENT_EXPENSIVE=2
```

`NALMAI_HTTP_TIMEOUT_SECONDS` 必须是大于零的有限数值，`NALMAI_LOCAL_API_PORT`
必须是 1–65535 的整数，冷却秒数必须是大于等于零的有限数值，并发上限必须是
大于等于 1 的整数。启动时会拒绝无效值，避免把错误配置延迟到请求处理阶段。

冷却只应用于 `/bind`、`SGWCMAID...`、`/wechat`、`/b50`；`/help`、
`/status`、`/pair` 与 `/unbind` 不受该冷却影响。并发上限已满时，新请求会
立即收到“稍后重试”，不会无限排队。

QQ 机器人管理端的“服务范围”中，开启“允许被其他 QQ 用户添加使用”和
“允许机器人被添加到任意群聊使用（提供公开服务）”。频道开关不是 Nalmai
当前功能所需。按照管理端要求完成“隐私协议”后，再把机器人邀请到目标群。

`/wechat` 仍是管理员辅助的本机功能：授权采集脚本只连接机器人主机的
`127.0.0.1`，普通群友不能在自己的电脑上远程运行。群友日常自助更新应在
私聊提交 `SGWCMAID...`，且机器人主机必须已经启用机台适配器。

### QQ 事件文件

- `data/qq-events/sanitized/`：默认生成。保留键名、层级、数组长度、空值和标量类型；非空值使用 HMAC 确定性替换。
- `data/qq-events/private/`：默认不生成。只有同时设置 `NALMAI_QQ_CAPTURE_RAW=true` 且消息纯文本严格等于 `/status` 时才写入。
- `/bind`、`SGWCMAID...`、`Import-Token`、`Authorization` 等标记即使误入事件，也会阻止原始文件落盘。
- 整个 `data/qq-events/` 已加入 `.gitignore`。

采集完成后保持 `NALMAI_QQ_CAPTURE_RAW=false`。只提交或发送
`sanitized/` 中的文件，不发送 `private/` 中的文件。

真实脱敏事件已确认：私聊使用 `author.user_openid`，群聊使用
`group_openid + author.member_openid`；两者不相等且 `union_openid` 为空。
因此 Nalmai 使用一次性码显式配对，不猜测跨场景身份关系。SQLite 只保存
HMAC 化后的内部身份键，不保存 OpenID 原文。

## Windows 微信全开源更新

`tools/wechat_capture/` 使用微信 OAuth 获取临时网页会话。它向只监听
`127.0.0.1` 的 Nalmai API 回传解析后成绩，上传水鱼后只读取当前
B50 对应的详情页。脱敏 HTML 和清单仍会保留供本机审计；不写出
Cookie、OAuth 参数或原始 HTML。

当前脚本会向 Clash Verge 临时加载一条精确规则，只把
`tgk-wcaime.wahlap.com:80` 转发到本机 `127.0.0.1:8080`。应用层仍只处理固定
OAuth 回调路径；不安装代理根证书，不解密 HTTPS，也不记录其他请求。脚本在
成功、失败或超时后都会恢复 Clash 原配置。

首次安装，在项目目录的普通 PowerShell 中运行：

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\setup_wechat_capture.ps1
```

每次更新时，先确保 Nalmai QQ 进程正在运行，然后在 QQ 私聊发送：

```text
/wechat
```

看到“授权任务已创建”后，启动并登录 Windows 微信，再使用
“以管理员身份运行”的 PowerShell：

```powershell
# 在含 pyproject.toml 的 Nalmai 项目根目录运行
powershell -ExecutionPolicy Bypass -File .\scripts\run_wechat_capture.ps1
```

程序会先领取 QQ 创建的一次性任务。它先等待用户按 Enter，再即时
生成短时有效的授权链接并复制到剪贴板。
在 Windows 微信“文件传输助手”中立即粘贴、发送并点击。一次授权后程序自动
停止，显示水鱼上传数量和已保存的 B50 详情数量，并输出：

```text
data\wechat-capture\nalmai-wechat-capture-时间.zip
```

完成后在 QQ 私聊发送 `/b50`。不要发送 `.env`、SGWC、Cookie、
微信授权链接或其他代理日志。详细安全边界见
`tools/wechat_capture/README.md`。

## 许可证与第三方代码

本仓库未预设 Nalmai 自身许可证。引入第三方实现前必须由项目方确定许可证策略并维护 `THIRD_PARTY_NOTICES.md` 与 SBOM。无明确许可证的仓库仅用于理解公开交互和测试场景，不复制其代码或资源。


---

[全部项目](https://github.com/7w0nder5)　·　[持续集成](https://github.com/7w0nder5/02-Nalmai/actions)
