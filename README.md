# 拼个实习

拼个实习帮助想换方向或了解实习日常的人，用技能、做过的项目和想请教的问题匹配搭子，开展一对一经验交流。

## 产品设计原则

**匹配是产品的核心。** 新用户在首页第一屏就能开始匹配。推荐要能说明谁做过什么、谁想了解什么，以及两个人为什么值得聊。只有单向经验也能成立，双方不必有相同岗位或互换等价经历。

- **找搭子** 支持按经历匹配和按话题找人。写一句经历或一个问题即可开始。推荐卡区分可以请教、可以分享、可以互相交流。没有真实候选时如实展示。
- **发现实习** 给匹配提供具体场景。岗位详情可以找有相关项目经验的人，也可以找主动报名一起准备这个岗位的人。匿名岗位自述和私人收藏都不会把作者或收藏者列为候选人。收藏与投递进展留在发现页。
- **我的搭子** 接住匹配后的关系。未联系的推荐、收到的邀请和私聊在同一个入口。接收者可以同意站内聊天、仅回复一次或婉拒。新邀请不公开邮箱。任何一方都能结束聊天。

新功能先回答三个问题。它是否能让用户找到更合适的人？能否让第一句话更具体？能否帮助双方继续有效交流？产品验证优先记录收到有用回复的匹配数，并询问交流有没有改变用户的准备或职业决定。岗位浏览量不能衡量匹配质量。

现阶段全部免费。冷启动应邀请愿意复盘实习的人分享本人项目，避免虚构成员、推断收藏者的求职意向，或承诺已经核验任职经历。

## 已完成的上线闭环

- 邮箱验证码注册与 HttpOnly Cookie 会话
- 首次两栏建档、自我介绍解析和后续档案编辑
- 基于经历、需求、标签、城市与偏好的解释型匹配
- 真人匹配池：周一、周三 21:00 匹配，也可主动提前匹配
- 自由探索、资料详情、搜索与组合筛选，无付费额度
- 站内邀请、双向聊天、未读提醒、私人交流记录、可分享的问题链接、举报与账户删除
- 生产安全响应头、验证码限流和数据库部署前备份

## 本地运行

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
cp .env.example .env
./start.sh
```

打开 `http://127.0.0.1:8000/`，默认进入“找搭子”，可直接浏览开放话题、匿名岗位自述、提问指南和公开岗位。品牌介绍可从页头打开。点“匹配搭子”进入个人匹配。邀请、回应和私聊在“我的搭子”。登录使用可关闭的邮箱验证码弹窗，浏览公开内容可跳过登录。发送邀请、公开话题、保存问题或岗位、投稿及参加推荐时按需验证。

本地与生产均必须验证邮箱，不再因 SMTP 未配置而直接登录。缺配置或发送失败返回明确错误，仍可继续浏览。新账号只在验证通过后创建，验证码 10 分钟有效、60 秒后可重发、最多试错 6 次且仅可使用一次；数据库保存验证码摘要，不存明文。已有有效登录会话仍可免登录。

真实收信需配置 `SMTP_HOST`、`SMTP_USER`、`SMTP_PASSWORD`，以及正确的端口、SSL 与发件人。生产使用阿里云邮件推送；不要提交密码。健康检查的 `email_configured=true` 仅表示字段齐全，不代表已投递到收件箱。自动化测试在临时数据库内模拟邮件服务，不会发送真实邮件。

## 测试

```bash
.venv/bin/python -m pip install -r requirements-dev.txt
PYTHONPYCACHEPREFIX=/tmp/pinge-pycache .venv/bin/python -m pytest -q
node --check app.js
node --check jobs.js
node --check assets/exchange.js
node --check assets/partners.js
```

浏览器回归可单独运行（使用临时数据库和模拟邮件，不向真实邮箱发送）：

```bash
.venv/bin/python -m pip install playwright
.venv/bin/python -m playwright install chromium
RUN_BROWSER_TESTS=1 .venv/bin/python -m pytest tests/test_auth_browser.py -q
```

## 生产部署

生产域名为 `https://shixi.seu-link.fit`。请用 `deploy/update.py` 上传文件、备份数据库并重启服务；不要用 `deploy/push.py` 覆盖 nginx。

生产环境必须保持：

```dotenv
DISABLE_DOCS=true
ALLOW_SIMULATED_PAYMENT=false
```

## 付费功能已下线

站内已移除拼拼卡、收款码、购买弹窗、额度提示与付费筛选。资料详情不再有每日 20/100 人上限，匹配统一最多 5 位且全部可查看、联系，提前匹配向所有已完善资料的用户开放。保留登录、隐私边界、内容审核与防滥用限流；匹配周期与人数不足时的提示不变。

