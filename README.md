# BirdPrep · 羽习

把 eBird 柱状图变成一份出发前的观鸟预习清单。选好目的地和月份，排除已经见过的鸟，每关练习最多 5 种。出发前看照片、听鸣唱和叫声，到了野外也能离线复习。

*Turn eBird bar charts and optional life lists into a personal study plan. Learn by sight and sound, then take your quizzes offline. The app interface is in Simplified Chinese.*

**[下载桌面版](https://github.com/greenEggLy/BirdPrep/releases/latest)** · [准备数据](#准备数据) · [AI 辨识要点](#可选的-ai-辨识要点) · [从源码运行](#从源码运行)

![羽习准备数据页面，可上传 eBird 柱状图、选择月份并合并记录中心和 eBird 生涯列表](docs/prepare.png)

## 桌面版 1.1.1

| 系统 | 安装包 |
| --- | --- |
| macOS · Apple Silicon | [下载 DMG](https://github.com/greenEggLy/BirdPrep/releases/download/v1.1.1/YuXi-1.1.1-macOS-arm64.dmg) |
| Windows · x64 | [下载 EXE](https://github.com/greenEggLy/BirdPrep/releases/download/v1.1.1/YuXi-1.1.1-Windows-x64.exe) |

桌面版内置运行环境和鸟名索引，首次打开没有预置个人课程。安装包沿用中文名的拼音 YuXi。macOS 版已在 Apple 芯片 Mac 验证，Windows 版已检查包内文件，尚未在 Windows 真机测试。

- Apple 芯片 Mac 打开 DMG，将「羽习」拖进 Applications，然后打开应用。
- Windows x64 双击 EXE。首次启动会在本地应用数据目录展开运行环境，无需另装 Python。
- 应用会在默认浏览器打开本机地址 `http://127.0.0.1:8766/`。关闭所有页面且下载结束后，约 5 分钟自动退出。也可以在「数据与设置」里退出。
- macOS 包采用本地临时签名，未做 Developer ID 签名和公证。Windows 文件未签名。可对照同一版本的 [SHA256SUMS.txt](https://github.com/greenEggLy/BirdPrep/releases/download/v1.1.1/SHA256SUMS.txt) 核验文件。

## 准备数据

1. 登录 [eBird](https://ebird.org/GuideMe?cmd=changeLocation)，选好地区或热点。保留全年 1 至 12 月，选择简体中文名或学名，在柱状图底部点「下载直方图数据」。
2. 将原始 TXT 拖到「准备数据」。核对目的地，点选一个或多个出行月份。多热点文件名可能只显示其中一个地点。
3. 可分别上传记录中心和 eBird 生涯列表，也可以一次拖入两份。支持 XLSX、XLS、CSV 和制表符文本，单文件上限 8 MB。表格读取首个工作表，表头支持中文名、鸟名、学名、拉丁名、Common Name 和 Scientific Name 等。英文鸟名请保留学名列。按学名和中文名匹配并去重。
4. 不上传列表时保留全部当季鸟种。生成后会在本机记住所用列表。勾选「本次跳过」可临时停用过滤，保留原有列表。
5. 核对待预习种数和第一关鸟种，点「生成预习内容」。第一关有一张可用照片后即可进入预习，系统会先展示有照片的鸟种。图片和录音分别下载，进度显示已有图片、已有声音的鸟种数量。可以停止下载并保留已有素材，之后在「数据与设置」补充当前行程的素材。
6. 同一目的地按所选月份组合保存，月份顺序不影响匹配。生成相同组合会更新这一行程，不同组合可从右上角切换。各新行程保留生成时的筛选结果，已掌握、收藏及错题按学名共享。

### 下载方式

按预习顺序为每种鸟选好两张照片并同时下载，优先选取雌雄或不同观察记录。录音也会同时下载一段鸣唱（song）和一段叫声（call），两段使用不同的录音编号。缺少某一类素材时先保留能找到的部分。照片队列同时处理最多 3 种鸟，录音队列最多 2 种，互不等待。每份素材到达即保存，已缓存的只补缺项。可在「数据与设置」中选择「补充当前行程的素材」。

### 可选的 AI 辨识要点

1. 在「准备数据」底部点「本机 Codex」选择生成方式。仅保存设置不会调用模型。勾选「生成 AI 辨识要点」后，预览卡会显示最多需生成多少种。点击「生成预习内容」开始，下一次生成默认关闭。
2. 已有行程可在「数据与设置 → AI 辨识要点与设置」批量补充。预习页中没有笔记的鸟也可点「生成辨识要点」，单独生成这一种。
3. 羽习按 eBird 名录中的学名和物种代码读取该物种页的公开简介。每次只给模型提供一个鸟种的名称、学名和公开资料，按顺序逐种整理。两种方式均使用 [bird-id-notes 技能](skills/bird-id-notes/SKILL.md)。模型无需自带联网搜索。每个缺少笔记且有可用资料的鸟种最多发一次模型请求。点击「AI 整理 · 核对原文」可查看对应物种页。资料不足或结果格式不符时跳过，未提及的易混种和生境会留空。AI 整理可能有误。
4. 辨识任务和素材下载有各自的进度及停止按钮。停止不会撤销已发出的请求，已生成内容按学名保存在本机 `.local/id-notes.json`，跨行程复用，本机手写笔记优先。可再次补充未完成的鸟种。

**本机 Codex** 需要已用 ChatGPT 登录的新版 Codex CLI，可点「检查登录状态」。羽习通过临时目录中的只读 [Codex 非交互模式](https://developers.openai.com/codex/noninteractive) 联网生成，使用 [ChatGPT 订阅](https://developers.openai.com/codex/auth) 额度。未登录或调用失败会提示，不会自动切换到 API。

**OpenAI 兼容 API** 需要填写 Base URL、模型名称和 API Key。接口须支持非流式 [Chat Completions](https://developers.openai.com/api/reference/resources/chat/subresources/completions/methods/create)，例如填写 `https://api.openai.com/v1` 时会向其 `/chat/completions` 路径发起请求。仅本机地址可使用 HTTP。请使用可信服务，费用和数据处理方式由服务商决定。更换地址须重填密钥。

### 素材与隐私

- 图片通过 iNaturalist 获取。鸟鸣需在「设置鸟鸣下载」中填写个人 [Xeno-canto](https://xeno-canto.org/account) API 密钥。未配置时仍可学习照片、使用已有录音。设置后可补充已有课程。来源暂时不可用或没有许可素材时，部分鸟种可能没有照片或录音。
- 两份清单和柱状图原文件只在本机处理。下载会向对应服务发送鸟种名等查询参数。桌面版内置从 [eBird 简体中文名录](https://api.ebird.org/v2/ref/taxonomy/ebird?fmt=json&locale=zh_SIM) 整理的分类索引。分类依据见 [eBird/Clements Checklist](https://www.birds.cornell.edu/clementschecklist/download/)。应用中的「数据来源与开源许可」列出第三方组件。
- macOS 数据目录为 `~/Library/Application Support/YuXi`，Windows 为 `%LOCALAPPDATA%/YuXi/Data`。鸟鸣密钥和 AI 接口配置分别以明文保存到 `.local/xc-key` 和 `.local/id-provider.json`。切回 Codex 会保留 API 配置，可以点「移除本机 API 配置」删除。请勿公开数据目录、浏览器进度备份或自己的离线包。
- 桌面版与源码版数据目录及浏览器地址不同。桌面版不会自动迁移旧清单、密钥或学习进度。可在旧版导出进度，在新版生成行程后导入。

## 观鸟预习

- 首页点下方鸟种切换预习对象。点照片放大，照片右下角切换两个视角。点击播放键听鸣唱或叫声，点波形定位，点循环键重复播放。手机可通过鸟名旁的左右按钮切换鸟种。
- 顶部关卡菜单可以跳转。每关最多 5 种，按可用素材出题，做完后可进入下一关。答错的题会在本轮重出，也进入错题复习。到「错题复习」中答对相应题型后移出。
- 「鸟类图鉴」支持按中文名、学名和科名搜索。「辨识练习」可单练图片、声音或混合题型。收藏的鸟可在「错题复习」的收藏页集中练习。
- 点右上角「数据与设置」（离线包为「离线可用」）导出学习进度 JSON。换设备、移动离线包或清理浏览器数据前请先导出，在另一端打开同一菜单导入。导入会替换当前设备记录。没有云端同步。

## 手机离线包

在「数据与设置」点「导出手机离线包」，把下载的 ZIP 整包通过隔空投送、数据线等方式传入手机。只传 ZIP 即可。包内只有网页、课程、照片、录音和出处，不包含 API Key、个人生涯清单或学习进度。

使用支持 JavaScript、相对路径和本地 MP3 的离线网页阅读器导入网站 ZIP，入口是顶层的 index.html。若阅读器要求先解压，请完整解压到同一个目录并保留 media 子目录。手机系统自带的静态预览可能无法执行脚本。iPhone 可参考 [HTML Reader Offline 的 ZIP 导入说明](https://apps.apple.com/cn/app/html-reader-offline/id6778323048)。没有在你的手机实机上验证，出发前建议先开飞行模式测试第一关的两种声音及进度保存。

## 可选的旧版 Excel 工作流（源码版）

1. 登录 [eBird](https://ebird.org/GuideMe?cmd=changeLocation)，选地区或多个观鸟热点。保留全年 1 至 12 月，到柱状图底部点「下载直方图数据」。下载时选择简体中文鸟名或学名。多热点文件名可能只显示其中一个地点，记下自己勾选的范围。
2. 双击「生成预习清单.command」，把下载的 txt 文件拖进终端，回车。输入目的地名称，再输入月份，例如 `12,1` 或 `4,5,6`。同名时会参考已保存的课程，沿用匹配的鸟名和素材标识，生成文件不会改动现有课程。
3. Finder 会选中 outputs 下的新 Excel。第一张「地区清单」先列出按频率排列的待预习鸟种，后列已见种。右侧保留 eBird 原名、学名和代码。查看「未纳入」中的待核对条目。若有同名旧课，「旧课对照」列出按当前已见清单计算的增减。
4. 如要加入羽习，使用下方「导入旧版清单」中的导入入口，选择生成的 Excel。用不同的目的地名称（例如「海南冬季验证」）可保留旧课。已见清单有更新时，先在羽习更新，再生成 Excel。预习顺序和已见状态是生成时的结果，改月份时用原表重新生成。

**频率怎么算**　「分段频率」保留原表的 48 段数据。每月频率取 4 段的频率乘各段清单数后求和，再除以当月总清单数。所选月份等权平均。有清单、无报告按 0 计，整月没有清单则跳过该月。看小样本地点时先查「分段频率」第 9 行。频率反映清单报告比例，不能换算成旧表的独立记录次数。

**哪些鸟进入预习**　用 eBird 简体中文种级名录匹配原表，只保留所选月份至少一个月有正频率的种。用学名或中文名比对本机已见清单。黄苇鳽、白眉田鸡兼容旧学名。遇到旧清单的白额燕尾与新名录的白冠燕尾，暂列待核对。跨版本的分类变化可能需要人工复核。名称无法匹配的条目也会在「未纳入」中保留。

脚本使用本机 Codex 自带的 Python、Node 和电子表格库。首次运行需联网下载 [eBird 名录](https://api.ebird.org/v2/ref/taxonomy/ebird?fmt=json&locale=zh_SIM)，之后使用本机缓存。可用 `scripts/ebird.py` 的 `--refresh` 参数更新名录，或用 `--seen` 指定另一份已见清单。已见记录和原表不会上传，outputs 内含个人筛选结果，不进入手机离线包。

## 导入旧版清单

启动羽习后，点页面右上「数据与设置」，选择「导入旧版 Excel 清单」。导入的清单仅在本机处理。

1. 选择新的地区清单并填写目的地名称。同名替换、异名新增。可以同时上传已见清单，也可以单独更新已见清单，重新筛选旧版课程。
2. 使用 .xlsx 首张工作表。地区表有「中文名」和「学名」或「拉丁名」，已见表可只有「中文名」。学名或中文名一致就视为已见。旧版清单采用 12 月和 1 月 eBird 可用频率的均值，缺失两项时排在有频率的物种之后，再按同期记录次数降序排列。新表没有月度数据时可用「记录数量」。
3. 导入后点「补充当前行程的素材」。新增内容需要联网，查询时会向 iNaturalist 和 Xeno-canto 发送相应物种的学名。已下载内容依学名复用。有需要时可另行生成 AI 辨识要点。
4. 保持本机服务运行，完成后载入更新，再点「导出手机离线包」。设备间单独转移进度文件。下次换地区可从右上地点菜单切换。

## 资料说明

照片来自 iNaturalist，性别依据观察记录，未确认的保留未标注。录音来自 Xeno-canto，采用录音者给出的类型，部分录音含多种声音。每种鸟的素材来源含作者、授权和识别资料链接。部分作品限非商业用途，请留作个人学习。

## 从源码运行

使用 Python 3.12，安装 `requirements.txt` 后运行 `python3 scripts/manage.py`。在 Mac 上也可以双击「启动羽习.command」，会优先使用项目的 `.venv`。源码服务默认使用 8765 端口。首次生成需要联网获取 eBird 名录。下载使用系统 curl，额外的格式转换和波形提取会在系统有 FFmpeg 时启用。

运行 `python3 -m unittest discover -s scripts` 进行离线测试。使用 `python3 scripts/build.py --zip` 可重新生成本机课程的手机离线包。

项目根目录的 `data/` 仅供本机使用，Git 只保留 `.gitkeep`。请勿强制提交其中的文件。桌面版打包不会读取该目录，鸟名索引来自公开 eBird 名录，辨识技能来自 `skills/`。

## 桌面版构建

在 Apple 芯片 Mac 上使用 Python 3.12、Go 1.21 或更高版本和 macOS 命令行开发工具。在项目根目录执行以下命令。

```sh
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements-release.txt
GOBIN="$PWD/dist/build/bin" go install github.com/akavel/rsrc@v0.10.2
.venv/bin/python scripts/release.py
```

输出位于 `dist/release/`。构建会校验 [Windows 嵌入式 Python 3.13.12](https://www.python.org/downloads/release/python-31312/) 的 SHA-256。用 `--mac` 或 `--win` 可单独构建其中一种格式。打包脚本从允许的文件生成干净资源，忽略已生成课程、个人清单、密钥和已下载的图片录音。

如准备发布，区分 `dist/release/` 和包含个人课程的 `dist/羽习-离线版.zip`。公开分发前请检查第三方名录及素材的使用条件，并在目标系统上验证安装、启动和下载。

## 1.1.1 下载验证

运行 `.venv/bin/python -m unittest discover -s scripts` 验证同种两份素材同时传输、第一份先行保存、补缺和取消、辨识来源校验、兼容接口调用和离线包隐私。运行 `.venv/bin/python scripts/benchmark_download.py` 模拟 24 种鸟，检查共 48 张照片和 48 段录音。模拟耗时不能代表真实网络速度。

## 1.0.1 历史下载测试

在 Apple 芯片 Mac、Python 3.12.13 下，使用 24 种模拟鸟种，每种两张照片、两段录音。每次运行使用独立进程和空目录，无预热。仅模拟候选查询和传输耗时，实际执行任务调度、素材选择、缓存写入和课程构建。交替运行 1.0.0 和 1.0.1 各 5 次。运行命令为 `.venv/bin/python scripts/benchmark_download.py`，指定旧版代码目录时追加 `--scripts dist/perf/before`。

| 后台耗时，秒 | 1.0.0 中位数（范围） | 1.0.1 中位数（范围） |
| --- | --- | --- |
| 第一张可用 | 0.3153（0.3105–0.3225） | 0.0234（0.0223–0.0249） |
| 第一关 5 种均有图 | 0.3153（0.3105–0.3225） | 0.0260（0.0248–0.0275） |
| 全部 96 份素材 | 1.3248（1.2891–1.3333） | 1.0189（0.9858–1.0305） |

这组模拟数字用于比较调度性能。实际耗时还受素材大小、网络、来源服务和前端刷新间隔影响。
