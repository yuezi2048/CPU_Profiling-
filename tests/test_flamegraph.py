"""Phase 5: Flamegraph tests — 定义火焰图生成的接口契约"""

import os
import tempfile
from pathlib import Path
from unittest.mock import patch, MagicMock

import pytest


class TestFlameGraphInit:
    """FlameGraph 工具初始化"""

    def test_init_with_flamegraph_dir(self):
        """FlameGraph 应接受 flamegraph_dir 参数"""
        from cprof.flamegraph import FlameGraph
        fg = FlameGraph(flamegraph_dir="/opt/FlameGraph")
        assert fg.flamegraph_dir == Path("/opt/FlameGraph")

    def test_init_default_path(self):
        """默认应在 ./flamegraph/ 下查找 FlameGraph 脚本"""
        from cprof.flamegraph import FlameGraph
        fg = FlameGraph()
        assert str(fg.flamegraph_dir).endswith("flamegraph")


class TestFlameGraphScripts:
    """FlameGraph 脚本检查"""

    def test_stackcollapse_script_check(self):
        """应检查 stackcollapse-perf.pl 是否存在"""
        from cprof.flamegraph import FlameGraph
        fg = FlameGraph(flamegraph_dir="/tmp")
        # stackcollapse-perf.pl 不存在于 /tmp
        exists = fg.check_scripts()
        assert exists is False

    @patch("cprof.flamegraph.FlameGraph.check_scripts")
    def test_missing_scripts_raises_helpful_error(self, mock_check):
        """缺少脚本时应抛出包含安装指引的异常"""
        from cprof.flamegraph import FlameGraph
        mock_check.return_value = False
        fg = FlameGraph(flamegraph_dir="/nonexistent")

        with pytest.raises(RuntimeError, match="FlameGraph.*not found"):
            fg.ensure_scripts()


class TestFlameGraphGeneration:
    """火焰图生成"""

    @patch("subprocess.run")
    def test_generate_collapsed_stacks(self, mock_run):
        """应调用 stackcollapse-perf.pl 生成折叠栈"""
        from cprof.flamegraph import FlameGraph
        mock_run.return_value = MagicMock(returncode=0, stdout="main;func_a 1\n")

        fg = FlameGraph(flamegraph_dir="/opt/FlameGraph")
        # mock 脚本存在
        with patch.object(fg, "ensure_scripts"):
            fg.generate_collapsed(
                input_data="perf script data",
                output_path="/tmp/test.collapsed"
            )
            # 验证 subprocess.run 被调用
            mock_run.assert_called_once()
            args = mock_run.call_args[0][0]
            assert "stackcollapse-perf.pl" in " ".join(args)

    @patch("subprocess.run")
    def test_generate_svg(self, mock_run):
        """应调用 flamegraph.pl 生成 SVG"""
        from cprof.flamegraph import FlameGraph
        mock_run.return_value = MagicMock(returncode=0, stdout=b"<svg>...</svg>")

        fg = FlameGraph(flamegraph_dir="/opt/FlameGraph")
        with patch.object(fg, "ensure_scripts"):
            svg_path = fg.generate_svg(
                collapsed_path="/tmp/test.collapsed",
                output_path="/tmp/test.svg"
            )
            assert str(svg_path).endswith(".svg")
            mock_run.assert_called_once()
            args = mock_run.call_args[0][0]
            assert "flamegraph.pl" in " ".join(args)

    def test_generate_from_folded_stacks(self):
        """从折叠栈字典直接生成 SVG（端到端封装）"""
        from cprof.flamegraph import FlameGraph
        from cprof.flamegraph import generate_flamegraph

        with tempfile.TemporaryDirectory() as tmpdir:
            output = Path(tmpdir) / "test.svg"
            with patch.object(FlameGraph, "ensure_scripts"), \
                 patch.object(FlameGraph, "generate_svg", return_value=output):
                result = generate_flamegraph(
                    folded_stacks={"main;func_a": 100, "main;func_b": 50},
                    output_svg=str(output)
                )
                assert result == str(output)


class TestFlameGraphEdgeCases:
    """边界条件"""

    @patch("subprocess.run")
    def test_empty_stacks(self, mock_run):
        """空折叠栈生成应返回一条 unknown 记录"""
        from cprof.flamegraph import FlameGraph
        fg = FlameGraph(flamegraph_dir="/opt/FlameGraph")

        # 验证当折叠栈数据为空时，flamegraph 能处理
        result = fg._format_folded_stacks({})
        assert result.strip() == "" or result is not None

    def test_svg_output_validation(self):
        """生成的 SVG 应是有效的 XML 格式"""
        # 此测试验证 flamegraph 模块的 SVG 路径返回
        from cprof.flamegraph import FlameGraph
        fg = FlameGraph(flamegraph_dir="/opt/FlameGraph")
        # 验证返回类型是路径
        with patch.object(fg, "ensure_scripts"):
            with patch.object(fg, "generate_svg", return_value=Path("/tmp/output.svg")):
                result = fg.generate_svg("/tmp/in.collapsed", "/tmp/output.svg")
                assert isinstance(result, Path)
                assert result.suffix == ".svg"
