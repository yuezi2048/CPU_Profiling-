"""火焰图生成

封装 Brendan Gregg 的 FlameGraph 工具链:
    - stackcollapse-perf.pl: 将 perf script 输出折叠为单行格式
    - flamegraph.pl: 从折叠栈生成 SVG 火焰图
"""

import subprocess
import tempfile
from pathlib import Path
from typing import Dict, Optional


class FlameGraph:
    """FlameGraph 工具封装"""

    def __init__(self, flamegraph_dir: str = "./flamegraph"):
        self.flamegraph_dir = Path(flamegraph_dir).resolve()

    def check_scripts(self) -> bool:
        """检查 FlameGraph 脚本是否存在"""
        collapse_pl = self.flamegraph_dir / "stackcollapse-perf.pl"
        flamegraph_pl = self.flamegraph_dir / "flamegraph.pl"
        return collapse_pl.exists() and flamegraph_pl.exists()

    def ensure_scripts(self) -> None:
        """确保 FlameGraph 脚本可用，否则抛出安装指引"""
        if not self.check_scripts():
            raise RuntimeError(
                "FlameGraph scripts not found. "
                "Please clone them first:\n"
                "  git clone https://github.com/brendangregg/FlameGraph.git "
                f"{self.flamegraph_dir}"
            )

    def generate_collapsed(self, input_data: str,
                           output_path: str) -> Path:
        """调用 stackcollapse-perf.pl 生成折叠栈

        Args:
            input_data: perf script 格式的原始数据
            output_path: 输出文件路径

        Returns:
            输出文件的 Path
        """
        self.ensure_scripts()
        collapse_pl = self.flamegraph_dir / "stackcollapse-perf.pl"
        output = Path(output_path)

        result = subprocess.run(
            [str(collapse_pl)],
            input=input_data,
            capture_output=True,
            text=True,
            timeout=30,
        )
        output.write_text(result.stdout)
        return output

    def generate_svg(self, collapsed_path: str,
                     output_path: Optional[str] = None) -> Path:
        """调用 flamegraph.pl 从折叠栈生成 SVG

        Args:
            collapsed_path: 折叠栈文件路径
            output_path: 输出 SVG 路径 (默认自动生成)

        Returns:
            输出 SVG 文件的 Path
        """
        self.ensure_scripts()
        flamegraph_pl = self.flamegraph_dir / "flamegraph.pl"
        output = Path(output_path) if output_path else Path(collapsed_path).with_suffix(".svg")

        with open(collapsed_path, "r") as f:
            input_data = f.read()

        result = subprocess.run(
            [str(flamegraph_pl)],
            input=input_data,
            capture_output=True,
            timeout=30,
        )
        output.write_bytes(result.stdout)
        return output

    def _format_folded_stacks(self, folded_stacks: Dict[str, int]) -> str:
        """将折叠栈字典格式化为 flamegraph.pl 输入

        Args:
            folded_stacks: {"func_a;func_b": count, ...}

        Returns:
            折叠栈文本
        """
        if not folded_stacks:
            return ""
        lines = [
            f"{stack} {count}"
            for stack, count in sorted(
                folded_stacks.items(), key=lambda x: x[1], reverse=True
            )
        ]
        return "\n".join(lines)


def generate_flamegraph(folded_stacks: Dict[str, int],
                        output_svg: str,
                        flamegraph_dir: str = "./flamegraph") -> str:
    """从折叠栈直接生成 SVG 火焰图 (便捷函数)

    Args:
        folded_stacks: {"func_a;func_b": count, ...}
        output_svg: SVG 输出路径
        flamegraph_dir: FlameGraph 脚本目录

    Returns:
        SVG 文件的路径字符串
    """
    fg = FlameGraph(flamegraph_dir=flamegraph_dir)
    fg.ensure_scripts()

    with tempfile.NamedTemporaryFile(mode="w", suffix=".collapsed",
                                     delete=False) as f:
        content = fg._format_folded_stacks(folded_stacks)
        f.write(content)
        collapsed_path = f.name

    return str(fg.generate_svg(collapsed_path, output_svg))