旧的模拟开通、付款提交、加急曝光及管理员权益开通接口统一返回 `410 Gone`；即使旧环境变量设为 true 也不会启用。部署脚本不再要求支付配置，并关闭遗留支付开关。前后端需一起更新，刷新页面加载新版脚本。

历史订单及原始购买标记不删除、不自动退款或改状态。`/review` 为只读存档，只有 `PAYMENT_ADMIN_EMAILS` 配置的登录账号能读取订单。普通用户没有购买或订单入口；原有本人订单读取 API 仅保留查询兼容，不返回收款码。待处理款项由运营联系用户另行处理，不再发送“开通权益”邮件。

## 资料同步后台

`/imports` 是资料管理员后台。登录 `DATA_ADMIN_EMAILS`（留空时沿用 `PAYMENT_ADMIN_EMAILS`）中的邮箱后，可粘贴已获授权的 CSV、JSON 或 OCR 文本，先预览再写入。前台按北京时间每周一、周三 21:00 定期匹配，只使用真人注册用户；导入资料不会进入公开匹配，也不会对外展示第三方邮箱。

图片 OCR 需要在服务器另配中文 OCR 服务或本机 OCR 引擎；当前入口可直接接收 OCR 后的文本。不要从未授权的猎头平台、社交平台或私人渠道抓取、导入个人信息。

## 岗位发现工作台（本地版本）

首页优先匹配。三个主入口是“找搭子”“发现实习”和“我的搭子”。岗位详情的两个意向分别查找愿意请教交流的分享者、主动报名一起准备的同伴。收藏与进展留在发现页，旧的 `?view=saved` 链接仍可用。发现页沿用双列岗位卡片，关闭详情后恢复浏览位置与键盘焦点。

- 无需登录即可搜索字节岗位、业务和城市，按招聘类型、方向、地区及远程筛选。历史收藏和投递记录仍保留。
- 收藏时按需登录，成功后恢复收藏动作；不强制填写搭子档案。收藏和投递阶段写入 SQLite，账号之间隔离。
- 点击原站链接只打开招聘页；“已投递 / 面试中 / 已获 Offer / 已结束”由用户手动更新。
- 岗位详情展示同公司、同方向的实际工作经历，与企业 JD 分开。没有内容时明确显示缺失，不按标签匹配陌生人来冒充过来人。
- 默认国内优先，并优先 AI、产品、开发方向；分享链接 `/?job=来源:ID` 回到站内对应岗位。没有虚构参与人数，也不要求凑人才能申请。
- 浏览岗位、工作经历、收藏、匹配、联系与筛选均可直接使用，不设购买门槛。

工作经历投稿只需登录，不强制填写搭子档案。岗位名称预填可改，填写经历年份、一段文字并确认本人经历与隐私边界。内容进入待审队列；`/imports` 的“工作经历审核”由 `DATA_ADMIN_EMAILS`（未配置时沿用 `PAYMENT_ADMIN_EMAILS`）管理，可公开、下架、处理举报。审核只判断内容是否适合公开，不代表任职核验；公开记录不返回姓名、邮箱或用户 ID。作者可撤回，删除账户会级联删除投稿。默认每人每天最多提交 5 条，每小时最多举报 10 次。经历按公司与方向聚合，以免旧 JD 下架后内容丢失；不声称同一团队或当前岗位得到验证。

### 字节跳动公开岗位同步

