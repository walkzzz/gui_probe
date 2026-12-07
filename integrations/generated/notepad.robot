*** Settings ***
Library    ../robot/GpProbeLibrary.py
Suite Teardown    Close App

*** Test Cases ***
主要控件都能定位
    Launch App    notepad
    FOR    ${v}    IN    文本编辑器    gui-probe negative case. 已修改。    gui-probe negative case. 已修改。    AddButton    File    Edit    View    标题    列表    加粗(Ctrl+B)    斜体(Ctrl+I)    删除线(Ctrl+Shift+X)    链接(Ctrl+K)    表    清除格式设置(Ctrl+空格)    RewriteDropDownButton    FREButton    AvatarButton    SettingsButton
        Skip If Missing    automation_id=${v}
        Locate Should Hit    automation_id=${v}
    END

notepad text e2
    Launch App    notepad
    Skip If Missing    name=文本编辑器
    Locate Should Hit    name=文本编辑器
    Type Text    gp-notepad-e2

notepad click e9
    Launch App    notepad
    Skip If Missing    automation_id=AddButton
    Locate Should Hit    automation_id=AddButton
    Capture Model
    Click Control    automation_id=AddButton
    Click Should Change Model

notepad click e24
    Launch App    notepad
    Skip If Missing    automation_id=RewriteDropDownButton
    Locate Should Hit    automation_id=RewriteDropDownButton
    Capture Model
    Click Control    automation_id=RewriteDropDownButton
    Click Should Change Model
