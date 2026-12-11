"""目标（被测产品）档案：把"SUT 特有的东西"从工具里挪到 JSON 里。

工具链不该认识 CAD、不认识 WebView2、也不该写死 `C:/.../cad.exe`。
一个产品 = 一份档案：启动参数、控件树深度、必须注入的环境变量、导航控件的 CSS 类、
"这一页是谁"的判据（identity）、禁止点击的名字。

用法：
    from gpkit.target import load_target
    t = load_target("cad")            # targets/cad.json
    t.app, t.depth, t.env, t.nav, t.deny, t.identity

没有档案时 load_target 会抛 FileNotFoundError——"先写档案再接产品"，
避免又出现一个只有脚本、没有配置的临时产物。
"""
from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from pathlib import Path

TARGETS_DIR = Path(__file__).resolve().parents[2] / "targets"

# 所有产品共用的安全底线：点了会弹系统对话框/改数据/把 SUT 关掉的名字。
# 档案里的 deny 是"在这个产品上额外要躲开的"，两者取并集。
BASE_DENY = [
    "关闭", "退出", "保存", "打开", "新建", "打印", "导出", "登录", "卸载", "更新",
    "Close", "Exit", "Save", "Open", "New", "Print", "Export", "Sign", "Login", "Update",
]


@dataclass
class NavRules:
    """导航控件怎么认：标签页类型、功能区下拉、状态栏下拉、顶栏面板、面板标题下拉。"""

    tab_type: str = "TabItem"
    sub_suffix: str = "-arrow"
    ribbon_prefix: str = "rb-"
    status_prefix: str = "sb-"
    panels: list[str] = field(default_factory=list)  # 顶栏面板的 CSS 类
    panel_title: str = ""  # 功能区面板标题（可点开成一整列命令的那种），类名前缀
    icon_only: str = ""   # 类名里带这个标记的按钮在界面上只画图标，内容只能靠悬停提示
    deny: list[str] = field(default_factory=list)
    deny_suffix: str = "close"

    def is_ribbon(self, cls: str) -> bool:
        return cls.endswith(self.sub_suffix) and cls.startswith(self.ribbon_prefix)

    def is_status(self, cls: str) -> bool:
        return cls.endswith(self.sub_suffix) and cls.startswith(self.status_prefix)

    def is_panel_title(self, cls: str) -> bool:
        """面板标题按钮：`rb-panel-title has-more`。

        这类控件的类名是"基础类 + 状态类"拼起来的，不以 `-arrow` 结尾，
        只按前缀认，后面跟什么都算（`has-more` 目前是唯一见到的状态）。
        """
        return bool(self.panel_title) and cls.startswith(self.panel_title)

    def denied(self, name: str, key: str) -> bool:
        """危险名单按"整名相等"匹配。

        这里不能用子串：`捕捉栅格设置` 只是状态栏上一个展开面板的按钮，
        被子串 `设置` 命中就再也采不到；真会弹系统窗口的是名字正好叫"设置"的那种。
        """
        clean = name.strip().lower()
        if clean and clean in {d.strip().lower() for d in self.deny}:
            return True
        return bool(self.deny_suffix) and key.lower().endswith(self.deny_suffix)


@dataclass
class Target:
    name: str
    app: str
    depth: int = 6
    env: dict[str, str] = field(default_factory=dict)
    identity: dict[str, str] = field(default_factory=lambda: {"class": ""})
    nav: NavRules = field(default_factory=NavRules)
    min_nodes: int = 25
    exe_name: str = ""
    # 运行时状态文字：这些节点是"页面此刻的状态"（如 `已修改`），不是页面的身份。
    # 进签名的过滤集，不进忽略集——否则同一页在脏/干净两种状态下会算成两页。
    volatile: list[str] = field(default_factory=list)

    def apply_env(self) -> None:
        """注入产品要求的环境变量（WebView2 必须 --force-renderer-accessibility 才有 DOM 层节点）。"""
        for k, v in self.env.items():
            os.environ[k] = v

    @property
    def identity_class(self) -> str:
        return self.identity.get("class", "")

    @property
    def identity_auto(self) -> str:
        return self.identity.get("auto", "")


def load_target(name: str) -> Target:
    path = TARGETS_DIR / f"{name}.json"
    if not path.exists():
        raise FileNotFoundError(f"没有目标档案：{path}（先写 targets/{name}.json 再接产品）")
    data = json.loads(path.read_text(encoding="utf-8"))
    nav_data = data.get("nav", {})
    return Target(
        name=data.get("name", name),
        app=data["app"],
        depth=int(data.get("depth", 6)),
        env=dict(data.get("env", {})),
        identity=dict(data.get("identity", {"class": ""})),
        nav=NavRules(
            tab_type=nav_data.get("tab_type", "TabItem"),
            sub_suffix=nav_data.get("sub_suffix", "-arrow"),
            ribbon_prefix=nav_data.get("ribbon_prefix", "rb-"),
            status_prefix=nav_data.get("status_prefix", "sb-"),
            panels=list(nav_data.get("panels", [])),
            panel_title=nav_data.get("panel_title", ""),
            icon_only=nav_data.get("icon_only", ""),
            deny=list(dict.fromkeys(BASE_DENY + list(data.get("deny", [])))),
            deny_suffix=nav_data.get("deny_suffix", "close"),
        ),
        min_nodes=int(data.get("min_nodes", 25)),
        volatile=list(data.get("volatile", [])),
        exe_name=data.get("exe_name") or Path(data["app"].removeprefix("path:")).name,
    )


def list_targets() -> list[str]:
    return sorted(p.stem for p in TARGETS_DIR.glob("*.json")) if TARGETS_DIR.exists() else []
