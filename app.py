"""Gradio Web UI for the Multi-Agent Video Drama Generator."""

# -- Windows encoding fix: must run BEFORE any print/emoji --
import sys as _sys
if hasattr(_sys.stdout, 'reconfigure'):
    _sys.stdout.reconfigure(encoding='utf-8', errors='replace')
if hasattr(_sys.stderr, 'reconfigure'):
    _sys.stderr.reconfigure(encoding='utf-8', errors='replace')

# -- Windows proxy fix: must run BEFORE gradio import --
import os as _os
_os.environ.setdefault('HTTP_PROXY', '')
_os.environ.setdefault('HTTPS_PROXY', '')
_os.environ.setdefault('NO_PROXY', '*')
_os.environ.setdefault('GRADIO_ANALYTICS_ENABLED', 'False')
_os.environ.setdefault('HF_HUB_DISABLE_TELEMETRY', '1')
_os.environ.setdefault('HF_HUB_OFFLINE', '1')
import urllib.request as _ur
_ur.getproxies = lambda: {}
# -----------------------------------------------------

import gradio as gr
from pathlib import Path

from src.agents import (
    ScriptAgent,
    VisualDesignAgent,
    PromptEngineeringAgent,
    VideoGenerationAgent,
    ReviewAgent,
    AudioAgent,
    AssemblyAgent,
)
from src.graph.orchestrator import DramaOrchestrator
from src.api_clients.kling import KlingVideoClient
from src.api_clients.mock import MockVideoClient
from src.config import KLING_ACCESS_KEY, KLING_SECRET_KEY, KLING_MODEL, KLING_MODE


# Initialize agents (singletons, reused across requests)
script_agent = ScriptAgent()
visual_agent = VisualDesignAgent()
prompt_agent = PromptEngineeringAgent()

# Video gen agent — pick client based on DEFAULT_API config
from src.config import DEFAULT_API
if DEFAULT_API == "kling" and KLING_ACCESS_KEY and KLING_SECRET_KEY:
    video_gen_agent = VideoGenerationAgent(api_client=KlingVideoClient(
        access_key=KLING_ACCESS_KEY,
        secret_key=KLING_SECRET_KEY,
        model=KLING_MODEL,
        mode=KLING_MODE,
    ))
else:
    video_gen_agent = VideoGenerationAgent()

review_agent = ReviewAgent()
audio_agent = AudioAgent()
assembly_agent = AssemblyAgent()

orchestrator = DramaOrchestrator(
    script_agent=script_agent,
    visual_agent=visual_agent,
    prompt_agent=prompt_agent,
    video_gen_agent=video_gen_agent,
    review_agent=review_agent,
    audio_agent=audio_agent,
    assembly_agent=assembly_agent,
)


async def generate_drama(user_input: str, api_choice: str, aspect_ratio: str):
    """Main generation function — called by Gradio on button click.

    Returns: (summary_markdown, log_text, video_path_or_None)

    Each yield updates the UI progressively:
    - First yield: initial status (summary, log, None)
    - Final yield: final result (summary, full_log, video_path)
    """
    if not user_input.strip():
        yield "### ⚠️ 请先输入故事内容", "等待输入...", None
        return

    # Update video API client
    if api_choice == "kling" and isinstance(video_gen_agent.api_client, MockVideoClient):
        video_gen_agent.api_client = KlingVideoClient(
            access_key=KLING_ACCESS_KEY,
            secret_key=KLING_SECRET_KEY,
            model=KLING_MODEL,
            mode=KLING_MODE,
        )
    elif api_choice == "mock" and isinstance(video_gen_agent.api_client, KlingVideoClient):
        video_gen_agent.api_client = MockVideoClient()

    # Update prompt agent's API target
    if api_choice != "mock":
        prompt_agent.api_provider = api_choice

    yield "### ⏳ 正在生成中...\n> 7个Agent协作中，请耐心等待", "🚀 启动...", None

    # Run the full pipeline
    state = await orchestrator.generate(user_input)

    # Build log
    log_text = "\n".join(state.execution_log)

    # Build summary
    if state.script:
        scenes_table = "\n".join(
            f"| {s.scene_id} | {s.location} | {s.duration_sec}s | {s.emotion_tone} | {s.camera_direction} |"
            for s in state.script.scenes
        )
        summary = f"""## 📺 {state.script.title}

**类型**: {state.script.genre}
**梗概**: {state.script.logline}
**预估时长**: {state.script.duration_sec}s | **场景数**: {len(state.script.scenes)}
**状态**: {'✅ 完成' if state.output_video_path else '❌ 失败'}
**总成本**: ${state.total_cost:.4f}

### 📋 分镜表
| # | 地点 | 时长 | 情绪 | 镜头 |
|---|------|------|------|------|
{scenes_table}
"""
    else:
        summary = f"## ❌ 生成失败\n\n{state.error_message}"

    # Video output — only if file exists
    video_path = state.output_video_path if (
        state.output_video_path and Path(state.output_video_path).exists()
    ) else None

    yield summary, log_text, video_path


