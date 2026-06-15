#!/usr/bin/env python3
"""Koko Running 本地桌面审核器。

无端口、本机运行的人工审核入口。这台 Linux 工作站默认使用 Tkinter，
因为本地已经具备 Tkinter 和 Pillow；PySide6 保留为后续打包选项。
"""

from __future__ import annotations

import argparse
import subprocess
import sys
import webbrowser
from datetime import datetime
from pathlib import Path
from typing import Any


PACKAGE_DIR = Path(__file__).resolve().parents[1]
if str(PACKAGE_DIR) not in sys.path:
    sys.path.insert(0, str(PACKAGE_DIR))

import koko_agent_api  # noqa: E402
import koko_review_service  # noqa: E402


VERDICT_LABEL_TO_VALUE = {
    "待复核": "pending",
    "通过": "pass",
    "不通过": "reject",
}
VERDICT_VALUE_TO_LABEL = {value: label for label, value in VERDICT_LABEL_TO_VALUE.items()}

STATUS_LABELS = {
    "allowed_candidate": "可上架候选",
    "blocked": "已阻断",
    "eligible": "可采集",
    "manual_review_required": "需要人工复核",
    "manual_review_required_no_pass_for_dianxiaomi_collection": "无通过商品，店小秘采集前需要人工复核",
    "not_eligible": "不可采集",
    "partial": "部分完成",
    "pass": "通过",
    "pending": "待复核",
    "prohibited_direct_listing": "禁止直接上架",
    "reference_only": "仅作趋势参考",
    "reject": "不通过",
    "review": "人工复核",
    "review_to_user_confirm": "等待用户确认",
    "unknown": "未知",
    "waiting_user_confirmation": "等待用户确认",
}

PLATFORM_LABELS = {
    "amazon": "亚马逊 Amazon",
    "temu": "Temu 趋势参考",
    "1688": "1688",
    "unknown": "未知来源",
}

REASON_LABELS = {
    "High-risk exclusion keyword matched": "命中高风险排除词",
    "High-risk exclusion keyword matched; product cannot auto-pass.": "命中高风险排除词，Koko 不能自动判定为通过。",
    "product cannot auto-pass.": "Koko 不能自动判定为通过",
    "exact gate did not pass": "1688 同款门禁未通过。",
    "missing_supplier_match": "缺少可用的 1688 同款货源证据。",
    "insufficient_margin": "利润空间不足。",
    "restricted_product": "疑似限制类或资质风险商品。",
    "data_incomplete": "关键验收字段不完整，需要人工复核。",
}


def zh_status(value: Any) -> str:
    if value is None or value == "":
        return "未知"
    return STATUS_LABELS.get(str(value), str(value))


def zh_platform(value: Any) -> str:
    if value is None or value == "":
        return "未知来源"
    return PLATFORM_LABELS.get(str(value).lower(), str(value))


def zh_reason(value: Any) -> str:
    if value is None or value == "":
        return "暂无"
    text = str(value).strip()
    if not text:
        return "暂无"
    parts = [part.strip() for part in text.split(";") if part.strip()]
    translated: list[str] = []
    for part in parts:
        normalized = f"{part}." if part == "High-risk exclusion keyword matched" else part
        translated.append(REASON_LABELS.get(normalized, REASON_LABELS.get(part, part)))
    return "；".join(translated)


def verdict_value(label_or_value: str) -> str:
    return VERDICT_LABEL_TO_VALUE.get(label_or_value, label_or_value)


def pyside_import_error() -> str:
    try:
        import PySide6  # noqa: F401
    except Exception as exc:  # pragma: no cover - depends on local environment
        return str(exc)
    return ""


def tkinter_import_error() -> str:
    try:
        import tkinter  # noqa: F401
        import PIL  # noqa: F401
    except Exception as exc:  # pragma: no cover - depends on local environment
        return str(exc)
    return ""


def fontconfig_chinese_font() -> str:
    try:
        result = subprocess.run(
            ["fc-match", "sans:lang=zh-cn"],
            check=False,
            capture_output=True,
            text=True,
            timeout=2,
        )
    except Exception:
        return ""
    if result.returncode != 0:
        return ""
    output = result.stdout.strip()
    if '"' not in output:
        return output
    return output.split('"')[1]


