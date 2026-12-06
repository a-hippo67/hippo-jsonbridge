"""qtgui —— PySide6 图形化 view/edit/transform 工作台 + 文档/图片/3D/HTML 工具。  / qtgui — PySide6 graphical view/edit/transform workbench + document/image/3D/HTML tools.  / qtgui — PySide6 graphical view/edit/transform workbench + document/image/3D/HTML tools.

分层：  / Layers:  / Layers:
  tools.py  纯能力层（无 Qt 依赖，可无头单测）  / tools.py  pure capability layer (no Qt dependency, headless-testable)  / tools.py  pure capability layer (no Qt dependency, headless-testable)
  app.py    PySide6 多标签主界面（薄封装，只负责交互与展示）  / app.py    PySide6 multi-tab main window (thin shell, interaction & display only)  / app.py    PySide6 multi-tab main window (thin shell, interaction & display only)

启动：python -m jsontool qt   或   python -m qtgui  / Start: python -m jsontool qt   or   python -m qtgui  / Start: python -m jsontool qt   or   python -m qtgui
"""
