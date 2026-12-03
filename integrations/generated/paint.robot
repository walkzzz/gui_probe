*** Settings ***
Library    ../robot/GpProbeLibrary.py
Suite Teardown    Close App

*** Test Cases ***
主要控件都能定位
    Launch App    paint
    FOR    ${v}    IN    无标题 - 画图    文件    编辑    查看    保存    共享    撤消    重做    最近更新    登录    SettingsButton    OptionsButton    大小    不透明度    适应窗口大小    缩小    ZoomSliderControl    放大    最小化    关闭
        Skip If Missing    automation_id=${v}
        Locate Should Hit    automation_id=${v}
    END

paint click e14
    Launch App    paint
    Skip If Missing    automation_id=SettingsButton
    Locate Should Hit    automation_id=SettingsButton
    Capture Model
    Click Control    automation_id=SettingsButton
    Click Should Change Model

paint click e25
    Launch App    paint
    Skip If Missing    automation_id=OptionsButton
    Locate Should Hit    automation_id=OptionsButton
    Capture Model
    Click Control    automation_id=OptionsButton
    Click Should Change Model