“从字节公开岗位聊起”和“发现实习”只展示字节跳动招聘官网公开的岗位。覆盖[校园招聘](https://jobs.bytedance.com/campus/position)、[社会招聘](https://jobs.bytedance.com/experienced/position)和[全球招聘](https://joinbytedance.com/search)。包括官网明确标为自招的实习、应届校招和社招。第三方派遣、劳务顾问以及未明确用工类型的职位不会列为字节自招。员工内部流动、内推专属链接和各子品牌的独立招聘站不在范围内。

在项目目录安装独立采集进程的依赖，然后首次同步。Web 进程本身无需浏览器。Linux 首次安装 Chromium 系统库可能需要管理员协助。

```bash
.venv/bin/pip install -r requirements-jobs.txt
.venv/bin/python -m playwright install --with-deps chromium
.venv/bin/python -m server.sync_jobs
```

macOS 可改用 `playwright install chromium`，或通过 `JOB_BROWSER_EXECUTABLE` 指定已安装的 Chrome。默认依次读到三个入口的最后一页，也可以用 `--source campus`、`--source experienced` 或 `--source global` 单独更新。使用 `--max-pages 1` 可做冒烟测试。另起一个进程执行 `.venv/bin/python -m server.sync_jobs --interval 21600` 即可每六小时刷新。无需给它提供账号、员工 Cookie 或业务 API 密钥。

采集仅打开公开招聘页、遵守 robots 规则并使用原站分页。按官方职位 ID 跨入口去重，保留各入口的独立成员关系。仅在读完末页、数量稳定且唯一 ID 数与原站一致时，才撤下该入口消失的岗位。限页、数量变化或网络失败只补入本次确认的记录。遇到拒绝访问或人工验证时停止，保留已有数据。长期未核对的记录从公开列表暂隐，个人收藏与投递记录不删除。

发现页由服务端搜索、筛选及分页，每页 24 条。来源面板给出各入口的读取时间、实际读取数和官网当时报告的总数。岗位随时变化，最终状态和申请要求以官网为准。新部署可直接载入随版本提供的公开岗位索引，包含标题、城市、招聘类型和官网 ID。索引不含职位正文或用户数据，距核对超过七天会自动跳过。七天内有有效同步的环境会继续使用本机记录。运行一次官网同步即可补齐 JD 并更新在招状态。设置 `BUNDLED_JOBS=false` 可以关闭首次导入。可用 `--write-index server/bytedance-index.json.gz` 在完成三个入口的同步后生成下一版索引。

图标使用本地固定版本 Lucide 0.468.0，许可位于 `assets/lucide-LICENSE.txt`。测试：`.venv/bin/python -m pytest -q`。

## SEO / GEO 基础与上线验收

首页配置了标题、描述、canonical 和 Open Graph / Twitter 分享信息。无需登录的 `/about` 提供产品定位、参与流程、常见问题和 WebApplication 微数据；不把用户档案当作搜索内容。公开时间说明为北京时间每周一、周三 21:00，排期调整时同步更新 `index.html`、`about.html` 和 `llms.txt`。

`/robots.txt` 允许公共页面被搜索爬虫读取，排除 API、管理页和文档；`/sitemap.xml` 只列首页和产品说明页。敏感路由同时返回 `X-Robots-Tag: noindex, nofollow, noarchive`。robots 和 noindex 不是安全访问控制，API 的登录与权限校验仍必须保留。

`/llms.txt` 是可选公开摘要，不是 AI 搜索收录标准，也不能保证排名或被引用。当前采用普通公开搜索策略，不额外改变训练爬虫政策。Google 明确说明 AI 搜索沿用基础 SEO，无需特殊 AI 文件：<https://developers.google.com/search/docs/appearance/ai-features>。

部署仍由负责服务器的同学执行 `deploy/update.py`；脚本已包含上述新增文件。部署后验证：

```bash
curl -I https://shixi.seu-link.fit/about
curl https://shixi.seu-link.fit/robots.txt
curl https://shixi.seu-link.fit/sitemap.xml
curl https://shixi.seu-link.fit/llms.txt
curl -I https://shixi.seu-link.fit/api/me
```

前四个公开资源应返回 200，API 应保持鉴权并带 noindex。然后由域名管理员完成 Google Search Console、Bing Webmaster Tools 和百度搜索资源平台的站点验证，提交 sitemap，检查抓取报告。不要提交用户档案、后台或付款页面。CDN / WAF 如阻止搜索爬虫，需要单独核查，不能只根据 User-Agent 给私有接口放行。

### 内测营销实验

- 首批招募目标为 20–30 人（实验目标，不是当前人数），先聚焦一个可触达的实习交流圈子，避免小池子里方向过度分散。
- 小红书内容围绕“具体项目问题”“实习群很多却找不到交流对象”“开发者内测记录”，不虚构成功案例。带外链素材需先确认账号和平台规则。
- 经群主同意，在实习群与校园社群围绕下一轮匹配集中招募；合作对象优先实习社群组织者，不先投入广告预算。
- 获得用户授权后才公开脱敏案例。邀请码用于用户主动邀请，不批量私信、不采集第三方联系方式用于营销。
- 内容选题候选：如何找实习搭子、产品实习项目复盘、第一次做用户访谈该问什么、实习经历交流与内推有什么区别。选题尚未验证搜索量，不承诺流量。
- 每周记录访问、查看岗位、阅读经历、收藏和有效交流五个环节，区分自然搜索、社群和内容来源。当前没有新增第三方追踪脚本；需要埋点时先确定隐私与数据保留范围。

### 可参考的开源营销 Skills

- <https://github.com/coreyhaines31/marketingskills>：SEO 审计、AI SEO、转化优化、文案、社区与发布策略。当前最适合参考其中的 `seo-audit` 和 `ai-seo`。
- <https://github.com/kostja94/marketing-skills>：技术 SEO、关键词研究、内容策略、冷启动和上市策略。
- <https://github.com/aaron-he-zhu/aaron-marketing-skills>：SEO / GEO 研究、内容与监测；旧 `seo-geo-claude-skills` 仓库已指向此合集。

本次仅检索与参考，没有安装或执行第三方 Skills、CLI 或营销自动化。后续按需求挑选少量技能，审查内容与依赖后再安装。
