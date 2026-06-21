from __future__ import annotations

import html
import json
import zipfile
from datetime import datetime, timezone
from pathlib import Path


OUTPUT_PATH = Path("outputs") / "生产运作与控制教学实验平台_教师示范数据路线_修订版.docx"
VALIDATION_JSON = Path("data") / "teacher_route_validation_result.json"


def esc(value: object) -> str:
    return html.escape("" if value is None else str(value), quote=False)


def fmt(value: object, digits: int = 2) -> str:
    try:
        return f"{float(value):,.{digits}f}"
    except (TypeError, ValueError):
        return "-"


def paragraph(text: str = "", style: str = "BodyText") -> str:
    return (
        f'<w:p><w:pPr><w:pStyle w:val="{style}"/></w:pPr>'
        f"<w:r><w:t>{esc(text)}</w:t></w:r></w:p>"
    )


def page_break() -> str:
    return '<w:p><w:r><w:br w:type="page"/></w:r></w:p>'


def table(rows: list[list[str]], widths: list[int], header: bool = True) -> str:
    grid = "".join(f'<w:gridCol w:w="{width}"/>' for width in widths)
    body = [
        '<w:tbl>',
        '<w:tblPr>',
        '<w:tblStyle w:val="TableGrid"/>',
        '<w:tblW w:w="9360" w:type="dxa"/>',
        '<w:tblInd w:w="120" w:type="dxa"/>',
        '<w:tblBorders>',
        '<w:top w:val="single" w:sz="4" w:space="0" w:color="D0D7DE"/>',
        '<w:left w:val="single" w:sz="4" w:space="0" w:color="D0D7DE"/>',
        '<w:bottom w:val="single" w:sz="4" w:space="0" w:color="D0D7DE"/>',
        '<w:right w:val="single" w:sz="4" w:space="0" w:color="D0D7DE"/>',
        '<w:insideH w:val="single" w:sz="4" w:space="0" w:color="D0D7DE"/>',
        '<w:insideV w:val="single" w:sz="4" w:space="0" w:color="D0D7DE"/>',
        "</w:tblBorders>",
        '<w:tblCellMar><w:top w:w="90" w:type="dxa"/><w:left w:w="120" w:type="dxa"/><w:bottom w:w="90" w:type="dxa"/><w:right w:w="120" w:type="dxa"/></w:tblCellMar>',
        "</w:tblPr>",
        f"<w:tblGrid>{grid}</w:tblGrid>",
    ]
    for row_index, row in enumerate(rows):
        body.append("<w:tr>")
        for cell_index, cell in enumerate(row):
            fill = "E8EEF5" if header and row_index == 0 else "FFFFFF"
            bold_start = "<w:b/>" if header and row_index == 0 else ""
            body.append(
                "<w:tc>"
                f'<w:tcPr><w:tcW w:w="{widths[cell_index]}" w:type="dxa"/>'
                f'<w:shd w:fill="{fill}"/></w:tcPr>'
                '<w:p><w:pPr><w:spacing w:after="60" w:line="300" w:lineRule="auto"/></w:pPr>'
                f"<w:r><w:rPr>{bold_start}<w:rFonts w:eastAsia=\"Microsoft YaHei\" w:ascii=\"Calibri\"/><w:sz w:val=\"20\"/></w:rPr>"
                f"<w:t>{esc(cell)}</w:t></w:r></w:p>"
                "</w:tc>"
            )
        body.append("</w:tr>")
    body.append("</w:tbl>")
    body.append(paragraph(""))
    return "".join(body)


def callout(text: str) -> str:
    return (
        '<w:tbl><w:tblPr><w:tblW w:w="9360" w:type="dxa"/><w:tblInd w:w="120" w:type="dxa"/>'
        '<w:tblBorders><w:top w:val="single" w:sz="4" w:space="0" w:color="BBD7FF"/>'
        '<w:left w:val="single" w:sz="8" w:space="0" w:color="2E74B5"/>'
        '<w:bottom w:val="single" w:sz="4" w:space="0" w:color="BBD7FF"/>'
        '<w:right w:val="single" w:sz="4" w:space="0" w:color="BBD7FF"/></w:tblBorders>'
        '<w:tblCellMar><w:top w:w="120" w:type="dxa"/><w:left w:w="180" w:type="dxa"/><w:bottom w:w="120" w:type="dxa"/><w:right w:w="180" w:type="dxa"/></w:tblCellMar></w:tblPr>'
        '<w:tblGrid><w:gridCol w:w="9360"/></w:tblGrid><w:tr><w:tc>'
        '<w:tcPr><w:tcW w:w="9360" w:type="dxa"/><w:shd w:fill="F4F8FF"/></w:tcPr>'
        f'<w:p><w:r><w:rPr><w:rFonts w:eastAsia="Microsoft YaHei" w:ascii="Calibri"/><w:sz w:val="22"/></w:rPr><w:t>{esc(text)}</w:t></w:r></w:p>'
        "</w:tc></w:tr></w:tbl>"
        + paragraph("")
    )


