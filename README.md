# MinerU PDF Agent — PDF 高精度解析一键部署

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)

基于[上海 AI 实验室 MinerU API v4](https://mineru.net)，将含数学公式的 PDF 课件/论文**批量转换**为结构化 Markdown，保留 LaTeX 公式、表格和图片，并自动生成浏览器阅读器。

<p align="center">
  <img src="https://img.shields.io/badge/公式识别-99%25-green" alt="公式识别">
  <img src="https://img.shields.io/badge/图片保留-✅-blue" alt="图片保留">
  <img src="https://img.shields.io/badge/表格提取-✅-orange" alt="表格提取">
  <img src="https://img.shields.io/badge/免费额度-2000页/天-brightgreen" alt="免费额度">
</p>

---

## 两种使用方式

### 方式一：Claude Code Skill（推荐）

在 Claude Code 对话中直接调用：

```
/mineru
```

Claude 会自动引导你提供 Token、选择 PDF 目录，然后完成全部 5 步流程。零配置、对话式操作。

**安装**：

```bash
# 克隆到 Claude Code skills 目录
git clone https://github.com/AmiyaVince/mineru-pdf-agent.git ~/.claude/skills/mineru
```

### 方式二：命令行独立运行

```bash
# 安装依赖
pip install requests

# 运行
python3 mineru_batch.py /path/to/pdf/folder -t YOUR_MINERU_TOKEN
```

未提供 Token 时会自动打印获取指引。脚本完全独立，不依赖 Claude Code。

---

## 快速开始（2 分钟）

```bash
# 1. 获取 Token（免费）
#    打开 https://mineru.net → 注册 → API管理 → Token → 创建 → 复制

# 2. 运行
git clone https://github.com/AmiyaVince/mineru-pdf-agent.git
cd mineru-pdf-agent
pip install requests
python3 mineru_batch.py ~/Downloads/课件 -t "你的Token"

# 3. 浏览结果
cd ~/Downloads/课件/解析结果
python3 -m http.server 8765
open http://localhost:8765/reader.html
```

---

## 工作流程

```
步骤 0          步骤 1        步骤 2-3          步骤 4           步骤 5
 获取Token  ──▶  扫描PDF  ──▶  上传+解析  ──▶  下载解压  ──▶  生成阅读器
 (1分钟)       (秒级)        (10-20分钟)       (分钟级)         (秒级)
```

| 步骤 | 说明 |
|------|------|
| **0. 获取 Token** | 在 mineru.net 免费注册，每天 2000 页高优先额度 |
| **1. 扫描 PDF** | 遍历目录，展示文件清单 |
| **2. 上传** | PUT 到阿里云 OSS（两步：获取签名链接 → 上传二进制） |
| **3. 轮询** | 每 10 秒查询解析进度，全部完成后进入下一步 |
| **4. 下载** | 下载 zip → 解压，保留 `images/` 文件夹 |
| **5. 阅读器** | 生成带侧边栏导航的浏览器阅读器，支持 LaTeX 实时渲染 |

---

## 输出效果

```
解析结果/
├── reader.html              ← 🌐 浏览器阅读器（左侧导航 + 右侧渲染）
├── 固体物理名词解释/
│   ├── 固体物理名词解释.md   ← 📝 Markdown（文本 + LaTeX 公式）
│   └── images/              ← 🖼️ 13 张提取的图片
├── 第三章第五讲-声子/
│   ├── 第三章第五讲-声子.md
│   └── images/              ← 🖼️ 96 张图片
└── ...
```

**阅读器预览**：

```
┌──────────────────┬──────────────────────────────────────┐
│ 📚 文件列表       │                                      │
│                  │   $$ 2d\sin\theta = n\lambda $$      │
│ ▪ 名词解释        │                                      │
│ ▪ 总复习          │   ⬆️ LaTeX 公式实时渲染              │
│ ▪ 习题选讲        │   🖼️ 图片正常显示                   │
│ ▪ 第一章第一讲     │                                      │
│ ▪ ... (21 个)    │                                      │
└──────────────────┴──────────────────────────────────────┘
```

---

## 功能特性

- ✅ **数学公式精准识别** — 行间公式转 LaTeX 准确率 99%+，行列式、矩阵、微积分完全支持
- ✅ **图片完整保留** — 自动提取 PDF 中所有图片，Markdown 中相对路径引用
- ✅ **表格结构化提取** — 自动识别并转为 Markdown 表格
- ✅ **浏览器阅读器** — 一键生成，左侧导航 + 右侧渲染，marked.js + MathJax 3
- ✅ **批量处理** — 一次处理最多 200 个 PDF
- ✅ **中英文支持** — 84 种语言 OCR
- ✅ **免费额度** — 每天 2000 页高优先级解析

---

## API 参数说明

| 参数 | 推荐值 | 说明 |
|------|--------|------|
| `model_version` | `vlm` | 公式识别精度最高 |
| `enable_formula` | `true` | 开启公式识别 |
| `enable_table` | `true` | 开启表格识别 |
| `language` | `ch` | 中文；英文用 `en` |
| `is_ocr` | `false` | 仅扫描版 PDF 需开启 |

---

## API 限额

| 限制项 | 限额 |
|--------|------|
| 单文件 | ≤ 200MB / ≤ 600 页 |
| 单批次 | ≤ 200 个文件 |
| 每日高优先 | 2000 页 |
| 每日文件数 | 10000 个 |

---

## 文件说明

| 文件 | 说明 |
|------|------|
| `SKILL.md` | Claude Code Skill 定义与完整流程文档 |
| `mineru_batch.py` | 批量解析主脚本（可独立运行） |
| `reader_template.html` | 浏览器阅读器模板（含 marked.js + MathJax） |

---

## 质量参考

基于 22 个固体物理课件（共 ~1500 页）的实测结果：

| 维度 | 评级 | 说明 |
|------|------|------|
| 中文文本提取 | ⭐⭐⭐⭐⭐ | 零乱码 |
| 行间公式 LaTeX | ⭐⭐⭐⭐⭐ | 1790 个公式几乎全部正确 |
| 行内公式 | ⭐⭐⭐⭐ | 90%+ 正确，部分特殊 Unicode 符号偶有缺失 |
| 图片保留 | ⭐⭐⭐⭐⭐ | 2506 张全部保留 |
| 表格提取 | ⭐⭐⭐⭐ | 结构完整 |

---

## FAQ

**Q: Token 在哪里获取？**  
A: 访问 https://mineru.net → 注册 → API管理 → Token → 创建。完全免费。

**Q: 每天能用多少？**  
A: 每天 2000 页高优先级，超出后优先级降低但不拒绝。对个人使用完全够用。

**Q: 支持扫描版 PDF 吗？**  
A: 支持，将 `is_ocr` 设为 `true` 即可。但扫描版公式识别率会低于数字版。

**Q: 有文件大小/页数限制吗？**  
A: 单文件 ≤200MB 且 ≤600 页。超出需要先用工具拆分。

**Q: 数据安全吗？**  
A: 文件上传到阿里云 OSS（国内），解析完成后 30 天自动过期删除。也可用 MinerU 本地版完全离线处理。

---

## License

MIT © [AmiyaVince](https://github.com/AmiyaVince)
