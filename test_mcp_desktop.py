import runpy
import sys
import unittest
from pathlib import Path
from unittest.mock import Mock, patch


class DispatchTests(unittest.TestCase):
    def test_input_tools_accept_mcp_arguments(self):
        desktop = Mock()
        with patch.dict(sys.modules, desktop=desktop), patch.object(sys, 'path', sys.path.copy()):
            handle = runpy.run_path(str(Path(__file__).with_name('mcp_desktop.py')))['handle']
        cases = [
            ('mouse_move', {'x': 12, 'y': -3, 'if_idle': 2}, desktop.move),
            ('mouse_click', {}, desktop.click),
            ('mouse_scroll', {'clicks': -1}, desktop.scroll),
            ('type_text', {'text': '你好'}, desktop.type_text),
            ('key_press', {'combo': 'ctrl+c'}, desktop.key),
        ]
        for name, arguments, fn in cases:
            with self.subTest(name=name):
                fn.return_value = {'tool': name}
                result = handle({'method': 'tools/call', 'params': {'name': name, 'arguments': arguments}})
                self.assertEqual(result.get('structuredContent'), fn.return_value, result)
                fn.assert_called_once()
        desktop.wait_idle.assert_called_once_with(2)
        desktop.move.assert_called_once_with(12, -3)