def build_document_xml(data: dict[str, object]) -> str:
    forecast = data["forecast_runs"]
    production = data["production"]
    material = data["material_rm002"]
    capacity_adjustment = data["capacity_selected_adjustment"]
    capacity_rows = data["capacity_rows"]
    bottleneck = capacity_rows[0] if capacity_rows else {}
    inventory = data["inventory"]
    progress = data["progress"]
    module_states = data["module_states"]
    risks = data["decision_risks"]

    parts: list[str] = [
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>',
        '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">',
        "<w:body>",
        paragraph("生产运作与控制教学实验平台", "Title"),
        paragraph("教师示范数据路线：USB桌面小风扇完整无严重冲突案例", "Subtitle"),
        callout(
            "用途：本路线供教师课堂演示或发给学生作为标准参考。按本文选择和填写，可以完成从案例概览到实验报告的完整流程；系统验证结果显示严重冲突为0，报告完成度100%。"
        ),
        paragraph("一、路线结论", "Heading1"),
        table(
            [
                ["项目", "确定选择"],
                ["案例模板", "USB桌面小风扇生产案例"],
                ["市场情景", "平稳"],
                ["供应情景", "正常"],
                ["产能情景", "正常"],
                ["管理目标", "均衡方案"],
                ["正式预测", f"一次指数平滑，预测值 {fmt(forecast['selected']['adopted_forecast_value'])} 台"],
                ["正式生产计划", f"满足目标库存，计划生产 {fmt(production['total_plan_qty'])} 台，缺货 {fmt(production['shortage_qty'])} 台"],
                ["关键物料", f"RM002 直流电机，净需求 {fmt(material['net_requirement'], 0)} 件"],
                ["产能调整", f"检测中心增加2小时加班，调整后负荷率 {fmt(capacity_adjustment['adjusted_load_rate'])}%"],
                ["库存策略", f"EOQ向下包装方案，订购 {fmt(inventory['selected_order_qty'], 0)} 件，覆盖净需求"],
                ["综合决策结果", "严重冲突 0；可完成综合决策和实验报告"],
            ],
            [2500, 6860],
        ),
        paragraph("二、课前准备", "Heading1"),
        table(
            [
                ["动作", "说明"],
                ["启动系统", "双击 run_app.bat，或在项目目录执行 streamlit run app.py。"],
                ["重置数据（可选）", "如需从干净数据库开始，可执行 reset_database.bat。注意：重置会清空已有实验数据。"],
                ["课堂建议", "先由教师按本路线演示一遍，再让学生复制方案，改变预测方法、产能调整或库存策略进行对比。"],
            ],
            [2200, 7160],
        ),
        paragraph("三、逐步操作路线", "Heading1"),
        paragraph("步骤1：开始新实验", "Heading2"),
        table(
            [
                ["页面/控件", "填写或选择"],
                ["左侧导航", "实验管理 -> 开始新实验"],
                ["案例卡片", "选择“USB桌面小风扇生产案例”，点击“使用此案例”或进入创建表单。"],
                ["方案名称", "教师示范路线-无严重冲突"],
                ["实验目的", "演示预测、计划、物料、产能、库存、综合决策与报告的完整闭环。"],
                ["方案类型", "基准方案"],
                ["分析周期", "12"],
                ["市场情景", "平稳"],
                ["供应情景", "正常"],
                ["产能情景", "正常"],
                ["管理目标", "均衡方案"],
                ["备注", "课堂演示用。"],
                ["提交", "点击“创建实验方案”。系统会跳转到案例概览。"],
            ],
            [2600, 6760],
        ),
        paragraph("步骤2：案例概览", "Heading2"),
        table(
            [
                ["操作", "课堂讲解重点"],
                ["查看产品介绍", "说明USB桌面小风扇由主体、电气、包装等部分组成。"],
                ["查看BOM树", "强调BOM回答“需要什么物料、每台用多少”。"],
                ["查看生产流程", "强调工艺路线回答“经过什么工序、占用哪个工作中心”。"],
                ["查看历史需求", "指出需求有季节性峰值，预测会影响后续生产和采购。"],
                ["进入下一步", "点击“开始需求预测”。"],
            ],
            [2600, 6760],
        ),
        paragraph("步骤3：需求预测", "Heading2"),
        table(
            [
                ["标签页", "具体操作"],
                ["历史数据", "查看12期需求折线图；学生数据观察填写：需求在6-8月达到高峰，后续回落，整体存在季节波动。"],
                ["预测方法-简单移动平均", f"选择窗口=3，点击“运行并加入方法对比”。验证值：下一期预测 {fmt(forecast['simple_moving_average_w3']['forecast_value'])}，MAD {fmt(forecast['simple_moving_average_w3']['mad'])}，MSE {fmt(forecast['simple_moving_average_w3']['mse'])}，MAPE {fmt(forecast['simple_moving_average_w3']['mape'])}%。"],
                ["预测方法-一次指数平滑", f"选择alpha=0.30，点击“运行并加入方法对比”。验证值：下一期预测 {fmt(forecast['exponential_alpha_0_3']['forecast_value'])}，MAD {fmt(forecast['exponential_alpha_0_3']['mad'])}，MSE {fmt(forecast['exponential_alpha_0_3']['mse'])}，MAPE {fmt(forecast['exponential_alpha_0_3']['mape'])}%。"],
                ["方法对比", "只勾选上述两种方法进行图表对比。提醒学生：误差最低不一定是唯一正确选择。"],
                ["预测决策-选择正式运行", "选择“一次指数平滑”那条运行记录。"],
                ["正式采用预测值", f"使用模型预测值，不做人工调整：{fmt(forecast['selected']['adopted_forecast_value'])}。"],
                ["选择理由", "选择一次指数平滑作为正式预测。该方法保留近期需求变化的影响，误差指标优于3期简单移动平均，也能让生产计划中的正常能力与加班能力差异更明显。"],
                ["方法局限", "指数平滑对alpha较敏感，且没有显式建模季节性；若需求突然促销或回落，仍可能出现预测偏差。"],
                ["提交", "点击“正式提交预测并进入生产计划”。"],
            ],
            [2600, 6760],
        ),
        paragraph("步骤4：生产计划", "Heading2"),
        table(
            [
                ["位置", "具体选择或填写"],
                ["顶部预测来源", f"确认正式预测值为{fmt(forecast['selected']['adopted_forecast_value'])}台。"],
                ["预设方案", "选择“满足目标库存”。"],
                ["关键结果", f"正常生产 {fmt(production['regular_qty'])} 台；加班生产 {fmt(production['overtime_qty'])} 台；计划总产量 {fmt(production['total_plan_qty'])} 台；可供数量 {fmt(production['available_qty'])} 台；期末库存 {fmt(production['ending_inventory'])} 台；缺货 {fmt(production['shortage_qty'])} 台；总成本 {fmt(production['total_cost'])} 元。"],
                ["允许缺货", "不要勾选。"],
                ["选择理由", "选择满足目标库存方案。该方案在不产生缺货的情况下达到目标期末库存，并使用少量加班补足正常能力缺口，适合展示能力约束下的计划权衡。"],
                ["主要风险", "填写：主要风险是预测值偏低时可能压缩安全余量，需要关注关键物料和检测中心负荷。"],
                ["提交", "点击“正式提交生产计划并进入物料需求”。"],
            ],
            [2600, 6760],
        ),
        page_break(),
        paragraph("步骤5：物料需求", "Heading2"),
        table(
            [
                ["标签页", "具体操作"],
                ["BOM结构", "查看树形结构和BOM表格。课堂强调：半成品保留在BOM和毛需求中，但净需求默认关注外购基础物料和包装材料。"],
                ["毛需求计算", "查看调整后毛需求柱形图，说明损耗率会放大采购物料需求。"],
                ["净需求计算", f"选择RM002直流电机查看完整计算过程。验证结果：净需求 {fmt(material['net_requirement'], 0)} 件，状态为{material['material_status']}。"],
                ["敏感性分析", f"选择RM002直流电机。可将模拟损耗率设为0.025，安全库存50，在途100，模拟生产数量{fmt(production['total_plan_qty'])}，点击“运行敏感性分析”。该模拟不会覆盖正式值。"],
                ["关键库存分析物料", "选择RM002 直流电机。"],
                ["毛需求与净需求差异", "毛需求由生产数量和BOM最终单台用量决定；净需求在毛需求基础上考虑损耗、现有库存、在途数量和安全库存，因此通常小于或不同于毛需求。"],
                ["关键物料原因", "直流电机是关键采购物料，有5天采购提前期、2%损耗率和包装批量约束，若补货不足会直接影响成品装配。"],
                ["提交", "点击“正式提交物料需求并进入产能分析”。注意：物料状态可能显示“已完成（有风险）”，这是教学风险，不是严重冲突。"],
            ],
            [2600, 6760],
        ),
        paragraph("步骤6：产能分析", "Heading2"),
        table(
            [
                ["标签页", "具体操作"],
                ["工艺路线", "查看部件装配、整机装配、性能检测、产品包装。讲清BOM和工艺路线的区别。"],
                ["能力需求", "查看各工作中心需求工时。"],
                ["负荷分析", f"确认瓶颈为{bottleneck.get('center_code', 'WC02')}{bottleneck.get('center_name', '检测中心')}，原负荷率{fmt(bottleneck.get('load_rate'))}%，状态为{bottleneck.get('load_status', '接近满负荷')}。"],
                ["完整计算过程", "选择检测中心查看计算过程。"],
                ["调整方案", f"选择“增加2小时加班”。调整后有效能力 {fmt(capacity_adjustment['adjusted_capacity'])} 小时，调整后负荷率 {fmt(capacity_adjustment['adjusted_load_rate'])}%，调整成本 {fmt(capacity_adjustment['adjustment_cost'])} 元，可行。"],
                ["理由", "检测中心负荷最高，是当前瓶颈。选择增加2小时加班后，负荷率降到100%以下，能保留一定交付保障。"],
                ["风险", "加班会增加成本，也可能带来人员疲劳和检测质量波动，需要后续跟踪。"],
                ["提交", "点击“正式提交产能分析并进入库存策略”。"],
            ],
            [2600, 6760],
        ),
        paragraph("步骤7：库存策略", "Heading2"),
        table(
            [
                ["标签页", "具体操作"],
                ["关键物料", f"选择RM002直流电机，确认本期净需求{fmt(material['net_requirement'], 0)}件，包装数量20。"],
                ["EOQ分析", "参数保持默认：年需求量7200，单次订货成本100，单位年持有成本8，年工作日300。验证理论EOQ为424.26。"],
                ["安全库存", "服务水平选择95%。验证安全库存为15件。"],
                ["订货点", "查看订货点。验证订货点为135件。讲清EOQ决定“订多少”，订货点决定“什么时候订”。"],
                ["补货方案", f"选择“EOQ向下包装方案”，正式订购量 {fmt(inventory['selected_order_qty'], 0)} 件。该数量覆盖RM002净需求293件，且接近理论EOQ。"],
                ["学生分析", "填写：EOQ考虑全年订货成本与持有成本的平衡，本期净需求只反映当前生产计划缺口，因此二者不一定相等。选择EOQ向下包装方案，既覆盖本期净需求，又接近理论EOQ。服务水平提高会增加安全库存，提前期变长会提高订货点。"],
                ["主要风险", "主要风险是后续需求若继续上升，420件订购量可能很快被消耗；同时需要关注供应提前期波动。"],
                ["提交", "点击“正式提交库存策略并进入综合决策”。"],
            ],
            [2600, 6760],
        ),
        page_break(),
        paragraph("步骤8：综合决策", "Heading2"),
        table(
            [
                ["字段", "填写内容"],
                ["检查冲突列表", "应为空；如果出现采购量不足，返回库存策略确认正式订购量是否低于293件。"],
                ["最终方案概述", "本方案采用一次指数平滑预测，以满足目标库存的生产计划为基础，完成关键物料直流电机补货，并通过检测中心2小时加班消除产能超载。整体上优先保证交付，同时控制库存和加班成本。"],
                ["选择理由", "选择该组合是因为它没有缺货、关键物料补货覆盖净需求、产能调整后负荷率低于100%，适合展示预测、计划、物料、产能和库存之间的联动关系。"],
                ["主要风险1", "需求预测存在滞后风险"],
                ["主要风险2", "直流电机供应提前期波动风险"],
                ["主要风险3", "检测中心短期加班带来质量管理风险"],
                ["改进方向", "后续可比较简单移动平均或线性趋势预测，观察预测值变化如何传导到生产量、物料净需求、产能负荷和库存策略。"],
                ["提交", "点击“正式提交综合决策并进入实验报告”。"],
            ],
            [2600, 6760],
        ),
        paragraph("步骤9：实验报告", "Heading2"),
        table(
            [
                ["章节", "建议填写内容"],
                ["实验目的", "通过本案例理解需求预测、生产计划、BOM展开、产能负荷和库存策略之间的因果关系。"],
                ["案例背景", "USB桌面小风扇需求有季节波动，电机等关键物料存在提前期，检测中心可能成为短期瓶颈。"],
                ["需求预测分析", "本路线先运行两种预测方法，再选择一次指数平滑作为正式预测，便于课堂解释误差指标、参数影响和方法局限。"],
                ["生产计划分析", "生产计划选择满足目标库存方案，目标是在不缺货的前提下使用少量加班补足目标库存。"],
                ["物料需求分析", "物料需求展示了毛需求、损耗后毛需求和净需求的差异，关键物料选择直流电机。"],
                ["产能负荷分析", "产能分析显示检测中心负荷最高，增加2小时加班后能够避免严重产能冲突。"],
                ["库存策略分析", "库存策略选择EOQ向下包装方案，订购量覆盖本期净需求，并接近理论EOQ。"],
                ["综合方案评价", "综合结果没有严重冲突，仍需关注指数平滑参数、供应提前期和检测中心加班风险。"],
                ["实验结论", "该路线可作为课堂基准方案，用于说明各模块如何层层传导并形成综合权衡。"],
                ["提交与导出", "保存报告章节，点击完成报告；再下载Excel数据和HTML报告。"],
            ],
            [2200, 7160],
        ),
        paragraph("四、验证结果", "Heading1"),
        table(
            [
                ["检查项", "验证值"],
                ["严重冲突数量", str(len(data["decision_conflicts"]))],
                ["剩余风险", "；".join(risks) if risks else "无"],
                ["实验进度", f"{progress['completed_count']}/{progress['total_count']}，完成率 {float(progress['percent']) * 100:.1f}%"],
                ["报告完成度", "100%"],
                ["模块状态", "；".join(f"{key}:{value}" for key, value in module_states.items())],
            ],
            [2500, 6860],
        ),
        paragraph("五、课堂延展建议", "Heading1"),
        table(
            [
                ["延展方向", "建议"],
                ["预测方法对比", "让一组学生改选简单移动平均，观察预测值从531.35降至483.33后，下游生产量、物料需求和产能负荷如何变化。"],
                ["库存策略对比", "让学生比较净需求方案、EOQ向下包装、EOQ向上包装，讨论成本、库存占用和缺料风险。"],
                ["产能策略对比", "让学生比较“不调整”和“增加2小时加班”，讨论为什么92.59%虽然未超载，但仍可能需要管理余量。"],
                ["管理目标变化", "复制方案后改成稳交付、低成本或低库存，比较报告里的风险和结论是否发生变化。"],
            ],
            [2500, 6860],
        ),
        '<w:sectPr><w:pgSz w:w="12240" w:h="15840"/><w:pgMar w:top="1440" w:right="1440" w:bottom="1440" w:left="1440" w:header="708" w:footer="708" w:gutter="0"/></w:sectPr>',
        "</w:body></w:document>",
    ]
    return "".join(parts)


