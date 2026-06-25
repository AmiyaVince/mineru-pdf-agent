#!/usr/bin/env python3
"""
MinerU API v4 批量 PDF 解析工具
=================================
使用上海 AI 实验室 MinerU API 将 PDF 批量转为 Markdown（含 LaTeX 公式 + 图片）。

用法：
    python3 mineru_batch.py /path/to/pdf/dir --token YOUR_TOKEN
    python3 mineru_batch.py /path/to/pdf/dir -t YOUR_TOKEN -o ./output

环境变量方式：
    export MINERU_TOKEN=YOUR_TOKEN
    python3 mineru_batch.py /path/to/pdf/dir

依赖：pip install requests
"""

import argparse
import json
import os
import shutil
import sys
import time
import zipfile
from pathlib import Path

import requests

# ============================================================
# 配置常量
# ============================================================
API_HOST = "https://mineru.net"
BATCH_URL = f"{API_HOST}/api/v4/file-urls/batch"
RESULT_URL_TEMPLATE = f"{API_HOST}/api/v4/extract-results/batch/{{batch_id}}"

# API 限额
MAX_FILE_SIZE_MB = 200
MAX_FILE_PAGES = 600
MAX_BATCH_FILES = 200
MAX_WAIT_SECONDS = 1800  # 30 分钟
POLL_INTERVAL = 10  # 秒

# 读者模板路径（与此脚本同目录）
SCRIPT_DIR = Path(__file__).resolve().parent
READER_TEMPLATE = SCRIPT_DIR / "reader_template.html"


# ============================================================
# 工具函数
# ============================================================
def log(msg: str):
    print(f"[{time.strftime('%H:%M:%S')}] {msg}")


def scan_pdfs(directory: Path) -> list[Path]:
    """扫描目录下所有 PDF 文件，返回排序列表"""
    pdfs = sorted([f for f in directory.iterdir() if f.suffix.lower() == ".pdf"])
    log(f"扫描到 {len(pdfs)} 个 PDF 文件")
    total_size = 0
    for i, p in enumerate(pdfs):
        size_mb = p.stat().st_size / (1024 * 1024)
        total_size += size_mb
        print(f"  [{i+1:02d}] {p.name} ({size_mb:.1f} MB)")
    print(f"  总计: {total_size:.1f} MB")
    return pdfs


def request_upload_urls(pdf_files: list[Path], token: str) -> tuple[str, list[str]]:
    """步骤 1: POST /api/v4/file-urls/batch 获取 OSS 上传链接"""
    files_payload = [{"name": pdf.name, "is_ocr": False} for pdf in pdf_files]

    payload = {
        "files": files_payload,
        "model_version": "vlm",
        "enable_formula": True,
        "enable_table": True,
        "language": "ch",
    }

    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {token}",
    }

    log(f"请求 {len(pdf_files)} 个文件的上传链接...")
    resp = requests.post(BATCH_URL, headers=headers, json=payload, timeout=60)
    resp.raise_for_status()
    result = resp.json()

    if result.get("code") != 0:
        raise RuntimeError(f"API 返回错误: {json.dumps(result, ensure_ascii=False, indent=2)}")

    batch_id = result["data"]["batch_id"]
    file_urls = result["data"]["file_urls"]

    log(f"获取成功: batch_id={batch_id}, {len(file_urls)} 个上传链接")
    return batch_id, file_urls


def upload_files(pdf_files: list[Path], file_urls: list[str]) -> None:
    """步骤 2: PUT 上传 PDF 到 OSS（不设置 Content-Type）"""
    if len(pdf_files) != len(file_urls):
        raise RuntimeError(f"文件数({len(pdf_files)})与上传链接数({len(file_urls)})不匹配")

    for i, (pdf, url) in enumerate(zip(pdf_files, file_urls)):
        fname = pdf.name
        fsize_mb = pdf.stat().st_size / (1024 * 1024)
        log(f"上传 [{i+1}/{len(pdf_files)}] {fname} ({fsize_mb:.1f} MB)...")

        with open(pdf, "rb") as f:
            # 关键：不设置 Content-Type header
            resp = requests.put(url, data=f, timeout=300)

        if resp.status_code == 200:
            log(f"  ✅ 上传成功")
        else:
            log(f"  ❌ 上传失败: HTTP {resp.status_code}")
            raise RuntimeError(f"上传 {fname} 失败: {resp.text[:300]}")

    log("全部文件上传完成")


