*** Settings ***
Library    GpProbeLibrary.py
Suite Teardown    Close App

*** Test Cases ***
记事本 探针与截图一致
    Launch App    notepad
    Control Count Should Be At Least    8
    Locate Should Hit    control_type=Document
    Window Shot Should Match

记事本 菜单可点且引起结构变化
    Launch App    notepad
    Capture Model
    Click Control    name=文件
    Click Should Change Model

画图 探针与截图一致
    [Tags]    paint
    Launch App    paint
    Locate Should Hit    automation_id=image
    Window Shot Should Match

画图 工具栏选项弹出浮层
    [Tags]    paint
    Launch App    paint
    Capture Model
    Click Control    automation_id=OptionsButton
    Click Should Change Model
