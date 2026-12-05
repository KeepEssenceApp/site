# KeepEssence site

官网 [www.keepessence.app](https://www.keepessence.app) 的源文件。不带 www 的 keepessence.app 留给应用（网页应用、接口和 MCP），不是官网。页面是静态文件；唯一的服务端代码是 `worker.js`，负责接收内测报名。
Source of the KeepEssence website: static pages, plus one small Worker that stores beta sign-ups.

| 路径 | 内容 |
|---|---|
| `index.html` | 英文首页 |
| `zh/index.html` | 中文首页 |
| `install.json` | **安装方式清单，全站和应用里只有这一份**：应用、扩展、快捷方式各条的平台、开放范围、状态、步骤。不随站点发布（`.assetsignore`） |
| `install/index.html`、`zh/install/index.html` | 英文、中文安装页，由 `.build/make_install.py` 从 `install.json` 生成，不要手改。应用里的「开始用」链到这里，不另存一份 |
| `ios/` | 两份签名的 iPhone 快捷指令（正式版、调试版），从 web 仓 `ios/build.py` 的产物原样拷来；版本、字节数、SHA-256 记在 `install.json` 这一条的 `shortcut` 里，`--check` 逐个比对。`ios/latest.json` 由 `.build/make_install.py` 生成，写着现在是哪一版、去哪里装，给快捷指令查新版本用，不要手改 |
| `_headers` | 静态文件的应答头，Cloudflare 部署时读取，本身访问不到：`ios/` 下的快捷指令按下载文件应答（`application/octet-stream`），`ios/latest.json` 允许应用（`https://keepessence.app`）的页面读取。`--check` 查这两条在不在，`--online` 查线上是不是这样应答 |
| `assets/` | 图标、标志、分享图 |
| `llms.txt`、`robots.txt`、`sitemap.xml` | 给搜索引擎和 AI 的说明。`llms.txt` 的文字由 Marketing 写（marketing 仓库 `content/site-refresh-2026-11-27/llms.txt`），这里整份照用 |
| `worker.js` | 接收内测报名（`POST /api/v1/waitlist`），存进 D1 数据库。不发邮件 |
| `migrations/` | 报名数据库的表结构 |
| `.build/make_en.py` | 从中文页生成英文页的脚本 |
| `.build/make_install.py` | 从 `install.json` 生成两个安装页；`--check` 查手改、清单规则和入口；`--online` 再去取每条公开链接 |
| `.build/check.py` | 两个页面的检查：配色是不是 spec 的 token、用词、金色、示例角标、中英结构一致、链接；`llms.txt` 不带旧说法；分享图 |
| `.build/og-draft/` | 分享图的**草稿**，不是线上资源：不在 `assets/`，页面不引用，`.assetsignore` 不让它发布。见里面的 README |

## 怎么看

直接用浏览器打开 `index.html`，或在本目录起一个静态服务器：

```
python3 -m http.server 8000
```

## 怎么改

改中文页 `zh/index.html`。英文页 `index.html` 不要手改：它由脚本从中文页生成，结构、样式和脚本与中文页一致，英文文案写在 `.build/make_en.py` 里；只有英文页要的样式和选项（标语那句允许折行、三个英文独有的来源）也写在那里，不要手改 `index.html`。改完中文页后运行：

```
python3 .build/make_en.py
python3 .build/check.py        # 要有 ../spec 这个仓库在旁边，或者加 --spec <spec 里 design/tokens.css 的路径>
```

`make_en.py` 在中文页有一句英文里没有对应、或英文页里还剩中文时会停下来，列出是哪几句。`check.py` 检查：

- **配色、圆角、字号**是 spec 的设计 token（`design/tokens.css`）：页面里 `tokens:start` 到 `tokens:end` 之间是原样的拷贝，和 spec 差一个值就报错。spec 改了 token，这里改完再跑。
- **用词**：词表里不用的词、品牌稿里写明不能写成已上线的能力（快捷指令、菜单栏、PDF、保留天数、点名某个助手已接通、没逐个试过的浏览器）。
- **金色**只在「值得深挖」的判定和月历的金点上。
- **一个主按钮**：页面上的按钮只有一个标签（申请内测），首屏和结尾各一次。
- **示例**：三张示意卡片（解读、每日摘要、月历）各有「示例」角标。
- 中英两页结构一致，英文页就是 `make_en.py` 生成的那一份，页内链接和引用的文件都在。
- **表单**：英文表单要提供 Worker 接受的每一个值（以前能报名的选项不能没了），中文表单只能有 Worker 接受的值；两页表单只在三个英文独有的来源（Substack、LinkedIn、Medium，英文页原来就有、中文页没有）上不同，别处一样；英文首屏标语那一句（`.nb`）不能是 `nowrap`：「Keep only the essence.」在显示字号下有 345px，比 375px 以下屏幕的正文栏还宽，页面会横向滚动。这几条是静态检查，不跑版面；改了版面要在 320、360、375、390 宽、深浅两色下量一遍文档的 `scrollWidth` 不超过窗口宽。
- **`llms.txt`** 不带旧说法（快捷指令、菜单栏、保留天数、点名助手、报价、没逐个试过的浏览器）。
- **分享图**：草稿（文件名带 DRAFT）不在发布的目录里、页面不引用；`python3 .build/check.py --release` 在分享图还是旧的那张（图里有旧标语）时报错，发布前要这样跑一次。

页面上关于产品能做什么的话，只写 `marketing` 的 `IMPLEMENTATION-FACTS.md` 和验收记录里验过的。

## 安装页怎么改

安装方式只在 `install.json` 里写一份：改它，不改 `install/` 和 `zh/install/` 下的页面。改完运行：

```
python3 .build/make_install.py            # 重新生成两个页面和 ios/latest.json
python3 .build/make_install.py --check    # 查有没有被手改、清单的规则、各处入口
python3 .build/make_install.py --online   # 发布前：取每条公开链接；扩展的下载必须是 install.json 里写的那个 ZIP；发布后：两份快捷指令从线上取回来必须是记下的那两份，按 `_headers` 写的类型应答；`ios/latest.json` 必须是这里的这一份，且应用的页面读得到
```

- 状态存「键」（`words.status`），句子由用词表生成，中英文就不会说得不一样。不写日期。
- 「已知限制」有两个键：有替代步骤的用 `limit`，没有的用 `limit_no_workaround`，后者必须带一段「已知情况」。
- 安卓「装成应用」那条只写手机上看到的：装好后系统分享菜单里会出现 KeepEssence。唯一试过的一次分享（Galaxy S23，从 Chrome 里的网页分享一张 PNG），重新打开的那一条只有链接，无法从这一条打开图片；图片有没有另外存成一条，还在核实。这些写在「已知情况」里。不写「选它就能存入」「每个应用」，`--check` 会拦。要放宽，先要有真机记录写明来源应用、分享的内容，以及重新打开后读回了什么。
- `public: false` 的条目留在清单里，不上页面（Apple Silicon 上的 iPhone 兼容测试构建就是这样）。要公开，把这个字段改成 `true` 再生成。
- 只放公开的链接：本站、应用、扩展仓库的 GitHub 发布页。不放内部单号和内部仓库的链接。
- 扩展的下载写死到 `releases/download/<版本>/…`，不指 `releases/latest`。发了新版以后先用 `--online` 核对，再改 `artifact` 和文字。
- 样式取自中文首页（连同 token 块）：首页样式变了，`--check` 会说安装页过期，重新生成即可。
- 英文页里品牌写「Keep Essence」；指应用里或系统分享菜单里看得到的名字时写「KeepEssence」。

## 内测报名

报名表单提交到本站的 `/api/v1/waitlist`，由 `worker.js` 校验后写入 D1 数据库 `keepessence-waitlist`。同一个邮箱只留第一次；机器人填的隐藏字段会被丢弃；同一地址一分钟最多 5 次。

部署（数据库已建好，id 在 `wrangler.toml` 里）：

```
wrangler d1 migrations apply keepessence-waitlist --remote   # 只在 migrations/ 有新文件时需要
wrangler secret put ENROLLED_PASSWORD                         # 只在第一次或换密码时需要
wrangler deploy
```

### 看名单

打开 `https://www.keepessence.app/enrolled`，浏览器会弹出登录框：用户名随便填，密码是上面设的那个。页面上可以按中英文页筛选、搜索，也可以下载表格（`/enrolled.csv`）。这个地址不在任何页面上挂链接，也不让搜索引擎收录。

密码只存在 Cloudflare 的密钥里，不写进代码（本仓库是公开的）。本地测试时放在 `.dev.vars`，该文件不进 git、不会被部署。

导出名单：

```
wrangler d1 execute keepessence-waitlist --remote --json --command "SELECT * FROM signups ORDER BY created_at"
```

本地测试：`wrangler d1 migrations apply keepessence-waitlist --local`，然后 `wrangler dev --local`。

临时关掉报名：把两个页面脚本里的 `WAITLIST_OPEN` 改成 `false`，按钮会变灰且不发送任何数据。页面上关于产品的说法以 [spec](https://github.com/KeepEssenceApp/spec) 为准。

## 参与

错字、失效的链接、翻译问题直接提 PR。见 [贡献指南](https://github.com/KeepEssenceApp/.github/blob/main/CONTRIBUTING.md)。

许可证：代码 [AGPL-3.0](LICENSE)。KeepEssence 的名称和标志不在许可范围内。
