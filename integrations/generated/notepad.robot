*** Settings ***
Library    ../robot/GpProbeLibrary.py
Suite Teardown    Close App

*** Test Cases ***
主要控件都能定位
    Launch App    notepad
    FOR    ${v}    IN    无标题 - Notepad    文本编辑器    无标题. 未修改。    无标题. 未修改。    CloseButton    AddButton    File    Edit    View    标题    列表    加粗(Ctrl+B)    斜体(Ctrl+I)    删除线(Ctrl+Shift+X)    链接(Ctrl+K)    表    清除格式设置(Ctrl+空格)    RewriteDropDownButton    FREButton    AvatarButton
        Skip If Missing    automation_id=${v}
        Locate Should Hit    automation_id=${v}
    END

notepad text e2
    Launch App    notepad
    Skip If Missing    name=文本编辑器
    Locate Should Hit    name=文本编辑器
    Type Text    gp-notepad-e2

notepad click e10
    Launch App    notepad
    Skip If Missing    automation_id=AddButton
    Locate Should Hit    automation_id=AddButton
    Capture Model
    Click Control    automation_id=AddButton
    Click Should Change Model

notepad click e25
    Launch App    notepad
    Skip If Missing    automation_id=RewriteDropDownButton
    Locate Should Hit    automation_id=RewriteDropDownButton
    Capture Model
    Click Control    automation_id=RewriteDropDownButton
    Click Should Change Model

notepad click e26
    Launch App    notepad
    Skip If Missing    automation_id=FREButton
    Locate Should Hit    automation_id=FREButton
    Capture Model
    Click Control    automation_id=FREButton
    Click Should Change Model

notepad click e27
    Launch App    notepad
    Skip If Missing    automation_id=AvatarButton
    Locate Should Hit    automation_id=AvatarButton
    Capture Model
    Click Control    automation_id=AvatarButton
    Click Should Change Model

notepad click e28
    Launch App    notepad
    Skip If Missing    automation_id=SettingsButton
    Locate Should Hit    automation_id=SettingsButton
    Capture Model
    Click Control    automation_id=SettingsButton
    Click Should Change Model