def poll_results(batch_id: str, token: str) -> list[dict]:
    """步骤 3: 轮询解析结果直到全部完成"""
    url = RESULT_URL_TEMPLATE.format(batch_id=batch_id)
    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {token}",
    }
    start_time = time.time()
    last_status_str = ""

    log(f"开始轮询解析结果 (batch_id={batch_id})...")

    while True:
        elapsed = time.time() - start_time
        if elapsed > MAX_WAIT_SECONDS:
            raise TimeoutError(f"等待超时 ({MAX_WAIT_SECONDS}s)")

        resp = requests.get(url, headers=headers, timeout=30)
        resp.raise_for_status()
        result = resp.json()

        if result.get("code") != 0:
            log(f"  ⚠️ API 返回异常: {result.get('msg', '')}")
            time.sleep(POLL_INTERVAL)
            continue

        data = result["data"]
        extract_results = data.get("extract_result", [])

        # 统计各状态
        status_counts = {}
        for r in extract_results:
            s = r.get("state", "unknown")
            status_counts[s] = status_counts.get(s, 0) + 1

        status_str = ", ".join(f"{k}:{v}" for k, v in sorted(status_counts.items()))

        # 只在状态变化时打印
        if status_str != last_status_str:
            log(f"  状态: [{status_str}] (已等待 {int(elapsed)}s)")
            last_status_str = status_str

        # 打印失败的文件
        for r in extract_results:
            if r.get("state") == "failed" and not hasattr(r, "_reported"):
                log(f"  ❌ {r.get('file_name', '?')}: {r.get('err_msg', '未知错误')}")
                setattr(r, "_reported", True)

        # 检查是否全部终止
        terminal_states = {"done", "failed"}
        all_terminal = all(r.get("state") in terminal_states for r in extract_results)
        if all_terminal:
            log("✅ 全部解析完成!")
            return extract_results

        time.sleep(POLL_INTERVAL)


def download_results(extract_results: list[dict], output_dir: Path) -> tuple[int, list[tuple[str, str]]]:
    """步骤 4: 下载并解压结果"""
    output_dir.mkdir(parents=True, exist_ok=True)
    done_count = 0
    failed_list = []

    for i, r in enumerate(extract_results):
        fname = r["file_name"]
        state = r["state"]
        zip_url = r.get("full_zip_url", "")

        if state != "done" or not zip_url:
            failed_list.append((fname, r.get("err_msg", "无下载链接")))
            log(f"⏭️ 跳过 [{i+1:02d}] {fname} (state={state})")
            continue

        stem = Path(fname).stem
        doc_dir = output_dir / stem
        doc_dir.mkdir(exist_ok=True)

        log(f"下载 [{i+1:02d}/{len(extract_results)}] {fname}...")
        resp = requests.get(zip_url, timeout=180)
        resp.raise_for_status()

        zip_path = doc_dir / "_temp.zip"
        with open(zip_path, "wb") as f:
            f.write(resp.content)

        with zipfile.ZipFile(zip_path) as zf:
            zf.extractall(doc_dir)
        zip_path.unlink()

        # 重命名 full.md
        full_md = doc_dir / "full.md"
        if full_md.exists():
            target = doc_dir / f"{stem}.md"
            full_md.rename(target)

        img_dir = doc_dir / "images"
        img_count = len(list(img_dir.rglob("*"))) if img_dir.exists() else 0
        log(f"  ✅ {stem}/ ({img_count} 张图片)")
        done_count += 1

    return done_count, failed_list


