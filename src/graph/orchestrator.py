"""LangGraph orchestrator — builds and runs the multi-agent pipeline."""

from typing import Literal
from langgraph.graph import StateGraph, END
from langgraph.checkpoint.memory import MemorySaver

from .state import DramaState
from src.config import MAX_REVIEW_LOOPS


def build_drama_graph(
    script_agent,
    visual_agent,
    prompt_agent,
    video_gen_agent,
    review_agent,
    audio_agent,
    assembly_agent,
) -> StateGraph:
    """Build the LangGraph StateGraph for the video drama pipeline.

    Pipeline flow:
        script → visual → prompt → video_gen → review
                                                    ├── pass → audio → assembly → END
                                                    └── fail (under limit) → prompt (retry)
                                                    └── fail (over limit) → audio → assembly → END

    Args:
        script_agent: ScriptAgent instance
        visual_agent: VisualDesignAgent instance
        prompt_agent: PromptEngineeringAgent instance
        video_gen_agent: VideoGenerationAgent instance
        review_agent: ReviewAgent instance
        audio_agent: AudioAgent instance
        assembly_agent: AssemblyAgent instance

    Returns:
        A compiled LangGraph StateGraph ready to invoke.
    """

    # === Node wrappers ===
    # Each node function takes DramaState, returns partial DramaState update dict

    async def node_script(state: DramaState) -> dict:
        state.log("📝 编剧 Agent: 开始生成分镜脚本...")
        script = await script_agent.run(state.user_input)
        state.log(f"   剧本标题: {script.title} | {len(script.scenes)} 个场景 | 预估 {script.duration_sec}s")
        return {"script": script}

    async def node_visual(state: DramaState) -> dict:
        state.log("🎨 视觉设计 Agent: 设计视觉风格...")
        visual = await visual_agent.run(state.script)
        state.log(f"   风格: {visual.overall_style} | 色调: {visual.color_palette}")
        return {"visual_design": visual}

    async def node_prompt(state: DramaState) -> dict:
        state.log("🔧 提示工程 Agent: 生成视频 prompt...")
        prompts = await prompt_agent.run(state.script, state.visual_design)
        state.log(f"   目标 API: {prompts.api_provider} | {len(prompts.shots)} 个镜头")
        return {"generation_prompts": prompts}

    async def node_video_gen(state: DramaState) -> dict:
        state.log("🎬 视频生成 Agent: 调用 API 生成视频...")
        assets = await video_gen_agent.run(state.generation_prompts)
        success_count = sum(1 for s in assets.shots if s.success)
        state.log(f"   成功: {success_count}/{len(assets.shots)} | 成本: ${assets.total_cost:.2f}")
        return {
            "generated_assets": assets,
            "total_cost": state.total_cost + assets.total_cost,
        }

    async def node_review(state: DramaState) -> dict:
        state.log("🔍 审核 Agent: 质量审查中...")
        result = await review_agent.run(
            state.script,
            state.visual_design,
            state.generated_assets,
        )
        state.log(f"   评分: {result.overall_score:.2f} | {'✅ 通过' if result.passed else '❌ 需修改'}")
        if not result.passed:
            for issue in result.issues:
                state.log(f"   - [{issue.severity}] {issue.description}")
        return {"review_result": result, "review_loop_count": state.review_loop_count + 1}

    async def node_audio(state: DramaState) -> dict:
        state.log("🎵 音频 Agent: 生成配音和 BGM...")
        audio = await audio_agent.run(state.script, state.generated_assets)
        state.log(f"   配音场景: {len(audio.scenes)} | BGM: {audio.bgm_mood}")
        return {"audio_assets": audio}

    async def node_assembly(state: DramaState) -> dict:
        state.log("🎞️ 合成 Agent: 拼接视频 + 字幕...")
        path = await assembly_agent.run(
            state.script,
            state.generated_assets,
            state.audio_assets,
        )
        state.log(f"   输出: {path}")
        return {"output_video_path": path}

    # === Routing function ===
    def route_after_review(state: DramaState) -> Literal["prompt", "audio", "__end__"]:
        """Decide next step based on review result."""
        if state.review_result is None:
            return "audio"  # No review done, proceed

        if state.review_result.passed:
            return "audio"

        # Failed but still have retries
        if state.review_loop_count < MAX_REVIEW_LOOPS:
            state.log(f"   ↩️ 返回提示工程 Agent 重试 (第 {state.review_loop_count} 次)")
            return "prompt"

        # Failed and out of retries — proceed with what we have
        state.log(f"   ⚠️ 已达最大重试次数 ({MAX_REVIEW_LOOPS})，使用现有素材继续")
        return "audio"

    # === Build graph ===
    graph = StateGraph(DramaState)

    # Add nodes
    graph.add_node("script", node_script)
    graph.add_node("visual", node_visual)
    graph.add_node("prompt", node_prompt)
    graph.add_node("video_gen", node_video_gen)
    graph.add_node("review", node_review)
    graph.add_node("audio", node_audio)
    graph.add_node("assembly", node_assembly)

    # Add edges
    graph.set_entry_point("script")
    graph.add_edge("script", "visual")
    graph.add_edge("visual", "prompt")
    graph.add_edge("prompt", "video_gen")
    graph.add_edge("video_gen", "review")

    # Conditional edge: review → audio (pass) or prompt (retry)
    graph.add_conditional_edges(
        "review",
        route_after_review,
        {
            "prompt": "prompt",
            "audio": "audio",
        }
    )

    graph.add_edge("audio", "assembly")
    graph.add_edge("assembly", END)

    # Compile with in-memory checkpointing (for debugging/replay)
    memory = MemorySaver()
    return graph.compile(checkpointer=memory)


class DramaOrchestrator:
    """High-level orchestrator that manages the full drama generation pipeline.

    Usage:
        orchestrator = DramaOrchestrator(
            script_agent, visual_agent, prompt_agent,
            video_gen_agent, review_agent, audio_agent, assembly_agent
        )
        result = await orchestrator.generate("一个穿越到古代的都市白领...")
    """

    def __init__(
        self,
        script_agent,
        visual_agent,
        prompt_agent,
        video_gen_agent,
        review_agent,
        audio_agent,
        assembly_agent,
    ):
        self.graph = build_drama_graph(
            script_agent, visual_agent, prompt_agent,
            video_gen_agent, review_agent, audio_agent, assembly_agent,
        )

    async def generate(self, user_input: str) -> DramaState:
        """Run the full multi-agent pipeline on user input.

        Args:
            user_input: Raw text input (story idea, scene description, etc.)

        Returns:
            Final DramaState with all agent outputs and the video path.
        """
        initial_state = DramaState(user_input=user_input)
        initial_state.log(f"🚀 开始处理: {user_input[:100]}...")

        try:
            result = await self.graph.ainvoke(
                initial_state,
                config={"configurable": {"thread_id": "drama-main"}},
            )
            # LangGraph with checkpoint may return dict, wrap back to DramaState
            if isinstance(result, dict):
                final_state = DramaState(**result)
            else:
                final_state = result
            final_state.log("✅ 视频短剧生成完成!")
            return final_state
        except Exception as e:
            initial_state.log(f"❌ 生成失败: {e}")
            initial_state.error_message = str(e)
            return initial_state
