---
name: mineru
description: 使用 MinerU API 将 PDF 课件/论文批量转换为 Markdown，保留 LaTeX 数学公式和图片。当用户需要：批量处理含数学公式的 PDF、将 PDF 课件转为 Markdown、提取 PDF 中的公式和图片时应使用此 skill。
---

# MinerU PDF 批量解析 Skill

## 概述

使用上海 AI 实验室 OpenDataLab 的 MinerU API v4，将含数学公式的 PDF 课件/论文批量转换为结构化 Markdown，保留 LaTeX 公式、表格和图片，并自动生成浏览器可预览的阅读器。

**核心能力**：公式识别（UniMERNet 模型）、表格提取、图片保留、中英文支持。

---

## 资源文件

此 Skill 目录包含以下辅助文件：

| 文件 | 说明 |
|------|------|
| `mineru_batch.py` | 批量解析主脚本，封装完整 5 步流程 |
| `reader_template.html` | 浏览器阅读器模板 |

Skill 目录路径：`~/.claude/skills/mineru/`

---

## 完整工作流程

### 步骤 0：获取 Token（首次必须）

如果用户尚未提供 MinerU API Token，必须引导用户完成：

向用户展示以下指引：

```
🔑 获取 MinerU API Token（只需 1 分钟）：

1. 打开浏览器访问 https://mineru.net
2. 注册/登录账号（支持手机号或邮箱）
3. 进入「API 管理」→「Token」页面
4. 点击「创建 Token」
5. 复制生成的 JWT Token，粘贴给我

详细文档：https://mineru.net/apiManage/docs

免费额度：每天 2000 页高优先级解析。
```

用户提供 Token 后，将其作为 Bearer token 用于后续所有 API 调用。

---

### 步骤 1：扫描 PDF 文件

- 遍历用户指定的目录，列出所有 `.pdf` 文件
- 展示文件清单（序号、文件名、大小）
- 统计总大小和总数量
- 若有文件 >200MB，提前告知用户需要拆分（API 限制）

---

### 步骤 2：批量上传到 MinerU API

#### 2.1 获取 OSS 上传链接

```
POST https://mineru.net/api/v4/file-urls/batch
Authorization: Bearer {TOKEN}
Content-Type: application/json

{
    "files": [
        {"name": "文件名.pdf", "is_ocr": false},
        ...
    ],
    "model_version": "vlm",
    "enable_formula": true,
    "enable_table": true,
    "language": "ch"
}
```

返回 `{batch_id, file_urls: [...]}`

#### 2.2 PUT 上传 PDF 二进制

⚠️ **关键**：向 OSS 签名 URL 上传文件时，**绝对不要设置 Content-Type header**，否则签名校验失败返回 403。

```python
# ✅ 正确
requests.put(signed_url, data=file_bytes)

# ❌ 错误
requests.put(signed_url, data=file_bytes, headers={"Content-Type": "application/pdf"})
```

逐个上传，每个确认 HTTP 200。

#### 参数速查

| 参数 | 推荐值 | 说明 |
|------|--------|------|
| `model_version` | `vlm` | 公式精度最高 |
| `enable_formula` | `true` | 开启公式识别 |
| `enable_table` | `true` | 开启表格识别 |
| `language` | `ch` | 中文；英文用 `en` |
| `is_ocr` | `false` | 扫描版才开 |

#### API 限额（注意不要超出）

| 限制 | 值 |
|------|-----|
| 单文件 | ≤200MB / ≤600页 |
| 单批次 | ≤200 个文件 |
| 每日 | ≤2000页(高优先) / ≤10000个文件 |

---

### 步骤 3：轮询解析结果

```
GET https://mineru.net/api/v4/extract-results/batch/{batch_id}
Authorization: Bearer {TOKEN}
```

- 每 10 秒轮询一次
- 跟踪每个文件状态变化：`waiting-file → running → done/failed`
- 当所有文件 state ∈ {done, failed} 时停止
- 最大等待 30 分钟
- ⚠️ 即使部分失败，已完成文件的结果仍可下载

---

### 步骤 4：下载并解压

对每个 `state=done` 的文件：
1. GET `full_zip_url` 下载 zip
2. 解压到 `{输出目录}/{文件名}/`
3. 重命名 `full.md` → `{文件名}.md`
4. **保留 `images/` 文件夹**（Markdown 中通过相对路径 `images/xxx.jpg` 引用）
5. 跳过 `state=failed` 的文件，汇总失败原因给用户

---

### 步骤 5：生成浏览器阅读器

将 `reader_template.html` 复制到输出目录，替换 `__FILES_PLACEHOLDER__` 为实际文件列表的 JSON 数组，保存为 `reader.html`。

然后启动本地 HTTP 服务器：
```bash
cd {输出目录}
python3 -m http.server 8765 &
open http://localhost:8765/reader.html
```

阅读器特性：
- 左侧导航树（所有解析完成的文件）
- 右侧 marked.js + MathJax 3 实时渲染
- 图片路径自动修正
- 完全离线可用（首次加载 CDN 后会缓存）

---

## 输出格式

每个 PDF 解析为一个子文件夹：

```
{输出目录}/
├── reader.html          ← 浏览器阅读器
├── 文件名1/
│   ├── 文件名1.md        ← 主 Markdown（文本 + LaTeX 公式）
│   ├── images/           ← 提取的图片
│   ├── *_content_list.json
│   ├── *_model.json
│   ├── layout.json
│   └── *_origin.pdf
├── 文件名2/
│   └── ...
```

---

## 可复用的 Python 脚本

直接使用本目录下的 `mineru_batch.py`：

```bash
python3 ~/.claude/skills/mineru/mineru_batch.py /path/to/pdf/dir -t TOKEN
python3 ~/.claude/skills/mineru/mineru_batch.py /path/to/pdf/dir -t TOKEN -o ./output
```

脚本内置 Token 引导：未提供 Token 时会打印获取指引。
`reader_template.html` 与脚本同目录，脚本会自动找到它。

---

## 已知局限

| 问题 | 说明 |
|------|------|
| 行内特殊符号 | VLM 对行间公式（`$$...$$`）识别 99%+；行内公式中嵌入中文的 Unicode 数学符号偶有 `<sup>??</sup>` 丢失，可手动校对 |
| 页数超限 | >600 页的 PDF 需用工具先拆分 |
| 网络超时 | GitHub/AWS 等海外 URL 会超时；上传时用 PUT 到国内 OSS 不受影响 |
| 文件超限 | >200MB 的单文件会被拒绝 |

---

## 质量预期（用于向用户设定合理期望）

| 维度 | 评级 |
|------|------|
| 中文文本 | ⭐⭐⭐⭐⭐ |
| 行间公式 LaTeX | ⭐⭐⭐⭐⭐ |
| 行内公式 LaTeX | ⭐⭐⭐⭐ |
| 图片保留 | ⭐⭐⭐⭐⭐ |
| 表格 | ⭐⭐⭐⭐ |
| 版面结构 | ⭐⭐⭐⭐ |