def generate_reader(output_dir: Path, extract_results: list[dict]) -> None:
    """步骤 5: 生成 reader.html 浏览器阅读器"""
    if not READER_TEMPLATE.exists():
        log(f"⚠️ 未找到阅读器模板 {READER_TEMPLATE}，跳过生成")
        return

    template = READER_TEMPLATE.read_text(encoding="utf-8")

    # 生成文件列表 JSON
    done_files = []
    for r in extract_results:
        if r.get("state") == "done":
            fname = r["file_name"]
            stem = Path(fname).stem
            done_files.append(f"{stem}/{stem}.md")

    files_json = json.dumps(done_files, ensure_ascii=False, indent=4)

    # 替换模板中的占位符
    html = template.replace("__FILES_PLACEHOLDER__", files_json)

    reader_path = output_dir / "reader.html"
    reader_path.write_text(html, encoding="utf-8")
    log(f"📖 阅读器已生成: {reader_path}")


# ============================================================
# 主流程
# ============================================================
def main():
    parser = argparse.ArgumentParser(
        description="MinerU API v4 批量 PDF 解析工具",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
示例:
    python3 mineru_batch.py ~/Documents/课件 -t YOUR_TOKEN
    python3 mineru_batch.py . -o ./output -t YOUR_TOKEN

获取 Token: https://mineru.net → API管理 → Token
        """,
    )
    parser.add_argument("pdf_dir", type=Path, help="包含 PDF 文件的目录")
    parser.add_argument("-t", "--token", help="MinerU API Token（也可通过环境变量 MINERU_TOKEN 设置）")
    parser.add_argument("-o", "--output", type=Path, default=None, help="输出目录（默认：{pdf_dir}/解析结果）")
    args = parser.parse_args()

    # Token 优先级: 命令行 > 环境变量
    token = args.token or os.environ.get("MINERU_TOKEN")
    if not token:
        print("=" * 60)
        print("❌ 未提供 MinerU API Token")
        print("=" * 60)
        print()
        print("获取 Token 的方法：")
        print("  1. 打开浏览器访问 https://mineru.net")
        print("  2. 注册/登录账号")
        print("  3. 进入「API 管理」→「Token」页面")
        print("  4. 点击「创建 Token」，复制生成的 Token")
        print()
        print("使用方法：")
        print("  python3 mineru_batch.py ./pdf_dir -t YOUR_TOKEN")
        print("  或")
        print("  export MINERU_TOKEN=YOUR_TOKEN")
        print("  python3 mineru_batch.py ./pdf_dir")
        print()
        sys.exit(1)

    pdf_dir = args.pdf_dir.resolve()
    if not pdf_dir.is_dir():
        print(f"❌ 目录不存在: {pdf_dir}")
        sys.exit(1)

    output_dir = (args.output or pdf_dir / "解析结果").resolve()

    log("=" * 60)
    log("MinerU API v4 批量 PDF 解析")
    log(f"  输入: {pdf_dir}")
    log(f"  输出: {output_dir}")
    log("=" * 60)

    try:
        # 步骤 1: 扫描
        pdf_files = scan_pdfs(pdf_dir)
        if not pdf_files:
            log("没有找到 PDF 文件，退出")
            return

        # 步骤 2: 获取上传链接
        batch_id, file_urls = request_upload_urls(pdf_files, token)

        # 步骤 3: 上传
        upload_files(pdf_files, file_urls)

        # 步骤 4: 轮询
        extract_results = poll_results(batch_id, token)

        # 步骤 5: 下载
        done_count, failed_list = download_results(extract_results, output_dir)

        # 步骤 6: 生成阅读器
        generate_reader(output_dir, extract_results)

        # 汇总
        log("=" * 60)
        log(f"✅ 成功: {done_count} 个")
        if failed_list:
            log(f"❌ 失败: {len(failed_list)} 个")
            for fname, err in failed_list:
                log(f"   - {fname}: {err}")
        log(f"📂 输出: {output_dir}")
        log(f"🌐 预览: python3 -m http.server 8765 -d {output_dir}")
        log("=" * 60)

    except Exception as e:
        log(f"❌ 出错: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)


if __name__ == "__main__":
    main()