def require_pyside6() -> None:
    error = pyside_import_error()
    if error:
        raise SystemExit(
            "当前环境没有安装 PySide6。可以在 Koko 运行环境中安装：\n"
            "  python -m pip install PySide6\n\n"
            "Windows 11 后续打包版本应通过 PyInstaller 一起内置 PySide6。\n"
            f"导入错误：{error}"
        )


def resolve_toolkit(requested: str) -> str:
    if requested == "tk":
        error = tkinter_import_error()
        if error:
            raise SystemExit(f"当前环境不可用 Tkinter/Pillow：{error}")
        return "tk"
    if requested == "pyside":
        require_pyside6()
        return "pyside"
    if not tkinter_import_error():
        return "tk"
    require_pyside6()
    return "pyside"


def row_label(row: dict[str, Any]) -> str:
    source_id = row.get("source_product_id") or row.get("id") or "unknown"
    decision = row.get("decision") or "unknown"
    platform = row.get("source_platform") or "unknown"
    title = row.get("title_zh") or row.get("title_en") or row.get("title") or ""
    return f"{source_id}｜{zh_platform(platform)}｜{zh_status(decision)}｜{title}"


def verdict_label(value: Any) -> str:
    return VERDICT_VALUE_TO_LABEL.get(str(value or "pending"), "待复核")


def artifact_path_from_url(url: str) -> Path | None:
    if not url:
        return None
    if url.startswith("/artifact/"):
        return PACKAGE_DIR / url.removeprefix("/artifact/")
    path = Path(url)
    if path.is_absolute():
        return path
    if not url.startswith("http://") and not url.startswith("https://"):
        return PACKAGE_DIR / url
    return None


class ReviewDeskState:
    def __init__(self) -> None:
        self.state: dict[str, Any] = {}
        self.rows: list[dict[str, Any]] = []
        self.current_row: dict[str, Any] | None = None

    def refresh(self) -> None:
        self.state = koko_review_service.build_state()
        self.rows = list(self.state.get("rows") or [])
        if self.current_row:
            current_id = self.current_row.get("id")
            self.current_row = next((row for row in self.rows if row.get("id") == current_id), None)
        if not self.current_row and self.rows:
            self.current_row = self.rows[0]

    def summary_text(self) -> str:
        summary = self.state.get("summary") or {}
        refreshed_at = datetime.now().strftime("%H:%M:%S")
        return (
            f"候选：{len(self.rows)} 个｜"
            f"可采集：{summary.get('review_candidate_count', 0)} 个｜"
            f"店小秘：{zh_status(summary.get('dianxiaomi_status', 'unknown'))}｜"
            f"自动发布：关闭｜"
            f"已刷新：{refreshed_at}"
        )


