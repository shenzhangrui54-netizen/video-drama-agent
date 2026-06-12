# 🎬 多Agent协作视频短剧生成系统

输入一段文本 → 7个专业AI Agent协作 → 输出完整短视频短剧。

## 🏗️ 架构

```
用户输入
  │
  ▼
┌─────────────────────────────────────────────┐
│           Orchestrator (LangGraph)           │
│       Pipeline + 条件回环 + Checkpoint       │
└─────────────────────────────────────────────┘
  │
  ▼
编剧Agent → 视觉Agent → 提示工程Agent → 视频生成Agent
                                            │
                                    审核Agent (质量门)
                                       ✅ / ❌
                                        │
                                    音频Agent
                                        │
                                    合成Agent → 输出视频
```

### 7个专业Agent

| Agent | 职责 | 输入 | 输出 |
|-------|------|------|------|
| 📝 **编剧** | 拆分为分镜脚本 | 用户文本 | ScriptBreakdown (场景/对话/镜头) |
| 🎨 **视觉设计** | 设计视觉风格/构图/色调 | 分镜脚本 | VisualDesign (角色一致性管理) |
| 🔧 **提示工程** | 转换为API最优prompt | 脚本+视觉 | GenerationPrompts (英文prompt) |
| 🎬 **视频生成** | 调用API/并发/重试 | Prompts | GeneratedAssets (视频文件) |
| 🔍 **审核** | 质量审查/通过或回退 | 全部资产 | ReviewResult (评分/问题) |
| 🎵 **音频** | TTS配音/BGM/音效 | 脚本+视频 | AudioAssets |
| 🎞️ **合成** | 拼接/字幕/转场/输出 | 全部资产 | 最终视频文件 |

## 🚀 快速开始

### 1. 安装依赖

```bash
cd video-drama-agent
pip install -r requirements.txt
```

还需要安装 FFmpeg:
```bash
# Windows (scoop)
scoop install ffmpeg

# Mac
brew install ffmpeg

# Ubuntu
sudo apt install ffmpeg
```

### 2. 配置API密钥

```bash
cp .env.example .env
# 编辑 .env 填入你的 LLM API Key
```

### 3. 运行

**Gradio Web UI (推荐)**:
```bash
python app.py
# 打开 http://localhost:7860
```

**命令行模式**:
```python
import asyncio
from src.agents import *
from src.graph.orchestrator import DramaOrchestrator

async def main():
    orchestrator = DramaOrchestrator(
        ScriptAgent(), VisualDesignAgent(), PromptEngineeringAgent(),
        VideoGenerationAgent(), ReviewAgent(), AudioAgent(), AssemblyAgent(),
    )
    state = await orchestrator.generate("一个穿越到古代的都市白领...")
    print(f"视频: {state.output_video_path}")

asyncio.run(main())
```

### 4. 运行测试

```bash
pytest tests/ -v
```

## ⚙️ 配置说明

| 环境变量 | 说明 | 默认值 |
|----------|------|--------|
| `LLM_PROVIDER` | LLM提供商 (anthropic/openai) | anthropic |
| `LLM_MODEL` | 模型名称 | claude-sonnet-4-6 |
| `ANTHROPIC_API_KEY` | Anthropic API密钥 | (必填) |
| `DEFAULT_VIDEO_API` | 视频API (mock/kling/runway/pika) | mock |

**Mock模式**: `DEFAULT_VIDEO_API=mock` 时生成彩色占位视频，不花钱，适合测试。

## 📂 项目结构

```
video-drama-agent/
├── src/
│   ├── agents/           # 7个专业Agent
│   ├── graph/            # LangGraph编排
│   ├── schemas/          # Pydantic数据模型
│   ├── api_clients/      # 视频API客户端
│   ├── utils/            # LLM/TTS/视频工具
│   └── config.py         # 全局配置
├── tests/                # 测试
├── output/               # 生成输出
│   ├── audio/
│   └── final/
├── app.py                # Gradio UI
├── requirements.txt
└── .env.example
```

## 💰 成本估算

| 模式 | 每条短剧成本 |
|------|-------------|
| Mock (测试) | $0 |
| 可灵API | ~$0.5-2.0 |
| Runway Gen-3 | ~$1.0-5.0 |
| LLM (Claude) | ~$0.01-0.05 |

## 🔮 后续扩展方向

- [ ] 可灵/Runway/Pika API 真实对接
- [ ] 角色一致性模型（IP-Adapter/InstantID）
- [ ] 分镜预览图生成（先生成静态图确认，再生成视频）
- [ ] 多语言支持
- [ ] WebSocket 实时进度推送
- [ ] 视频模板/预设风格