def build_styles_xml() -> str:
    return """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:styles xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
  <w:docDefaults><w:rPrDefault><w:rPr><w:rFonts w:ascii="Calibri" w:eastAsia="Microsoft YaHei"/><w:sz w:val="22"/></w:rPr></w:rPrDefault></w:docDefaults>
  <w:style w:type="paragraph" w:default="1" w:styleId="BodyText"><w:name w:val="Body Text"/><w:pPr><w:spacing w:after="120" w:line="300" w:lineRule="auto"/></w:pPr><w:rPr><w:rFonts w:ascii="Calibri" w:eastAsia="Microsoft YaHei"/><w:sz w:val="22"/></w:rPr></w:style>
  <w:style w:type="paragraph" w:styleId="Title"><w:name w:val="Title"/><w:pPr><w:spacing w:after="120"/></w:pPr><w:rPr><w:rFonts w:ascii="Calibri" w:eastAsia="Microsoft YaHei"/><w:b/><w:color w:val="0B2545"/><w:sz w:val="40"/></w:rPr></w:style>
  <w:style w:type="paragraph" w:styleId="Subtitle"><w:name w:val="Subtitle"/><w:pPr><w:spacing w:after="240"/></w:pPr><w:rPr><w:rFonts w:ascii="Calibri" w:eastAsia="Microsoft YaHei"/><w:color w:val="555555"/><w:sz w:val="24"/></w:rPr></w:style>
  <w:style w:type="paragraph" w:styleId="Heading1"><w:name w:val="heading 1"/><w:basedOn w:val="BodyText"/><w:next w:val="BodyText"/><w:pPr><w:keepNext/><w:spacing w:before="360" w:after="200"/></w:pPr><w:rPr><w:rFonts w:ascii="Calibri" w:eastAsia="Microsoft YaHei"/><w:b/><w:color w:val="2E74B5"/><w:sz w:val="32"/></w:rPr></w:style>
  <w:style w:type="paragraph" w:styleId="Heading2"><w:name w:val="heading 2"/><w:basedOn w:val="BodyText"/><w:next w:val="BodyText"/><w:pPr><w:keepNext/><w:spacing w:before="280" w:after="140"/></w:pPr><w:rPr><w:rFonts w:ascii="Calibri" w:eastAsia="Microsoft YaHei"/><w:b/><w:color w:val="2E74B5"/><w:sz w:val="26"/></w:rPr></w:style>
</w:styles>"""