def run_tk_review_desk() -> int:
    import tkinter as tk
    import tkinter.font as tkfont
    from tkinter import messagebox, ttk

    from PIL import Image, ImageTk

    def preferred_font(root: tk.Tk) -> str:
        families = {family.lower(): family for family in tkfont.families(root)}
        windows_candidates = (
            "Microsoft YaHei UI",
            "Microsoft YaHei",
            "SimHei",
            "DengXian",
            "Arial Unicode MS",
        )
        linux_candidates = (
            "gothic",
            "urw gothic l",
            "nimbus sans l",
            "song ti",
            "fangsong ti",
            "mincho",
            "clearlyu",
        )
        shared_candidates = (
            "Noto Sans CJK SC",
            "Source Han Sans SC",
            "WenQuanYi Micro Hei",
            "Noto Sans CJK",
            "Noto Sans",
            "Ubuntu",
            "DejaVu Sans",
        )
        candidates = windows_candidates + shared_candidates if sys.platform == "win32" else linux_candidates + shared_candidates
        for family in candidates:
            if family.lower() in families:
                candidate = families[family.lower()]
                actual = tkfont.Font(root=root, family=candidate, size=12).actual().get("family", "")
                if str(actual).lower() != "fixed":
                    return candidate
        if sys.platform == "win32":
            return "Microsoft YaHei UI"
        return "gothic" if "gothic" in families else "TkDefaultFont"

    class TkReviewDesk:
        def __init__(self) -> None:
            self.model = ReviewDeskState()
            self.root = tk.Tk()
            self.root.title("Koko Running 本地审核台")
            self.root.geometry("1440x900")
            self.root.minsize(1180, 760)
            self.root.configure(bg="#f7f7f8")
            self.source_photo: ImageTk.PhotoImage | None = None
            self.supplier_photo: ImageTk.PhotoImage | None = None

            self.font_family = preferred_font(self.root)
            self.font_body = (self.font_family, 12)
            self.font_small = (self.font_family, 11)
            self.font_title = (self.font_family, 17, "bold")
            self.configure_style()

            self.summary_var = tk.StringVar()
            self.same_product_var = tk.StringVar(value="待复核")
            self.compliance_var = tk.StringVar(value="待复核")

            self.root.columnconfigure(0, weight=1)
            self.root.rowconfigure(1, weight=1)
            self.root.rowconfigure(2, weight=0)

            header = ttk.Frame(self.root, style="Surface.TFrame")
            header.grid(row=0, column=0, sticky="ew", padx=16, pady=(14, 8))
            header.columnconfigure(0, weight=1)
            ttk.Label(header, text="Koko Running 本地审核台", style="Title.TLabel").grid(row=0, column=0, sticky="w")
            ttk.Label(header, textvariable=self.summary_var, style="Muted.TLabel").grid(row=1, column=0, sticky="w", pady=(4, 0))

            main = ttk.Panedwindow(self.root, orient=tk.HORIZONTAL)
            main.grid(row=1, column=0, sticky="nsew", padx=16, pady=(0, 14))

            left = ttk.Frame(main, style="Panel.TFrame", padding=(10, 10, 10, 10))
            left.rowconfigure(1, weight=1)
            left.columnconfigure(0, weight=1)
            ttk.Label(left, text="候选商品", style="Section.TLabel").grid(row=0, column=0, columnspan=2, sticky="w", pady=(0, 8))
            self.row_list = tk.Listbox(
                left,
                exportselection=False,
                activestyle="none",
                bg="#ffffff",
                fg="#1f2328",
                selectbackground="#dbeafe",
                selectforeground="#111827",
                highlightthickness=1,
                highlightbackground="#d8dee4",
                highlightcolor="#8c959f",
                borderwidth=0,
                relief="flat",
                font=self.font_body,
            )
            self.row_list.grid(row=1, column=0, sticky="nsew")
            scrollbar = ttk.Scrollbar(left, orient="vertical", command=self.row_list.yview)
            scrollbar.grid(row=1, column=1, sticky="ns")
            self.row_list.configure(yscrollcommand=scrollbar.set)
            self.row_list.bind("<<ListboxSelect>>", self.on_select)

            right = ttk.Frame(main, style="Panel.TFrame", padding=(12, 12, 12, 12))
            right.columnconfigure(0, weight=1)
            right.columnconfigure(1, weight=1)
            right.rowconfigure(1, weight=4, minsize=320)
            right.rowconfigure(2, weight=3, minsize=180)

            ttk.Label(right, text="图片核对", style="Section.TLabel").grid(row=0, column=0, columnspan=2, sticky="w", pady=(0, 8))
            self.source_image = tk.Label(
                right,
                text="Amazon 图片",
                anchor="center",
                bg="#ffffff",
                fg="#6b7280",
                bd=1,
                relief="solid",
                font=self.font_body,
                width=56,
                height=18,
            )
            self.source_image.grid(row=1, column=0, sticky="nsew", padx=(0, 6), pady=(0, 12))
            self.supplier_image = tk.Label(
                right,
                text="1688 图片",
                anchor="center",
                bg="#ffffff",
                fg="#6b7280",
                bd=1,
                relief="solid",
                font=self.font_body,
                width=56,
                height=18,
            )
            self.supplier_image.grid(row=1, column=1, sticky="nsew", padx=(6, 0), pady=(0, 12))

            detail_frame = ttk.Frame(right, style="Panel.TFrame")
            detail_frame.grid(row=2, column=0, columnspan=2, sticky="nsew")
            detail_frame.columnconfigure(0, weight=1)
            detail_frame.rowconfigure(1, weight=1)
            ttk.Label(detail_frame, text="商品与决策信息", style="Section.TLabel").grid(row=0, column=0, sticky="w", pady=(0, 8))
            self.detail = tk.Text(
                detail_frame,
                height=10,
                wrap="word",
                bg="#ffffff",
                fg="#1f2328",
                insertbackground="#1f2328",
                selectbackground="#dbeafe",
                borderwidth=1,
                relief="solid",
                padx=12,
                pady=10,
                font=self.font_body,
            )
            self.detail.grid(row=1, column=0, sticky="nsew")
            self.detail.tag_configure("body", spacing1=4, spacing2=2, spacing3=10, lmargin1=4, lmargin2=18)

            review_panel = ttk.Frame(right, style="Panel.TFrame")
            review_panel.grid(row=3, column=0, columnspan=2, sticky="ew", pady=(12, 0))
            review_panel.columnconfigure(1, weight=1)
            review_panel.columnconfigure(3, weight=1)
            ttk.Label(review_panel, text="人工审核", style="Section.TLabel").grid(row=0, column=0, columnspan=4, sticky="w", pady=(0, 8))
            verdicts = ttk.Frame(review_panel, style="Panel.TFrame")
            verdicts.grid(row=1, column=0, columnspan=4, sticky="ew")
            for index in range(6):
                verdicts.columnconfigure(index, weight=1)
            ttk.Label(verdicts, text="1688 同款", style="Field.TLabel").grid(row=0, column=0, sticky="w")
            ttk.Combobox(verdicts, textvariable=self.same_product_var, values=tuple(VERDICT_LABEL_TO_VALUE), state="readonly", font=self.font_body).grid(row=0, column=1, sticky="ew", padx=(8, 18))
            ttk.Label(verdicts, text="合规审核", style="Field.TLabel").grid(row=0, column=2, sticky="w")
            ttk.Combobox(verdicts, textvariable=self.compliance_var, values=tuple(VERDICT_LABEL_TO_VALUE), state="readonly", font=self.font_body).grid(row=0, column=3, sticky="ew", padx=(8, 0))

            ttk.Label(review_panel, text="备注", style="Field.TLabel").grid(row=2, column=0, sticky="nw", pady=(10, 0))
            self.note = tk.Text(
                review_panel,
                height=3,
                wrap="word",
                bg="#ffffff",
                fg="#1f2328",
                insertbackground="#1f2328",
                selectbackground="#dbeafe",
                borderwidth=1,
                relief="solid",
                padx=10,
                pady=8,
                font=self.font_body,
            )
            self.note.grid(row=2, column=1, columnspan=3, sticky="ew", pady=(10, 0))

            main.add(left, weight=1)
            main.add(right, weight=3)

            footer = ttk.Frame(self.root, style="Toolbar.TFrame", padding=(16, 10, 16, 14))
            footer.grid(row=2, column=0, sticky="ew")
            for index in range(5):
                footer.columnconfigure(index, weight=1)
            ttk.Button(footer, text="刷新", command=self.refresh, style="Secondary.TButton").grid(row=0, column=0, sticky="ew", padx=(0, 6))
            ttk.Button(footer, text="保存审核结论", command=self.save_verdict, style="Primary.TButton").grid(row=0, column=1, sticky="ew", padx=6)
            ttk.Button(footer, text="重新计算决策", command=self.replay, style="Secondary.TButton").grid(row=0, column=2, sticky="ew", padx=6)
            ttk.Button(footer, text="打开图片对比", command=self.open_contact_sheet, style="Secondary.TButton").grid(row=0, column=3, sticky="ew", padx=6)
            ttk.Button(footer, text="打开运营报告", command=self.open_report, style="Secondary.TButton").grid(row=0, column=4, sticky="ew", padx=(6, 0))

            self.refresh()

        def configure_style(self) -> None:
            for font_name in ("TkDefaultFont", "TkTextFont", "TkMenuFont", "TkHeadingFont"):
                try:
                    tkfont.nametofont(font_name).configure(family=self.font_family, size=12)
                except tk.TclError:
                    pass
            style = ttk.Style(self.root)
            try:
                style.theme_use("clam")
            except tk.TclError:
                pass
            style.configure(".", font=self.font_body)
            style.configure("Surface.TFrame", background="#f7f7f8")
            style.configure("Panel.TFrame", background="#f7f7f8")
            style.configure("Toolbar.TFrame", background="#f7f7f8")
            style.configure("Title.TLabel", background="#f7f7f8", foreground="#1f2328", font=self.font_title)
            style.configure("Section.TLabel", background="#f7f7f8", foreground="#1f2328", font=(self.font_family, 12, "bold"))
            style.configure("Field.TLabel", background="#f7f7f8", foreground="#374151", font=self.font_body)
            style.configure("Muted.TLabel", background="#f7f7f8", foreground="#57606a", font=self.font_small)
            style.configure("TCombobox", fieldbackground="#ffffff", background="#ffffff", foreground="#1f2328", arrowsize=14, padding=6)
            style.configure("Primary.TButton", font=self.font_body, padding=(14, 8), background="#111827", foreground="#ffffff")
            style.map("Primary.TButton", background=[("active", "#24292f"), ("pressed", "#111827")], foreground=[("disabled", "#8c959f")])
            style.configure("Secondary.TButton", font=self.font_body, padding=(14, 8), background="#ffffff", foreground="#1f2328")
            style.map("Secondary.TButton", background=[("active", "#f3f4f6"), ("pressed", "#e5e7eb")])

        def refresh(self) -> None:
            current_id = self.model.current_row.get("id") if self.model.current_row else ""
            self.model.refresh()
            self.summary_var.set(self.model.summary_text())
            self.row_list.delete(0, tk.END)
            selected_index = 0
            for index, row in enumerate(self.model.rows):
                self.row_list.insert(tk.END, row_label(row))
                if row.get("id") == current_id:
                    selected_index = index
            if self.model.rows:
                self.row_list.selection_set(selected_index)
                self.row_list.activate(selected_index)
                self.select_index(selected_index)

        def on_select(self, _event: object) -> None:
            selection = self.row_list.curselection()
            if selection:
                self.select_index(int(selection[0]))

        def select_index(self, index: int) -> None:
            if index < 0 or index >= len(self.model.rows):
                return
            self.model.current_row = self.model.rows[index]
            self.render_row()

        def render_row(self) -> None:
            row = self.model.current_row or {}
            self.detail.delete("1.0", tk.END)
            lines = [
                f"商品ID：{row.get('id', '')}",
                f"来源平台：{zh_platform(row.get('source_platform'))} / {row.get('source_product_id', '')}",
                f"Koko 决策：{zh_status(row.get('decision', ''))}",
                f"采集资格：{row.get('collection_eligibility_label', '') or zh_status(row.get('collection_eligibility', ''))}",
                f"中文摘要：{row.get('title_zh', '') or '暂无中文摘要'}",
                f"原文标题：{row.get('title_en', '') or row.get('title', '') or '暂无'}",
                f"亚马逊价格：{row.get('amazon_price_label', '') or '暂无'}",
                f"1688 价格：{row.get('supplier_price_label', '') or '暂无'}",
                f"1688 供应商：{row.get('supplier_candidate_id', '') or '暂无'}",
                f"货源链接：{row.get('product_url', '') or '暂无，需要人工打开图片对比或重新确认货源'}",
                f"判断原因：{zh_reason(row.get('match_reason'))}",
            ]
            self.detail.insert(tk.END, "\n\n".join(lines), "body")
            self.same_product_var.set(verdict_label(row.get("same_product_verdict")))
            self.compliance_var.set(verdict_label(row.get("compliance_verdict")))
            self.note.delete("1.0", tk.END)
            self.note.insert(tk.END, row.get("manual_review_note", ""))
            self.source_photo = self.load_photo(row.get("source_image_full_url") or row.get("source_image_url"))
            self.supplier_photo = self.load_photo(row.get("supplier_image_full_url") or row.get("supplier_image_url"))
            self.render_photo(self.source_image, self.source_photo, "未找到 Amazon 本地图片")
            self.render_photo(self.supplier_image, self.supplier_photo, "未找到 1688 本地图片")

        def load_photo(self, url: str) -> ImageTk.PhotoImage | None:
            path = artifact_path_from_url(url)
            if not path or not path.exists():
                return None
            try:
                image = Image.open(path)
                image.thumbnail((580, 360))
                return ImageTk.PhotoImage(image)
            except Exception:
                return None

        def render_photo(self, label: tk.Label, photo: ImageTk.PhotoImage | None, fallback: str) -> None:
            if photo:
                label.configure(image=photo, text="")
            else:
                label.configure(image="", text=fallback)

        def save_verdict(self) -> None:
            row = self.model.current_row
            if not row:
                return
            result = koko_review_service.save_manual_verdicts(
                {
                    str(row.get("id")): {
                        "same_product_verdict": verdict_value(self.same_product_var.get()),
                        "compliance_verdict": verdict_value(self.compliance_var.get()),
                        "note": self.note.get("1.0", tk.END).strip(),
                    }
                },
                reviewer="koko_review_desk_linux",
            )
            messagebox.showinfo(
                "已保存",
                f"审核结论已保存。\n图片同款：{result['saved_image_verdict_count']}\n合规审核：{result['saved_compliance_verdict_count']}",
            )
            self.refresh()

        def replay(self) -> None:
            result = koko_agent_api.run_replay_manual_review()
            if result.get("returncode") == 0:
                messagebox.showinfo("重新计算完成", f"状态：{zh_status(result.get('status'))}")
            else:
                messagebox.showwarning("重新计算失败", result.get("stderr") or "重新计算失败")
            self.refresh()

        def open_contact_sheet(self) -> None:
            row = self.model.current_row or {}
            path = artifact_path_from_url(row.get("contact_sheet_url") or "")
            if path and path.exists():
                webbrowser.open(path.resolve().as_uri())

        def open_report(self) -> None:
            artifacts = koko_agent_api.delivery_artifacts()
            path = Path(artifacts["operational_report_path"])
            if path.exists():
                webbrowser.open(path.resolve().as_uri())

        def run(self) -> int:
            self.root.mainloop()
            return 0

    return TkReviewDesk().run()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="运行 Koko Running 本地桌面审核器。")
    parser.add_argument("--check", action="store_true", help="检查本机依赖和审核数据状态，然后退出。")
    parser.add_argument("--toolkit", choices=("auto", "tk", "pyside"), default="auto", help="桌面工具包。本机默认使用 Tkinter。")
    args = parser.parse_args(argv)
    if args.check:
        error = pyside_import_error()
        tk_error = tkinter_import_error()
        state = koko_review_service.build_state()
        print(
            {
                "界面语言": "zh-CN",
                "默认界面": "Tkinter" if resolve_toolkit(args.toolkit) == "tk" else "PySide6",
                "Tkinter可用": not bool(tk_error),
                "PySide6可用": not bool(error),
                "候选数": len(state.get("rows") or []),
                "可采集数": (state.get("summary") or {}).get("review_candidate_count", 0),
                "店小秘状态": zh_status((state.get("summary") or {}).get("dianxiaomi_status")),
                "系统中文字体": fontconfig_chinese_font(),
                "default_toolkit": resolve_toolkit(args.toolkit) if (args.toolkit != "pyside" or not error) and (args.toolkit != "tk" or not tk_error) else args.toolkit,
                "tkinter_available": not bool(tk_error),
                "tkinter_error": tk_error,
                "pyside6_available": not bool(error),
                "pyside6_error": error,
                "rows": len(state.get("rows") or []),
                "eligible": (state.get("summary") or {}).get("review_candidate_count", 0),
                "dianxiaomi_status": (state.get("summary") or {}).get("dianxiaomi_status"),
            }
        )
        return 0

    toolkit = resolve_toolkit(args.toolkit)
    if toolkit == "tk":
        return run_tk_review_desk()

    from PySide6.QtCore import Qt
    from PySide6.QtGui import QPixmap
    from PySide6.QtWidgets import (
        QApplication,
        QComboBox,
        QHBoxLayout,
        QLabel,
        QListWidget,
        QListWidgetItem,
        QMainWindow,
        QMessageBox,
        QPushButton,
        QPlainTextEdit,
        QSplitter,
        QVBoxLayout,
        QWidget,
    )

    class ReviewDeskWindow(QMainWindow):
        def __init__(self) -> None:
            super().__init__()
            self.model = ReviewDeskState()
            self.model.refresh()
            self.setWindowTitle("Koko Running 本地审核台")
            self.resize(1280, 760)

            self.summary = QLabel()
            self.list_widget = QListWidget()
            self.detail = QPlainTextEdit()
            self.detail.setReadOnly(True)
            self.source_image = QLabel("Amazon 图片")
            self.source_image.setAlignment(Qt.AlignCenter)
            self.source_image.setMinimumSize(320, 260)
            self.source_image.setScaledContents(False)
            self.supplier_image = QLabel("1688 图片")
            self.supplier_image.setAlignment(Qt.AlignCenter)
            self.supplier_image.setMinimumSize(320, 260)
            self.same_product = QComboBox()
            self.same_product.addItems(list(VERDICT_LABEL_TO_VALUE))
            self.compliance = QComboBox()
            self.compliance.addItems(list(VERDICT_LABEL_TO_VALUE))
            self.note = QPlainTextEdit()
            self.note.setPlaceholderText("人工复核备注")
            self.note.setMaximumHeight(120)

            refresh_btn = QPushButton("刷新")
            save_btn = QPushButton("保存审核结论")
            replay_btn = QPushButton("重新计算决策")
            open_contact_btn = QPushButton("打开图片对比")
            open_report_btn = QPushButton("打开运营报告")

            refresh_btn.clicked.connect(self.refresh)
            save_btn.clicked.connect(self.save_verdict)
            replay_btn.clicked.connect(self.replay)
            open_contact_btn.clicked.connect(self.open_contact_sheet)
            open_report_btn.clicked.connect(self.open_report)
            self.list_widget.currentItemChanged.connect(self.select_row)

            left = QWidget()
            left_layout = QVBoxLayout(left)
            left_layout.addWidget(self.summary)
            left_layout.addWidget(self.list_widget)

            images = QWidget()
            images_layout = QHBoxLayout(images)
            images_layout.addWidget(self.source_image)
            images_layout.addWidget(self.supplier_image)

            right = QWidget()
            right_layout = QVBoxLayout(right)
            right_layout.addWidget(images)
            right_layout.addWidget(self.detail)
            right_layout.addWidget(QLabel("1688 同款审核"))
            right_layout.addWidget(self.same_product)
            right_layout.addWidget(QLabel("Logo / 专利 / 欧盟资质 / 限制类目合规审核"))
            right_layout.addWidget(self.compliance)
            right_layout.addWidget(self.note)
            button_bar = QWidget()
            button_layout = QHBoxLayout(button_bar)
            for button in (refresh_btn, save_btn, replay_btn, open_contact_btn, open_report_btn):
                button_layout.addWidget(button)
            right_layout.addWidget(button_bar)

            splitter = QSplitter()
            splitter.addWidget(left)
            splitter.addWidget(right)
            splitter.setStretchFactor(0, 1)
            splitter.setStretchFactor(1, 3)
            self.setCentralWidget(splitter)
            self.refresh()

        def refresh(self) -> None:
            current_id = self.model.current_row.get("id") if self.model.current_row else ""
            self.model.refresh()
            self.summary.setText(self.model.summary_text())
            self.list_widget.clear()
            selected_index = 0
            for index, row in enumerate(self.model.rows):
                item = QListWidgetItem(row_label(row))
                item.setData(Qt.UserRole, row.get("id"))
                self.list_widget.addItem(item)
                if row.get("id") == current_id:
                    selected_index = index
            if self.model.rows:
                self.list_widget.setCurrentRow(selected_index)
                self.select_row(self.list_widget.currentItem())

        def select_row(self, current: QListWidgetItem | None) -> None:
            row_id = current.data(Qt.UserRole) if current else ""
            self.model.current_row = next((row for row in self.model.rows if row.get("id") == row_id), None)
            self.render_row()

        def render_row(self) -> None:
            row = self.model.current_row or {}
            self.detail.setPlainText(
                "\n".join(
                    [
                        f"商品ID：{row.get('id', '')}",
                        f"来源：{row.get('source_platform', '')} / {row.get('source_product_id', '')}",
                        f"Koko 决策：{zh_status(row.get('decision', ''))}",
                        f"采集资格：{row.get('collection_eligibility_label', '') or zh_status(row.get('collection_eligibility', ''))}",
                        f"中文标题：{row.get('title_zh', '')}",
                        f"英文标题：{row.get('title_en', '')}",
                        f"Amazon 价格：{row.get('amazon_price_label', '')}",
                        f"1688 价格：{row.get('supplier_price_label', '')}",
                        f"供应商：{row.get('supplier_candidate_id', '')}",
                        f"货源链接：{row.get('product_url', '')}",
                        f"判断原因：{row.get('match_reason', '')}",
                    ]
                )
            )
            self.same_product.setCurrentText(verdict_label(row.get("same_product_verdict")))
            self.compliance.setCurrentText(verdict_label(row.get("compliance_verdict")))
            self.note.setPlainText(row.get("manual_review_note", ""))
            self.render_image(self.source_image, row.get("source_image_full_url") or row.get("source_image_url"))
            self.render_image(self.supplier_image, row.get("supplier_image_full_url") or row.get("supplier_image_url"))

        def render_image(self, label: QLabel, url: str) -> None:
            path = artifact_path_from_url(url)
            if not path or not path.exists():
                label.setText("未找到本地图片")
                label.setPixmap(QPixmap())
                return
            pixmap = QPixmap(str(path))
            if pixmap.isNull():
                label.setText("图片不可用")
                label.setPixmap(QPixmap())
                return
            label.setPixmap(pixmap.scaled(label.size(), Qt.KeepAspectRatio, Qt.SmoothTransformation))

        def save_verdict(self) -> None:
            row = self.model.current_row
            if not row:
                return
            result = koko_review_service.save_manual_verdicts(
                {
                    str(row.get("id")): {
                        "same_product_verdict": verdict_value(self.same_product.currentText()),
                        "compliance_verdict": verdict_value(self.compliance.currentText()),
                        "note": self.note.toPlainText(),
                    }
                },
                reviewer="koko_review_desk",
            )
            QMessageBox.information(self, "已保存", f"审核结论已保存。图片同款：{result['saved_image_verdict_count']}，合规审核：{result['saved_compliance_verdict_count']}")
            self.refresh()

        def replay(self) -> None:
            result = koko_agent_api.run_replay_manual_review()
            if result.get("returncode") == 0:
                QMessageBox.information(self, "重新计算完成", f"状态：{zh_status(result.get('status'))}")
            else:
                QMessageBox.warning(self, "重新计算失败", result.get("stderr") or "重新计算失败")
            self.refresh()

        def open_contact_sheet(self) -> None:
            row = self.model.current_row or {}
            path = artifact_path_from_url(row.get("contact_sheet_url") or "")
            if path and path.exists():
                webbrowser.open(path.resolve().as_uri())

        def open_report(self) -> None:
            artifacts = koko_agent_api.delivery_artifacts()
            path = Path(artifacts["operational_report_path"])
            if path.exists():
                webbrowser.open(path.resolve().as_uri())

    app = QApplication(sys.argv)
    window = ReviewDeskWindow()
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
