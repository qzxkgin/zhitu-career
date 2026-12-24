# 职途智伴 · 就业能力提升智能体（骨架 v0.1）

## 一、三步跑通

### 方式 A：命令行（最快，10 秒）

```powershell
python run_cli.py --interview --forget-demo
```

会依次完成：读简历 → 脱敏 → 诊断打分 → 模拟面试三轮 → 角色隔离与按需遗忘演示 → 生成报告到 `out/`。

### 方式 B：网页界面

```powershell
python run_web.py
```

浏览器打开 <http://127.0.0.1:8765>。三个页签：简历诊断、模拟面试、数据看板。

### 方式 C：接真实大模型

```powershell
Copy-Item .env.example .env
notepad .env      # 填入 LLM_API_KEY
```

填好后**无需改代码**：评分仍由本地规则引擎给出（保证可复现），大模型负责生成点评与面试追问。没有 Key 时全部功能照常可用，只是建议来自本地规则模板。


### 方式 D：接入扣子 Coze（HTTP 传输）

**扣子不支持 stdio，只支持 Streamable HTTP 与 SSE**（官方文档明确写出），所以 stdio 版 `mcp_server.py` 接不了扣子，要用 HTTP 版 `mcp_http_server.py`：

```powershell
Copy-Item .env.example .env
notepad .env                     # 设置 MCP_HTTP_TOKEN（必须设，否则公网暴露后谁都能调）
python mcp_http_server.py        # 默认监听 127.0.0.1:8766
```

```powershell
python tests\test_http.py        # 自测，应显示"通过 23 项，失败 0 项"
```

扣子是云端平台，只能访问公网地址，所以还需要内网穿透或云服务器；参考 `mcp_http_server.py` 与 `mcp-config-http.json`。

两个传输层共用同一套工具与数据：同一份简历在 stdio 与 HTTP 两种接入下得到完全相同的分数。


### 知识库：`knowledge/` 目录

四篇 Markdown 构成作品的本地知识库：简历写作规范、量化表达词典、计算机岗位能力要求、面试常见问题与评分要点。检索由 `src/knowledge.py` 完成，采用中文二元切分加标题命中加权，**零依赖、可离线、可审计**——不引入向量库的取舍理由写在模块注释里，也是作品文档"技术规范性"的写作素材。

新增知识只需在 `knowledge/` 下放一个 `.md` 文件，用二级标题分节即可，无需改代码。

对应的两个 MCP 工具：`search_knowledge` 直接检索知识库；`full_workflow` 是自动化工作流，会一次完成"读简历、五维诊断、定位最弱维度、检索对应规范、保存报告"。

---

## 二、目录结构

```
zhitu-career/
├─ run_cli.py                命令行入口
├─ run_web.py                本地 Web 演示界面（标准库 http.server）
├─ 启动网页端.cmd            双击启动本地界面并自动打开浏览器
├─ mcp_server.py             MCP 服务器（stdio）：TeleAgent 用，9 个工具
├─ mcp_http_server.py        MCP 服务器（Streamable HTTP）：扣子用，同一套工具
├─ mcp-config.json           stdio 配置样例
├─ mcp-config-http.json      HTTP 配置样例（扣子用，需填公网地址与 token）
├─ tests/test_mcp.py         stdio 协议自测（40 项断言，零依赖）
├─ tests/test_http.py        HTTP 传输层自测（23 项断言）
├─ knowledge/                本地知识库（4 篇 Markdown，可自行增补）
├─ tools/trial_compare.py    试用数据采集与改写前后对比
├─ web/index.html            单页界面（原生 HTML/CSS/JS，无 CDN 依赖）
├─ src/
│  ├─ config.py              配置与 .env 加载
│  ├─ llm.py                 大模型适配器（标准库 urllib，失败自动回退）
│  ├─ resume_parser.py       简历解析（txt/md/pdf）与隐私脱敏
│  ├─ diagnose.py            诊断引擎：五维规则打分 + 逐条改写建议
│  ├─ interview.py           模拟面试：基于简历追问 + 结构化复盘
│  ├─ memory.py              角色隔离记忆 + 按需遗忘
│  ├─ usage_log.py           使用日志与统计（量化数据来源）
│  └─ report.py              Markdown 报告导出
├─ samples/sample_resume.md  虚构示例简历（刻意写得差，用于演示改进空间）
├─ data/memory/*.json        各角色记忆分片
├─ data/logs/usage.jsonl     逐条追加的运行日志
└─ out/report_*.md           生成的诊断报告
```
- 诊断基于规则与关键词，不理解语义，遇到非常规排版会低估分数。
- 模拟面试的追问质量在没有 API Key 时依赖模板，接入大模型后明显更好。
- 会话状态存在内存里，重启服务后面试上下文清空（记忆分片仍保留在磁盘）。
- 未做账号体系与并发压测，仅适合单机演示与小规模试用。