# Build Gradio UI
with gr.Blocks(
    title="🎬 多Agent视频短剧生成器",
    theme=gr.themes.Soft(),
    css="""
    .log-box textarea { font-family: 'Cascadia Code', 'Fira Code', monospace !important; font-size: 11px !important; }
    """,
) as demo:
    gr.Markdown("""
    # 🎬 多Agent协作视频短剧生成器

    输入一段故事/情节描述，**7个专业AI Agent** 将协作生成完整短视频短剧。

    > 🤖 **协作流程**: 编剧 → 视觉设计 → 提示工程 → 视频生成 → 审核 → 音频 → 合成
    """)

    with gr.Row():
        with gr.Column(scale=1):
            input_text = gr.Textbox(
                label="📝 输入你的故事",
                placeholder="例如：一个穿越到古代的程序员，用代码思维破解了宫斗迷局...",
                lines=8,
            )
            with gr.Row():
                generate_btn = gr.Button(
                    "🎬 生成短剧",
                    variant="primary",
                    size="lg",
                )
                clear_btn = gr.Button("🗑️ 清空", size="lg")

            with gr.Accordion("⚙️ 高级设置", open=False):
                api_choice = gr.Dropdown(
                    choices=["mock", "kling", "runway", "pika"],
                    value="mock",
                    label="视频生成API",
                    info="mock=测试模式(不花钱), kling/runway/pika=需配置API密钥",
                )
                aspect_ratio = gr.Radio(
                    choices=["9:16", "16:9"],
                    value="9:16",
                    label="画幅比",
                    info="竖屏9:16适合抖音，横屏16:9适合B站/YouTube",
                )

            summary_md = gr.Markdown("### 📌 等待输入...")

        with gr.Column(scale=2):
            video_output = gr.Video(
                label="🎞️ 生成的视频",
                height=500,
                autoplay=True,
            )
            log_output = gr.Textbox(
                label="📋 多Agent执行日志",
                lines=22,
                interactive=False,
                elem_classes=["log-box"],
            )

    # Example prompts
    gr.Markdown("""
    ---
    ### 💡 试试这些例子（点击复制）:
    """)

    with gr.Row():
        ex1 = gr.Button("🏢 都市逆袭：被开除员工获预知能力", size="sm")
        ex2 = gr.Button("🔍 悬疑反转：深夜便利店诡异事件", size="sm")
        ex3 = gr.Button("💕 穿越甜宠：程序员变冷宫弃妃", size="sm")

    def set_example(text):
        return text

    ex1.click(
        set_example,
        inputs=[gr.State("一个被公司开除的普通员工，意外获得预知未来5分钟的能力，在第二天面试中逆袭成为CEO")],
        outputs=[input_text],
    )
    ex2.click(
        set_example,
        inputs=[gr.State("深夜便利店里，收银员发现每个顾客都在重复同一句话：'你已经死了'。查看监控回放后，他崩溃了——因为那些人根本没说过话")],
        outputs=[input_text],
    )
    ex3.click(
        set_example,
        inputs=[gr.State("社畜女程序员加班猝死后，穿越成冷宫弃妃。她用现代管理思维整顿后宫，发明了KPI考核制度。皇帝反而爱上了这个与众不同的女人")],
        outputs=[input_text],
    )

    # Bind generation
    generate_btn.click(
        fn=generate_drama,
        inputs=[input_text, api_choice, aspect_ratio],
        outputs=[summary_md, log_output, video_output],
    )

    clear_btn.click(
        fn=lambda: ("", "mock", "9:16", "### 📌 等待输入...", "", None),
        outputs=[input_text, api_choice, aspect_ratio, summary_md, log_output, video_output],
    )


if __name__ == "__main__":
    # Auto-pick port: prefer 17860, fall back to next available
    import socket as _sock
    PORT = 17860
    for _offset in range(10):
        s = _sock.socket(_sock.AF_INET, _sock.SOCK_STREAM)
        try:
            s.bind(('127.0.0.1', PORT + _offset))
            s.close()
            PORT = PORT + _offset
            break
        except OSError:
            s.close()
    else:
        PORT = 17860  # last resort, let Gradio error if still busy

    demo.launch(
        server_name="127.0.0.1",
        server_port=PORT,
        share=False,
        show_error=True,
        show_api=False,
    )
