"""合奏台专用异常。"""
from __future__ import annotations


class EnsembleError(RuntimeError):
    """合奏台流程的基础异常。"""


class MissingArrival(EnsembleError):
    """名录登记存在，但实际声片未到（有名录未实际到段）。"""

    def __init__(self, item_id: str, detail: str = ""):
        self.item_id = item_id
        super().__init__(f"到件缺失 {item_id}: {detail or 'catalog-only segment'}")


class AuthorizationBlocked(EnsembleError):
    """授权/许可不允许该操作（超音域、无过渡点、原调限定等）。"""


class AssemblyBlocked(EnsembleError):
    """谱件无法在获准范围内凑齐齐声部（材料或时差/过渡许可不满足）。"""

    def __init__(self, score_id: str, reasons: list[str]):
        self.score_id = score_id
        self.reasons = reasons
        super().__init__(f"谱件 {score_id} 无法合规凑齐声部: " + "; ".join(reasons))