def write_docx(path: Path, document_xml: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    now = datetime.now(timezone.utc).isoformat()
    content_types = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
  <Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
  <Default Extension="xml" ContentType="application/xml"/>
  <Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>
  <Override PartName="/word/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.styles+xml"/>
  <Override PartName="/word/settings.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.settings+xml"/>
  <Override PartName="/docProps/core.xml" ContentType="application/vnd.openxmlformats-package.core-properties+xml"/>
  <Override PartName="/docProps/app.xml" ContentType="application/vnd.openxmlformats-officedocument.extended-properties+xml"/>
</Types>"""
    rels = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
  <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>
  <Relationship Id="rId2" Type="http://schemas.openxmlformats.org/package/2006/relationships/metadata/core-properties" Target="docProps/core.xml"/>
  <Relationship Id="rId3" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/extended-properties" Target="docProps/app.xml"/>
</Relationships>"""
    doc_rels = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
  <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>
  <Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/settings" Target="settings.xml"/>
</Relationships>"""
    settings = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:settings xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:zoom w:percent="100"/></w:settings>"""
    core = f"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties" xmlns:dc="http://purl.org/dc/elements/1.1/" xmlns:dcterms="http://purl.org/dc/terms/" xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">
  <dc:title>生产运作与控制教学实验平台教师示范数据路线</dc:title>
  <dc:creator>Codex</dc:creator>
  <cp:lastModifiedBy>Codex</cp:lastModifiedBy>
  <dcterms:created xsi:type="dcterms:W3CDTF">{now}</dcterms:created>
  <dcterms:modified xsi:type="dcterms:W3CDTF">{now}</dcterms:modified>
</cp:coreProperties>"""
    app = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Properties xmlns="http://schemas.openxmlformats.org/officeDocument/2006/extended-properties" xmlns:vt="http://schemas.openxmlformats.org/officeDocument/2006/docPropsVTypes"><Application>Codex</Application></Properties>"""
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as docx:
        docx.writestr("[Content_Types].xml", content_types)
        docx.writestr("_rels/.rels", rels)
        docx.writestr("word/_rels/document.xml.rels", doc_rels)
        docx.writestr("word/document.xml", document_xml)
        docx.writestr("word/styles.xml", build_styles_xml())
        docx.writestr("word/settings.xml", settings)
        docx.writestr("docProps/core.xml", core)
        docx.writestr("docProps/app.xml", app)


def main() -> None:
    data = json.loads(VALIDATION_JSON.read_text(encoding="utf-8"))
    write_docx(OUTPUT_PATH, build_document_xml(data))
    print(OUTPUT_PATH.resolve())


if __name__ == "__main__":
    main()
