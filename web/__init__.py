"""web —— 本地 Web 工作台与三模式（CLI / GUI / Web）嵌合层。  / web — the local Web workbench and the three-mode (CLI / GUI / Web) integration layer.  / web — the local Web workbench and the three-mode (CLI / GUI / Web) integration layer.

核心是 :mod:`web.service`：一整组纯 Python 门面函数，CLI、GUI、Web 都调它，  / the core is :mod:`web.service`: one set of pure-Python facade functions called by CLI, GUI, and Web alike,  / the core is :mod:`web.service`: one set of pure-Python facade functions called by CLI, GUI, and Web alike,
所以三种模式共用完全相同的转换 / 预览 / 导出逻辑，不会各写一套走偏。  / so all three modes share exactly the same convert/preview/export logic — no diverging copies.  / so all three modes share exactly the same convert/preview/export logic — no diverging copies.

运行：python -m jsontool web --port 8050  / Run: python -m jsontool web --port 8050  / Run: python -m jsontool web --port 8050
"""
from . import service

__all__ = ["service"]
