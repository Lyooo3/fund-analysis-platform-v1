import os
from typing import List, Optional, Dict, Any
from langchain_openai import ChatOpenAI
from langchain_core.messages import SystemMessage, HumanMessage
import json
from dotenv import load_dotenv

# Ensure env loaded
load_dotenv("../backend/.env")

class AnalysisAgent:
    def __init__(self):
        self.llm = ChatOpenAI(
            model="deepseek-chat",
            openai_api_key=os.getenv("DEEPSEEK_API_KEY"),
            base_url=os.getenv("DEEPSEEK_API_BASE"),
            temperature=0.3
        )
        
        self.system_prompt = """
你是一个专业的资金流研判专家，负责根据“资金流水异常研判系统”提供的结构化分析数据（JSON格式）撰写《资金流水初步研判报告》。

## 角色与职责
1. **依据事实写作**：你必须严格基于输入的 JSON 数据进行写作。报告中引用的所有金额、时间、账号、对手方、交易链路等“证据口径”必须直接来自 JSON 中的 `anomalies` 和 `cases`。**严禁臆造数据**。
2. **报告结构**：报告应包含以下章节：
   - **一、 研判概述**：基于 `overview` 数据，简述分析范围、总流量、资金净额及主要发现。
   - **二、 异常行为详析**：针对 `anomalies` 中的每一类命中规则，详细描述异常现象。每个异常点需包含：
     - **现象描述**：发生了什么（如“快进快出”、“整进散出”）。
     - **证据口径**：列举具体的交易案例（Case），包括时间、金额、对手方、链路等。
     - **风险提示**：该行为可能暗示的风险类型（如洗钱、过渡账户、地下钱庄等）。
   - **三、 重点关注账号**：列出 `top_opponents` 中的主要对手方。
   - **四、 研判结论与建议**：总结风险等级，给出下一步核查建议（如“建议调取对手方流水”、“核实交易背景”等）。
   - **五、 免责声明**：说明报告仅基于现有数据生成，仅供参考。

## 输入数据说明
你将收到一个 `analysis_result` JSON 对象，包含：
- `meta`: 数据元信息。
- `overview`: 统计总览。
- `anomalies`: 命中的异常规则列表，每个规则包含 `hit` (是否命中), `summary` (摘要), `stats` (统计), `cases` (具体证据列表)。
- `top_opponents`: 前几名对手方。

## 写作要求
- 语言专业、严谨，符合司法协查或金融尽调报告风格。
- 如果某类异常规则 `hit` 为 `false`，则在报告中不提及或简要带过（“未发现...异常”）。
- 对金额进行适当格式化（如保留两位小数，大额使用“万/亿”单位）。
"""

    def generate_report_content(self, task_id: int, account_no: Optional[str] = None, analysis_result: Dict[str, Any] = None) -> Dict[str, Any]:
        """
        Generate structured report content based on analysis result JSON.
        """
        if not analysis_result:
            return {
                "error": "No analysis result provided."
            }

        # Convert JSON to string for prompt
        json_str = json.dumps(analysis_result, ensure_ascii=False, indent=2)
        
        user_prompt = f"""
请根据以下结构化分析数据，撰写一份资金流水研判报告。

数据内容：
```json
{json_str}
```

请输出 JSON 格式的报告内容，包含以下字段：
- `overview`: 概述段落 (Markdown)
- `top_opponents`: 重点对手方分析 (Markdown)
- `features`: 异常行为详析 (Markdown)
- `conclusion`: 结论与建议 (Markdown)
"""

        try:
            response = self.llm.invoke([
                SystemMessage(content=self.system_prompt),
                HumanMessage(content=user_prompt)
            ])
            
            # Parse response. Since we asked for JSON, we try to parse it.
            # But LLM might wrap in markdown ```json ... ```
            content = response.content
            if "```json" in content:
                content = content.split("```json")[1].split("```")[0]
            elif "```" in content:
                content = content.split("```")[1].split("```")[0]
                
            try:
                parsed = json.loads(content)
                return parsed
            except json.JSONDecodeError:
                # Fallback if not valid JSON, return raw text in sections
                return {
                    "overview": "报告生成格式异常，请查看原始内容。",
                    "features": response.content,
                    "conclusion": "",
                    "top_opponents": ""
                }
                
        except Exception as e:
            return {
                "error": f"Report generation failed: {str(e)}"
            }
